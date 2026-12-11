"""EV charging points in Spain from RIPREE (MITERD) plus live data."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

import voluptuous as vol
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import (
    HomeAssistant,
    ServiceCall,
    ServiceResponse,
    SupportsResponse,
    callback,
)
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import issue_registry as ir
from homeassistant.util import dt as dt_util

from .attributes import result_attributes
from .const import (
    CONF_OCM_API_KEY,
    CONF_OPERATOR_PRICES,
    DOMAIN,
    ISSUE_ORIGIN_PREFIX,
    ISSUE_REGISTRY_STALE,
)
from .coordinator import (
    RegistryCoordinator,
    SearchCoordinator,
    build_ocm_client,
)
from .geo import Point
from .models import CONNECTOR_TYPES
from .ocm import OcmError, OpenChargeMapClient
from .pricing import parse_operator_prices
from .search import PREFERENCES, Criteria, search_along_route

_LOGGER = logging.getLogger(__name__)

PLATFORMS = ["sensor", "geo_location"]
SERVICE_FIND_ALONG_ROUTE = "find_along_route"
MAX_ROUTE_LIVE_SAMPLES = 8
MAX_ROUTE_LIVE_RADIUS_KM = 25.0


@dataclass
class RipreeData:
    """Runtime data of a config entry."""

    registry: RegistryCoordinator
    ocm: OpenChargeMapClient | None
    operator_prices: dict[str, float]
    searches: dict[str, SearchCoordinator] = field(default_factory=dict)


type RipreeConfigEntry = ConfigEntry[RipreeData]


def entry_value(entry: ConfigEntry, key: str) -> str | None:
    """Return a setting, preferring options over the initial data."""
    return entry.options.get(key, entry.data.get(key))


async def async_setup_entry(hass: HomeAssistant, entry: RipreeConfigEntry) -> bool:
    """Set up ripree from a config entry."""
    registry = RegistryCoordinator(hass, entry)
    await registry.async_config_entry_first_refresh()

    data = RipreeData(
        registry=registry,
        ocm=build_ocm_client(hass, entry_value(entry, CONF_OCM_API_KEY)),
        operator_prices=parse_operator_prices(entry_value(entry, CONF_OPERATOR_PRICES)),
    )
    entry.runtime_data = data

    for subentry_id, subentry in entry.subentries.items():
        coordinator = SearchCoordinator(
            hass, entry, subentry, registry, data.ocm, data.operator_prices
        )
        await coordinator.async_refresh()
        entry.async_on_unload(coordinator.async_start_tracking())
        data.searches[subentry_id] = coordinator

    _async_cleanup_origin_issues(hass, set(entry.subentries))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_reload))
    _async_register_services(hass)
    return True


@callback
def _async_cleanup_origin_issues(hass: HomeAssistant, keep_subentries: set[str]) -> None:
    """Delete origin repair issues of searches that no longer exist."""
    registry = ir.async_get(hass)
    keep = {f"{ISSUE_ORIGIN_PREFIX}{subentry_id}" for subentry_id in keep_subentries}
    for domain, issue_id in list(registry.issues):
        if domain == DOMAIN and issue_id.startswith(ISSUE_ORIGIN_PREFIX) and issue_id not in keep:
            ir.async_delete_issue(hass, DOMAIN, issue_id)


async def async_remove_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Remove the repair issues when the integration is deleted."""
    ir.async_delete_issue(hass, DOMAIN, ISSUE_REGISTRY_STALE)
    _async_cleanup_origin_issues(hass, set())


async def async_unload_entry(hass: HomeAssistant, entry: RipreeConfigEntry) -> bool:
    """Unload a config entry."""
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded and not hass.config_entries.async_loaded_entries(DOMAIN):
        hass.services.async_remove(DOMAIN, SERVICE_FIND_ALONG_ROUTE)
    return unloaded


