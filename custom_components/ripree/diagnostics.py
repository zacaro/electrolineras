"""Diagnostics for ripree."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.core import HomeAssistant

from . import RipreeConfigEntry
from .const import CONF_OCM_API_KEY, CONF_ORIGIN
from .coordinator import SearchCoordinator

REDACT_CONFIG = {CONF_OCM_API_KEY}
# The origin is the user's location (home, a person, the car): never include its coordinates
REDACT_SEARCH = {"origin"}


def _criteria(coordinator: SearchCoordinator) -> dict[str, Any]:
    values = asdict(coordinator.criteria)
    values.pop("operator_prices")
    return {k: sorted(v) if isinstance(v, (set, frozenset)) else v for k, v in values.items()}


def _search(coordinator: SearchCoordinator) -> dict[str, Any]:
    data = coordinator.data
    return async_redact_data(
        {
            "title": coordinator.subentry.title,
            "origin_entity": coordinator.subentry.data.get(CONF_ORIGIN),
            "criteria": _criteria(coordinator),
            "origin": data.origin if data else None,
            "live_status": data.live_status if data else None,
            "last_search": data.updated_at.isoformat() if data else None,
            "results": [
                {
                    "rank": rank,
                    "id": result.station.id,
                    "name": result.station.name,
                    "operator": result.station.operator,
                    "distance_km": result.distance_km,
                    "power_kw": result.power_kw,
                    "price_eur_kwh": result.price_eur_kwh,
                    "price_source": result.price_source,
                    "score": result.score,
                }
                for rank, result in enumerate(data.results if data else [], start=1)
            ],
        },
        REDACT_SEARCH,
    )


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: RipreeConfigEntry
) -> dict[str, Any]:
    """Return diagnostics for a config entry."""
    runtime = entry.runtime_data
    registry = runtime.registry
    return {
        "entry": async_redact_data(
            {"data": dict(entry.data), "options": dict(entry.options)}, REDACT_CONFIG
        ),
        "registry": {
            "stations": len(registry.data.stations),
            "updated_at": registry.updated_at.isoformat() if registry.updated_at else None,
            "last_update_success": registry.last_update_success,
        },
        "operator_prices": runtime.operator_prices,
        "live_data_enabled": runtime.ocm is not None,
        "searches": {
            subentry_id: _search(coordinator)
            for subentry_id, coordinator in runtime.searches.items()
        },
    }
