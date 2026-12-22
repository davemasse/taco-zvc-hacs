"""Binary sensor platform for the Taco ZVC Monitor integration."""

from __future__ import annotations

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.const import EntityCategory, Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import TacoZvcConfigEntry, device_info
from .const import CONF_ADDRESS, DIP_SWITCHES, DOMAIN, MAX_ZONES
from .coordinator import TacoZvcCoordinator


async def async_setup_entry(
    hass: HomeAssistant,
    entry: TacoZvcConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    address = entry.data[CONF_ADDRESS]
    _remove_legacy_thermostat_entities(hass, address)

    entities: list[BinarySensorEntity] = [
        TacoZvcHeatCallBinarySensor(coordinator, entry)
    ]
    entities.extend(
        TacoZvcDipBinarySensor(coordinator, entry, mask, key)
        for mask, key in DIP_SWITCHES
    )
    async_add_entities(entities)


def _remove_legacy_thermostat_entities(hass: HomeAssistant, address: str) -> None:
    """Drop the old per-zone thermostat sensors.

    The controller can't report which zone is calling while Zone 1 priority
    is active (it sets every zone's bit), so those sensors were replaced by a
    single heat-call sensor.
    """
    registry = er.async_get(hass)
    for index in range(MAX_ZONES):
        entity_id = registry.async_get_entity_id(
            Platform.BINARY_SENSOR, DOMAIN, f"{address}_zone_{index}_thermostat"
        )
        if entity_id is not None:
            registry.async_remove(entity_id)


class _TacoZvcBinarySensor(CoordinatorEntity[TacoZvcCoordinator], BinarySensorEntity):
    _attr_has_entity_name = True

    def __init__(
        self, coordinator: TacoZvcCoordinator, entry: TacoZvcConfigEntry, key: str
    ) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{entry.data[CONF_ADDRESS]}_{key}"
        self._attr_translation_key = key
        self._attr_device_info = device_info(entry)


class TacoZvcHeatCallBinarySensor(_TacoZvcBinarySensor):
    """Whether any thermostat wired to the controller is calling for heat."""

    _attr_device_class = BinarySensorDeviceClass.HEAT

    def __init__(
        self, coordinator: TacoZvcCoordinator, entry: TacoZvcConfigEntry
    ) -> None:
        super().__init__(coordinator, entry, "heat_call")

    @property
    def is_on(self) -> bool:
        return self.coordinator.data.thermostat_mask != 0


class TacoZvcDipBinarySensor(_TacoZvcBinarySensor):
    """The position of one of the controller's DIP switches."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(
        self,
        coordinator: TacoZvcCoordinator,
        entry: TacoZvcConfigEntry,
        mask: int,
        key: str,
    ) -> None:
        super().__init__(coordinator, entry, key)
        self._mask = mask

    @property
    def is_on(self) -> bool | None:
        dip_mask = self.coordinator.data.dip_mask
        return None if dip_mask is None else bool(dip_mask & self._mask)