async def _async_reload(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Reload on options or subentry changes."""
    await hass.config_entries.async_reload(entry.entry_id)


_POINT = vol.Schema(
    {
        vol.Required("latitude"): cv.latitude,
        vol.Required("longitude"): cv.longitude,
    }
)

FIND_ALONG_ROUTE_SCHEMA = vol.Schema(
    {
        vol.Optional("route"): vol.All(cv.ensure_list, [_POINT], vol.Length(min=2)),
        vol.Optional("origin"): vol.Any(cv.entity_id, _POINT),
        vol.Optional("destination"): vol.Any(cv.entity_id, _POINT),
        vol.Optional("max_detour_km", default=5): vol.All(
            vol.Coerce(float), vol.Range(min=0.5, max=50)
        ),
        vol.Optional("min_power_kw", default=0): vol.All(vol.Coerce(float), vol.Range(min=0)),
        vol.Optional("connectors", default=[]): vol.All(cv.ensure_list, [vol.In(CONNECTOR_TYPES)]),
        vol.Optional("min_points", default=1): vol.All(vol.Coerce(int), vol.Range(min=1)),
        vol.Optional("only_24h", default=False): cv.boolean,
        vol.Optional("only_operational", default=False): cv.boolean,
        vol.Optional("only_public", default=False): cv.boolean,
        vol.Optional("only_with_price", default=False): cv.boolean,
        vol.Optional("only_direct_payment", default=False): cv.boolean,
        vol.Optional("max_price"): vol.All(vol.Coerce(float), vol.Range(min=0)),
        vol.Optional("preference", default="balanced"): vol.In(PREFERENCES),
        vol.Optional("max_results", default=10): vol.All(vol.Coerce(int), vol.Range(min=1, max=50)),
    }
)


def _resolve_point(hass: HomeAssistant, value: str | dict) -> Point:
    """Return (lat, lon) for a coordinate dict or an entity id."""
    if isinstance(value, dict):
        return float(value["latitude"]), float(value["longitude"])
    state = hass.states.get(value)
    try:
        return float(state.attributes["latitude"]), float(state.attributes["longitude"])
    except (AttributeError, KeyError, TypeError, ValueError) as err:
        raise ServiceValidationError(f"{value} has no location") from err


def _resolve_route(hass: HomeAssistant, data: dict) -> list[Point]:
    if "route" in data:
        return [(float(p["latitude"]), float(p["longitude"])) for p in data["route"]]
    if "origin" in data and "destination" in data:
        return [
            _resolve_point(hass, data["origin"]),
            _resolve_point(hass, data["destination"]),
        ]
    raise ServiceValidationError("Provide either 'route' or both 'origin' and 'destination'")


def _async_register_services(hass: HomeAssistant) -> None:
    if hass.services.has_service(DOMAIN, SERVICE_FIND_ALONG_ROUTE):
        return

    async def _find_along_route(call: ServiceCall) -> ServiceResponse:
        entries = hass.config_entries.async_loaded_entries(DOMAIN)
        if not entries:
            raise HomeAssistantError("ripree is not set up")
        runtime: RipreeData = entries[0].runtime_data
        data = call.data
        route = _resolve_route(hass, data)
        criteria = Criteria(
            min_power_kw=data["min_power_kw"],
            connectors=frozenset(data["connectors"]),
            min_points=data["min_points"],
            only_24h=data["only_24h"],
            only_operational=data["only_operational"],
            only_public=data["only_public"],
            only_with_price=data["only_with_price"],
            only_direct_payment=data["only_direct_payment"],
            max_price=data.get("max_price"),
            preference=data["preference"],
            max_results=data["max_results"],
            operator_prices=runtime.operator_prices,
        )
        live = await _live_along_route(runtime, route, data["max_detour_km"])
        results = await hass.async_add_executor_job(
            search_along_route,
            runtime.registry.data,
            route,
            data["max_detour_km"],
            criteria,
            live,
            dt_util.now(),
        )
        return {"results": [result_attributes(r) for r in results]}

    hass.services.async_register(
        DOMAIN,
        SERVICE_FIND_ALONG_ROUTE,
        _find_along_route,
        schema=FIND_ALONG_ROUTE_SCHEMA,
        supports_response=SupportsResponse.ONLY,
    )


async def _live_along_route(runtime: RipreeData, route: list[Point], detour: float):
    """Fetch live stations around a handful of points along the route."""
    if runtime.ocm is None:
        return []
    step = max(1, len(route) // MAX_ROUTE_LIVE_SAMPLES)
    samples = route[::step][:MAX_ROUTE_LIVE_SAMPLES]
    radius = min(max(detour * 2, 5.0), MAX_ROUTE_LIVE_RADIUS_KM)
    live = {}
    for lat, lon in samples:
        try:
            for station in await runtime.ocm.async_get_around(lat, lon, radius):
                live[station.id] = station
        except OcmError as err:
            _LOGGER.warning("Open Charge Map unavailable for route search: %s", err)
            break
    return list(live.values())
