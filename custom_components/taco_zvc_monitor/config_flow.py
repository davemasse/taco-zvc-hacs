"""Config flow for the Taco ZVC Monitor integration."""

from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol
from bleak.exc import BleakError
from bleak_retry_connector import BleakClientWithServiceCache, establish_connection

from homeassistant.components import bluetooth
from homeassistant.components.bluetooth import BluetoothServiceInfoBleak
from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import callback

from .const import (
    APPLE_MANUFACTURER_ID,
    CHAR_FIRMWARE_VERSION,
    CHAR_SERIAL_NUMBER,
    CHAR_SYSTEM_NAME,
    CHAR_ZONE_COUNT,
    CHAR_ZONE_NAMES,
    CONF_ADDRESS,
    CONF_DEVICE_ZONE_NAMES,
    CONF_FIRMWARE,
    CONF_SERIAL_NUMBER,
    CONF_SYSTEM_NAME,
    CONF_USER_ZONE_NAMES,
    CONF_ZONE_COUNT,
    CONFIDENCE_HIGH,
    CONFIDENCE_LOW,
    CONFIDENCE_MEDIUM,
    DOMAIN,
    MAX_ZONES,
    MIN_ZONES,
    NAME_HINTS,
    SERVICE_DEVICE_INFO,
    SERVICE_ZONE_DATA,
    ZONE_NAME_FIELD_LEN,
)

_LOGGER = logging.getLogger(__name__)


def _decode_string(data: bytes) -> str:
    """Decode a null-terminated ASCII field, tolerating malformed bytes."""
    return data.split(b"\x00", 1)[0].decode("ascii", errors="replace")


def _decode_zone_names(data: bytes, zone_count: int) -> list[str]:
    names = []
    for i in range(zone_count):
        chunk = data[i * ZONE_NAME_FIELD_LEN : (i + 1) * ZONE_NAME_FIELD_LEN]
        names.append(_decode_string(chunk))
    return names


def _classify(discovery_info: BluetoothServiceInfoBleak) -> str | None:
    """Classify a BLE advertisement as a likely ZVC405 match, or None."""
    service_uuids = {uuid.lower() for uuid in discovery_info.service_uuids}
    if SERVICE_DEVICE_INFO in service_uuids or SERVICE_ZONE_DATA in service_uuids:
        return CONFIDENCE_HIGH

    name = (discovery_info.name or "").lower()
    if any(hint in name for hint in NAME_HINTS):
        return CONFIDENCE_MEDIUM

    has_apple_id = APPLE_MANUFACTURER_ID in discovery_info.manufacturer_data
    if not name and not has_apple_id and service_uuids:
        return CONFIDENCE_LOW

    return None


class TacoZvcMonitorConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Taco ZVC Monitor."""

    VERSION = 1

    def __init__(self) -> None:
        self._discovery_info: BluetoothServiceInfoBleak | None = None
        self._discovered: dict[str, tuple[BluetoothServiceInfoBleak, str]] = {}
        self._device_data: dict[str, Any] = {}

    async def async_step_bluetooth(
        self, discovery_info: BluetoothServiceInfoBleak
    ) -> ConfigFlowResult:
        """Handle a device discovered ambiently via HA's bluetooth matchers."""
        await self.async_set_unique_id(discovery_info.address)
        self._abort_if_unique_id_configured()
        self._discovery_info = discovery_info
        self.context["title_placeholders"] = {
            "name": discovery_info.name or discovery_info.address
        }
        return await self.async_step_confirm()

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle the manually-triggered 'Add Integration' flow."""
        if user_input is not None:
            self._discovery_info = self._discovered[user_input[CONF_ADDRESS]][0]
            return await self.async_step_confirm()

        current_addresses = self._async_current_ids()
        self._discovered = {}
        for info in bluetooth.async_discovered_service_info(self.hass, connectable=True):
            if info.address in current_addresses:
                continue
            confidence = _classify(info)
            if confidence is not None:
                self._discovered[info.address] = (info, confidence)

        if not self._discovered:
            return self.async_abort(reason="no_devices_found")

        choices = {
            address: (
                f"{info.name or 'Unknown'} ({address}) "
                f"RSSI:{info.rssi} dBm [{confidence}]"
            )
            for address, (info, confidence) in self._discovered.items()
        }
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema({vol.Required(CONF_ADDRESS): vol.In(choices)}),
        )

    async def async_step_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Confirm the device, connect, and read its device-info characteristics."""
        assert self._discovery_info is not None

        if user_input is None:
            self._set_confirm_only()
            return self.async_show_form(
                step_id="confirm",
                description_placeholders={
                    "name": self._discovery_info.name or "Unknown",
                    "address": self._discovery_info.address,
                },
            )

        errors: dict[str, str] = {}
        try:
            await self._async_probe_device()
        except (BleakError, TimeoutError) as err:
            _LOGGER.debug("Probe of %s failed: %s", self._discovery_info.address, err)
            errors["base"] = "cannot_connect"
        except ValueError:
            errors["base"] = "invalid_response"

        if errors:
            return self.async_show_form(step_id="confirm", errors=errors)

        return await self.async_step_zone_names()

    async def _async_probe_device(self) -> None:
        """Open a temporary connection to read serial/firmware/name/zones."""
        assert self._discovery_info is not None
        address = self._discovery_info.address

        ble_device = bluetooth.async_ble_device_from_address(
            self.hass, address, connectable=True
        )
        if ble_device is None:
            raise BleakError(f"{address} not currently visible")

        client = await establish_connection(
            BleakClientWithServiceCache, ble_device, address, max_attempts=3
        )
        try:
            serial = _decode_string(await client.read_gatt_char(CHAR_SERIAL_NUMBER))
            system_name = _decode_string(await client.read_gatt_char(CHAR_SYSTEM_NAME))
            fw_raw = await client.read_gatt_char(CHAR_FIRMWARE_VERSION)
            firmware = f"{fw_raw[0]}.{fw_raw[1]}.{fw_raw[2]}"
            zone_count = (await client.read_gatt_char(CHAR_ZONE_COUNT))[0]

            if not MIN_ZONES <= zone_count <= MAX_ZONES:
                raise ValueError(f"Unexpected zone count: {zone_count}")

            zone_names_raw = await client.read_gatt_char(CHAR_ZONE_NAMES)
            device_zone_names = _decode_zone_names(zone_names_raw, zone_count)
        finally:
            await client.disconnect()

        self._device_data = {
            CONF_ADDRESS: address,
            CONF_SERIAL_NUMBER: serial,
            CONF_SYSTEM_NAME: system_name,
            CONF_FIRMWARE: firmware,
            CONF_ZONE_COUNT: zone_count,
            CONF_DEVICE_ZONE_NAMES: device_zone_names,
        }

    async def async_step_zone_names(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Let the user override each zone's name before creating the entry."""
        device_zone_names = self._device_data[CONF_DEVICE_ZONE_NAMES]

        if user_input is not None:
            user_zone_names = [
                (user_input.get(f"zone_{i}_name") or "").strip() or None
                for i in range(len(device_zone_names))
            ]
            data = {**self._device_data, CONF_USER_ZONE_NAMES: user_zone_names}
            await self.async_set_unique_id(data[CONF_ADDRESS], raise_on_progress=False)
            self._abort_if_unique_id_configured()
            return self.async_create_entry(title=data[CONF_SYSTEM_NAME], data=data)

        schema_dict = {
            vol.Optional(
                f"zone_{i}_name",
                description={"suggested_value": name},
            ): str
            for i, name in enumerate(device_zone_names)
        }
        return self.async_show_form(
            step_id="zone_names", data_schema=vol.Schema(schema_dict)
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return TacoZvcMonitorOptionsFlow(config_entry)


class TacoZvcMonitorOptionsFlow(OptionsFlow):
    """Let the user rename zones after initial setup."""

    def __init__(self, config_entry: ConfigEntry) -> None:
        self._config_entry = config_entry

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        device_zone_names = self._config_entry.data[CONF_DEVICE_ZONE_NAMES]
        current = self._config_entry.options.get(
            CONF_USER_ZONE_NAMES,
            self._config_entry.data.get(CONF_USER_ZONE_NAMES, [None] * len(device_zone_names)),
        )

        if user_input is not None:
            user_zone_names = [
                (user_input.get(f"zone_{i}_name") or "").strip() or None
                for i in range(len(device_zone_names))
            ]
            return self.async_create_entry(
                title="", data={CONF_USER_ZONE_NAMES: user_zone_names}
            )

        schema_dict = {
            vol.Optional(
                f"zone_{i}_name",
                description={
                    "suggested_value": current[i] or device_zone_names[i]
                },
            ): str
            for i in range(len(device_zone_names))
        }
        return self.async_show_form(
            step_id="init", data_schema=vol.Schema(schema_dict)
        )
