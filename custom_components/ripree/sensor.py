"""Sensors for ripree."""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import SensorEntity, SensorStateClass
from homeassistant.config_entries import ConfigSubentry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import RipreeConfigEntry
from .attributes import result_attributes, result_title, tier_icon
from .const import ATTRIBUTION, DOMAIN
from .coordinator import RegistryCoordinator, SearchCoordinator

PRICE_UNIT = "€/kWh"
PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: RipreeConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up sensors."""
    data = entry.runtime_data
    async_add_entities([RegistrySensor(data.registry, entry)])
    for subentry_id, coordinator in data.searches.items():
        subentry = entry.subentries[subentry_id]
        entities: list[SensorEntity] = [SearchSummarySensor(coordinator, subentry)]
        entities.extend(
            BestStationSensor(coordinator, subentry, rank)
            for rank in range(1, coordinator.criteria.max_results + 1)
        )
        async_add_entities(entities, config_subentry_id=subentry_id)


def _search_device(subentry: ConfigSubentry) -> DeviceInfo:
    return DeviceInfo(
        identifiers={(DOMAIN, subentry.subentry_id)},
        name=subentry.title,
        manufacturer="RIPREE / Open Charge Map",
        entry_type=DeviceEntryType.SERVICE,
    )


class BestStationSensor(CoordinatorEntity[SearchCoordinator], SensorEntity):
    """Nth best station of a search; latitude/longitude make it navigable in cars."""

    _attr_has_entity_name = False
    _attr_native_unit_of_measurement = PRICE_UNIT
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_attribution = ATTRIBUTION

    def __init__(self, coordinator: SearchCoordinator, subentry: ConfigSubentry, rank: int) -> None:
        """Initialize."""
        super().__init__(coordinator)
        self._rank = rank
        self._object_id = f"{subentry.title} #{rank}"
        self._placeholder = f"{rank} - {subentry.title}"
        self._attr_unique_id = f"{subentry.subentry_id}_best_{rank}"
        self._attr_device_info = _search_device(subentry)

    @property
    def _result(self):
        data = self.coordinator.data
        if data is None or len(data.results) < self._rank:
            return None
        return data.results[self._rank - 1]

    @property
    def suggested_object_id(self) -> str:
        """Return a stable entity id; the display name changes with the station."""
        return self._object_id

    @property
    def name(self) -> str:
        """Return 'rank · power · place' (cars sort alphabetically by name) or a placeholder."""
        result = self._result
        return result_title(result, self._rank) if result else self._placeholder

    @property
    def icon(self) -> str:
        """Return an icon reflecting the charging power tier."""
        return tier_icon(self._result)

    @property
    def native_value(self) -> float | None:
        """Return the price in EUR/kWh when known."""
        result = self._result
        return result.price_eur_kwh if result else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return the station description."""
        result = self._result
        if result is None:
            return {"rank": self._rank}
        return {"rank": self._rank, **result_attributes(result)}


class SearchSummarySensor(CoordinatorEntity[SearchCoordinator], SensorEntity):
    """Summary of a search (no coordinates, so it does not clutter car navigation)."""

    _attr_has_entity_name = True
    _attr_translation_key = "matches"
    _attr_icon = "mdi:ev-station"
    _attr_attribution = ATTRIBUTION

    def __init__(self, coordinator: SearchCoordinator, subentry: ConfigSubentry) -> None:
        """Initialize."""
        super().__init__(coordinator)
        self._attr_unique_id = f"{subentry.subentry_id}_matches"
        self._attr_device_info = _search_device(subentry)

    @property
    def native_value(self) -> int | None:
        """Return the number of stations returned."""
        data = self.coordinator.data
        return len(data.results) if data else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return the ranked stations."""
        data = self.coordinator.data
        if data is None:
            return {}
        attrs = {
            "live_status": data.live_status,
            "origin_available": data.origin is not None,
            "last_search": data.updated_at.isoformat(),
            "stations": [
                {k: v for k, v in result_attributes(r).items() if k not in ("hours",)}
                for r in data.results
            ],
        }
        return attrs


class RegistrySensor(CoordinatorEntity[RegistryCoordinator], SensorEntity):
    """Number of stations in the RIPREE registry."""

    _attr_has_entity_name = True
    _attr_translation_key = "registry_stations"
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_icon = "mdi:database"
    _attr_attribution = ATTRIBUTION

    def __init__(self, coordinator: RegistryCoordinator, entry: RipreeConfigEntry) -> None:
        """Initialize."""
        super().__init__(coordinator)
        self._attr_unique_id = f"{entry.entry_id}_registry_stations"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name="RIPREE registry",
            manufacturer="MITERD",
            entry_type=DeviceEntryType.SERVICE,
        )

    @property
    def native_value(self) -> int:
        """Return the number of stations."""
        return len(self.coordinator.data.stations)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return when the registry was last downloaded."""
        updated = self.coordinator.updated_at
        return {"registry_updated": updated.isoformat() if updated else None}
