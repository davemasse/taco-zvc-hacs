"""Valve platform for the Taco ZVC Monitor integration."""

from __future__ import annotations

from homeassistant.components.valve import (
    ValveDeviceClass,
    ValveEntity,
    ValveEntityFeature,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import TacoZvcConfigEntry, device_info
from .const import CONF_ADDRESS, CONF_DEVICE_ZONE_NAMES, CONF_USER_ZONE_NAMES
from .coordinator import TacoZvcCoordinator


async def async_setup_entry(
    hass: HomeAssistant,
    entry: TacoZvcConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    device_zone_names = entry.data[CONF_DEVICE_ZONE_NAMES]
    user_zone_names = entry.options.get(
        CONF_USER_ZONE_NAMES,
        entry.data.get(CONF_USER_ZONE_NAMES, [None] * len(device_zone_names)),
    )

    async_add_entities(
        TacoZvcZoneValve(
            coordinator, entry, index, user_zone_names[index] or device_zone_names[index]
        )
        for index in range(coordinator.zone_count)
    )


class TacoZvcZoneValve(CoordinatorEntity[TacoZvcCoordinator], ValveEntity):
    """Reports whether the zone's valve is open. Monitor-only, not controllable."""

    _attr_device_class = ValveDeviceClass.WATER
    _attr_has_entity_name = True
    _attr_reports_position = False
    _attr_supported_features = ValveEntityFeature(0)

    def __init__(
        self,
        coordinator: TacoZvcCoordinator,
        entry: TacoZvcConfigEntry,
        zone_index: int,
        zone_name: str,
    ) -> None:
        super().__init__(coordinator)
        self._zone_index = zone_index
        address = entry.data[CONF_ADDRESS]
        self._attr_unique_id = f"{address}_zone_{zone_index}_valve"
        self._attr_name = f"{zone_name} Zone Valve"
        self._attr_device_info = device_info(entry)

    @property
    def is_closed(self) -> bool:
        return not self.coordinator.data.valve_mask & (1 << self._zone_index)
