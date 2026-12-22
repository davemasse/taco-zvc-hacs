"""The Taco ZVC Monitor integration."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.device_registry import DeviceInfo

from .const import (
    CONF_ADDRESS,
    CONF_FIRMWARE,
    CONF_SERIAL_NUMBER,
    CONF_SYSTEM_NAME,
    CONF_ZONE_COUNT,
    DOMAIN,
    MANUFACTURER,
    MODEL_PREFIX,
)
from .coordinator import TacoZvcCoordinator

PLATFORMS: list[Platform] = [Platform.BINARY_SENSOR, Platform.VALVE]

type TacoZvcConfigEntry = ConfigEntry[TacoZvcCoordinator]


async def async_setup_entry(hass: HomeAssistant, entry: TacoZvcConfigEntry) -> bool:
    coordinator = TacoZvcCoordinator(hass, entry)
    await coordinator.async_setup()
    entry.runtime_data = coordinator

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_update_listener))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: TacoZvcConfigEntry) -> bool:
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        await entry.runtime_data.async_shutdown()
    return unload_ok


async def _async_update_listener(hass: HomeAssistant, entry: TacoZvcConfigEntry) -> None:
    """Reload the entry when options (e.g. zone name overrides) change."""
    await hass.config_entries.async_reload(entry.entry_id)


def device_info(entry: TacoZvcConfigEntry) -> DeviceInfo:
    """Build the single shared device registry entry for this ZVC controller."""
    address = entry.data[CONF_ADDRESS]
    zone_count = entry.data[CONF_ZONE_COUNT]
    return DeviceInfo(
        identifiers={(DOMAIN, address)},
        connections={(dr.CONNECTION_BLUETOOTH, address)},
        name=entry.data[CONF_SYSTEM_NAME],
        manufacturer=MANUFACTURER,
        model=f"{MODEL_PREFIX}{zone_count}",
        serial_number=entry.data[CONF_SERIAL_NUMBER],
        sw_version=entry.data[CONF_FIRMWARE],
    )
