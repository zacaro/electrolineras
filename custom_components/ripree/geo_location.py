"""Geolocation entities so the best stations show up on Home Assistant's native map."""

from __future__ import annotations

from typing import Any

from homeassistant.components.geo_location import GeolocationEvent
from homeassistant.config_entries import ConfigSubentry
from homeassistant.const import UnitOfLength
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import RipreeConfigEntry
from .attributes import result_attributes, result_title, tier_icon
from .const import ATTRIBUTION
from .coordinator import SearchCoordinator
from .sensor import _search_device

SOURCE = "ripree"
PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: RipreeConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up one geolocation entity per ranked position of every search."""
    for subentry_id, coordinator in entry.runtime_data.searches.items():
        subentry = entry.subentries[subentry_id]
        async_add_entities(
            (
                BestStationMarker(coordinator, subentry, rank)
                for rank in range(1, coordinator.criteria.max_results + 1)
            ),
            config_subentry_id=subentry_id,
        )


class BestStationMarker(CoordinatorEntity[SearchCoordinator], GeolocationEvent):
    """Map marker of the Nth best station (state = distance in km)."""

    _attr_has_entity_name = False
    _attr_source = SOURCE
    _attr_unit_of_measurement = UnitOfLength.KILOMETERS
    _attr_attribution = ATTRIBUTION

    def __init__(self, coordinator: SearchCoordinator, subentry: ConfigSubentry, rank: int) -> None:
        """Initialize."""
        super().__init__(coordinator)
        self._rank = rank
        self._object_id = f"{subentry.title} #{rank}"
        self._placeholder = f"{rank} · {subentry.title}"
        self._attr_unique_id = f"{subentry.subentry_id}_map_{rank}"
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
    def available(self) -> bool:
        """Hide the marker while there is no station at this rank."""
        return super().available and self._result is not None

    @property
    def name(self) -> str:
        """Return 'rank · power · place'."""
        result = self._result
        return result_title(result, self._rank) if result else self._placeholder

    @property
    def icon(self) -> str:
        """Return an icon reflecting the charging power tier."""
        return tier_icon(self._result)

    @property
    def distance(self) -> float | None:
        """Return the distance to the search origin."""
        result = self._result
        return result.distance_km if result else None

    @property
    def latitude(self) -> float | None:
        """Return the station latitude."""
        result = self._result
        return result.station.latitude if result else None

    @property
    def longitude(self) -> float | None:
        """Return the station longitude."""
        result = self._result
        return result.station.longitude if result else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return the station description (without duplicating coordinates)."""
        result = self._result
        if result is None:
            return {}
        attrs = result_attributes(result)
        for key in ("latitude", "longitude", "distance_km"):
            attrs.pop(key, None)
        return {"rank": self._rank, **attrs}
