"""Data update coordinator for the Taco ZVC Monitor integration."""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, replace

from bleak.exc import BleakError
from bleak_retry_connector import BleakClientWithServiceCache, establish_connection

from homeassistant.components import bluetooth
from homeassistant.components.bluetooth import (
    BluetoothCallbackMatcher,
    BluetoothScanningMode,
    BluetoothServiceInfoBleak,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator

from .const import (
    CHAR_DIP_STATUS,
    CHAR_THERMOSTAT_STATUS,
    CHAR_ZONE_STATUS,
    CONF_ADDRESS,
    CONF_ZONE_COUNT,
    DOMAIN,
    RECONNECT_INTERVAL,
)

_LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True)
class ZvcState:
    """Raw state reported by the controller.

    thermostat_mask: primary ZVC's byte of CHAR_THERMOSTAT_STATUS. Only
    meaningful as "non-zero = some thermostat is calling": with Zone 1
    priority active the firmware sets every bit while any zone is held off.
    valve_mask: primary ZVC's byte of CHAR_ZONE_STATUS, bit N = zone N+1's
    valve is open.
    dip_mask: CHAR_DIP_STATUS, bit N = DIP switch N+1 is on. None until read.
    """

    thermostat_mask: int = 0
    valve_mask: int = 0
    dip_mask: int | None = None


class TacoZvcCoordinator(DataUpdateCoordinator[ZvcState]):
    """Owns the BLE connection and publishes the controller's state.

    This coordinator is push-only: it has no update_method/update_interval.
    Data is published exclusively via async_set_updated_data(), called once
    right after connecting (from direct GATT reads) and again on every
    subsequent notification.
    """

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        super().__init__(hass, _LOGGER, name=DOMAIN, config_entry=entry)
        self.entry = entry
        self.address: str = entry.data[CONF_ADDRESS]
        self.zone_count: int = entry.data[CONF_ZONE_COUNT]
        self.data = ZvcState()

        self._client: BleakClientWithServiceCache | None = None
        self._connect_lock = asyncio.Lock()
        self._unsub_bluetooth: CALLBACK_TYPE | None = None

    async def async_setup(self) -> None:
        """Register presence tracking and start the connect/reconnect loop."""
        self._unsub_bluetooth = bluetooth.async_register_callback(
            self.hass,
            self._async_availability_changed,
            BluetoothCallbackMatcher(address=self.address, connectable=True),
            BluetoothScanningMode.PASSIVE,
        )
        self.entry.async_create_background_task(
            self.hass,
            self._reconnect_loop(),
            name=f"{DOMAIN}-{self.address}-connect",
        )

    async def _reconnect_loop(self) -> None:
        """Ensure a connection exists, retrying every RECONNECT_INTERVAL seconds."""
        while True:
            if self._client is None or not self._client.is_connected:
                await self._async_connect_once()
            await asyncio.sleep(RECONNECT_INTERVAL)

    async def _async_connect_once(self) -> None:
        """Attempt a single connect + initial-read + subscribe cycle."""
        async with self._connect_lock:
            if self._client is not None and self._client.is_connected:
                return

            ble_device = bluetooth.async_ble_device_from_address(
                self.hass, self.address, connectable=True
            )
            if ble_device is None:
                _LOGGER.debug(
                    "Taco ZVC Monitor: %s not currently visible, will retry",
                    self.address,
                )
                self.last_update_success = False
                return

            try:
                client = await establish_connection(
                    BleakClientWithServiceCache,
                    ble_device,
                    self.address,
                    disconnected_callback=self._handle_disconnect,
                    max_attempts=3,
                )
            except (BleakError, TimeoutError) as err:
                _LOGGER.debug(
                    "Taco ZVC Monitor: connect to %s failed: %s", self.address, err
                )
                self.last_update_success = False
                return

            self._client = client
            try:
                await self._async_initial_read_and_subscribe()
            except (BleakError, TimeoutError) as err:
                _LOGGER.debug(
                    "Taco ZVC Monitor: setup after connect to %s failed: %s",
                    self.address,
                    err,
                )
                self.last_update_success = False
                await client.disconnect()
                self._client = None

    async def _async_initial_read_and_subscribe(self) -> None:
        """Read the current value of each status characteristic, then subscribe.

        Direct reads come first so HA reflects the true current state
        immediately on connect, rather than waiting for the next notification.
        """
        for char_uuid in (CHAR_THERMOSTAT_STATUS, CHAR_ZONE_STATUS, CHAR_DIP_STATUS):
            raw = await self._client.read_gatt_char(char_uuid)
            self._decode_and_publish(char_uuid, bytes(raw))
        for char_uuid in (CHAR_THERMOSTAT_STATUS, CHAR_ZONE_STATUS, CHAR_DIP_STATUS):
            await self._client.start_notify(char_uuid, self._notify_handler)
        self.last_update_success = True

    def _notify_handler(self, characteristic, data: bytearray) -> None:
        self._decode_and_publish(characteristic.uuid, bytes(data))

    def _decode_and_publish(self, char_uuid: str, raw: bytes) -> None:
        if not raw:
            return
        # Status arrays hold one byte per network device; the primary ZVC is
        # the last byte. The DIP characteristic is a single byte.
        value = raw[-1]
        char_uuid = char_uuid.lower()
        if char_uuid == CHAR_THERMOSTAT_STATUS:
            new = replace(self.data, thermostat_mask=value)
        elif char_uuid == CHAR_ZONE_STATUS:
            new = replace(self.data, valve_mask=value)
        elif char_uuid == CHAR_DIP_STATUS:
            new = replace(self.data, dip_mask=value)
        else:
            return
        self.async_set_updated_data(new)

    def _handle_disconnect(self, client: BleakClientWithServiceCache) -> None:
        """Bleak calls this on unexpected disconnect; the reconnect loop handles retry."""
        self._client = None
        self.last_update_success = False
        self.async_update_listeners()

    @callback
    def _async_availability_changed(
        self, service_info: BluetoothServiceInfoBleak, change
    ) -> None:
        """Nudge an out-of-band reconnect attempt as soon as the device reappears."""
        if self._client is None or not self._client.is_connected:
            self.hass.async_create_task(self._async_connect_once())

    async def async_shutdown(self) -> None:
        if self._unsub_bluetooth is not None:
            self._unsub_bluetooth()
        if self._client is not None:
            await self._client.disconnect()
        await super().async_shutdown()
