"""Data coordinators for ripree."""

from __future__ import annotations

import contextlib
import json
import logging
import os
import time
from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING

import aiohttp
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .const import (
    CACHE_FILE,
    CACHE_VERSION,
    CONF_CONNECTORS,
    CONF_MAX_PRICE,
    CONF_MAX_RESULTS,
    CONF_MIN_POINTS,
    CONF_MIN_POWER,
    CONF_ONLY_24H,
    CONF_ONLY_DIRECT_PAYMENT,
    CONF_ONLY_OPEN,
    CONF_ONLY_OPERATIONAL,
    CONF_ONLY_PUBLIC,
    CONF_ONLY_WITH_PRICE,
    CONF_ORIGIN,
    CONF_PREFERENCE,
    CONF_RADIUS,
    DEFAULT_MAX_RESULTS,
    DEFAULT_RADIUS_KM,
    DOMAIN,
    ISSUE_ORIGIN_PREFIX,
    ISSUE_REGISTRY_STALE,
    LIVE_REFRESH,
    MAX_RESULTS_LIMIT,
    MIN_MOVE_KM,
    ORIGIN_FAILURES_BEFORE_ISSUE,
    REGISTRY_REFRESH,
    REGISTRY_STALE_AFTER,
    SEARCH_REFRESH,
)
from .geo import Point, haversine_km
from .models import LiveStation, Result
from .ocm import OcmAuthError, OcmError, OpenChargeMapClient
from .ripree_source import RIPREE_URL, deserialize, parse_ripree, serialize
from .search import PREF_BALANCED, Criteria, StationIndex, search_around

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry, ConfigSubentry

_LOGGER = logging.getLogger(__name__)


def _load_cache(path: str) -> tuple[StationIndex, float] | None:
    """Load the cached registry (runs in the executor)."""
    try:
        with open(path, encoding="utf-8") as file:
            payload = json.load(file)
        if payload.get("version") != CACHE_VERSION:
            return None
        return StationIndex(deserialize(payload["stations"])), payload["saved_at"]
    except (OSError, ValueError, KeyError, TypeError):
        return None


def _parse_and_cache(xml_path: str, cache_path: str) -> StationIndex:
    """Parse the downloaded XML and write the cache (runs in the executor)."""
    stations = parse_ripree(xml_path)
    if not stations:
        raise ValueError("The RIPREE feed contained no stations")
    tmp = f"{cache_path}.tmp"
    with open(tmp, "w", encoding="utf-8") as file:
        json.dump(
            {"version": CACHE_VERSION, "saved_at": time.time(), "stations": serialize(stations)},
            file,
        )
    os.replace(tmp, cache_path)
    return StationIndex(stations)


class RegistryCoordinator(DataUpdateCoordinator[StationIndex]):
    """Keeps the RIPREE registry fresh (downloaded daily, cached on disk)."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        """Initialize."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN} registry",
            update_interval=REGISTRY_REFRESH,
        )
        self._cache_path = hass.config.path(".storage", CACHE_FILE)
        self.updated_at: datetime | None = None

    async def _async_update_data(self) -> StationIndex:
        index = await self._async_load()
        self._update_stale_issue()
        return index

    @callback
    def _update_stale_issue(self) -> None:
        """Raise a repair issue when the registry has not been refreshed for days."""
        age = dt_util.utcnow() - self.updated_at if self.updated_at else None
        if age is not None and age > REGISTRY_STALE_AFTER:
            ir.async_create_issue(
                self.hass,
                DOMAIN,
                ISSUE_REGISTRY_STALE,
                is_fixable=False,
                severity=ir.IssueSeverity.WARNING,
                translation_key=ISSUE_REGISTRY_STALE,
                translation_placeholders={"days": str(age.days)},
            )
        else:
            ir.async_delete_issue(self.hass, DOMAIN, ISSUE_REGISTRY_STALE)

    async def _async_load(self) -> StationIndex:
        cached = None
        if self.data is None:
            cached = await self.hass.async_add_executor_job(_load_cache, self._cache_path)
            if cached and time.time() - cached[1] < REGISTRY_REFRESH.total_seconds():
                self.updated_at = dt_util.utc_from_timestamp(cached[1])
                return cached[0]
        try:
            index = await self._async_download()
        except (aiohttp.ClientError, OSError, ValueError, TimeoutError) as err:
            if self.data is not None:
                _LOGGER.warning("RIPREE refresh failed, keeping previous data: %s", err)
                return self.data
            if cached:
                _LOGGER.warning("RIPREE download failed, using stale cache: %s", err)
                self.updated_at = dt_util.utc_from_timestamp(cached[1])
                return cached[0]
            raise UpdateFailed(f"Could not load the RIPREE registry: {err}") from err
        self.updated_at = dt_util.utcnow()
        return index

    async def _async_download(self) -> StationIndex:
        session = async_get_clientsession(self.hass)
        xml_path = f"{self._cache_path}.xml"
        async with session.get(RIPREE_URL, timeout=aiohttp.ClientTimeout(total=600)) as response:
            response.raise_for_status()
            with open(xml_path, "wb") as file:  # noqa: ASYNC230
                async for chunk in response.content.iter_chunked(1 << 16):
                    file.write(chunk)
        try:
            return await self.hass.async_add_executor_job(
                _parse_and_cache, xml_path, self._cache_path
            )
        finally:
            await self.hass.async_add_executor_job(_remove, xml_path)


def _remove(path: str) -> None:
    with contextlib.suppress(OSError):
        os.remove(path)


def criteria_from_options(options: dict, operator_prices: dict[str, float]) -> Criteria:
    """Build search criteria from a search subentry's data."""
    return Criteria(
        radius_km=float(options.get(CONF_RADIUS, DEFAULT_RADIUS_KM)),
        min_power_kw=float(options.get(CONF_MIN_POWER, 0)),
        connectors=frozenset(options.get(CONF_CONNECTORS, [])),
        min_points=int(options.get(CONF_MIN_POINTS, 1)),
        only_24h=bool(options.get(CONF_ONLY_24H, False)),
        only_open_now=bool(options.get(CONF_ONLY_OPEN, False)),
        only_operational=bool(options.get(CONF_ONLY_OPERATIONAL, False)),
        only_public=bool(options.get(CONF_ONLY_PUBLIC, False)),
        only_with_price=bool(options.get(CONF_ONLY_WITH_PRICE, False)),
        only_direct_payment=bool(options.get(CONF_ONLY_DIRECT_PAYMENT, False)),
        max_price=options.get(CONF_MAX_PRICE),
        preference=options.get(CONF_PREFERENCE, PREF_BALANCED),
        max_results=min(int(options.get(CONF_MAX_RESULTS, DEFAULT_MAX_RESULTS)), MAX_RESULTS_LIMIT),
        operator_prices=operator_prices,
    )


@dataclass(slots=True)
class SearchData:
    """Result of a search refresh."""

    results: list[Result]
    origin: Point | None
    live_status: str  # "disabled" | "ok" | "error"
    updated_at: datetime


class SearchCoordinator(DataUpdateCoordinator[SearchData]):
    """Ranks the best charging stations around a tracked entity."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        subentry: ConfigSubentry,
        registry: RegistryCoordinator,
        ocm: OpenChargeMapClient | None,
        operator_prices: dict[str, float],
    ) -> None:
        """Initialize."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN} {subentry.title}",
            update_interval=SEARCH_REFRESH,
        )
        self.subentry = subentry
        self._registry = registry
        self._ocm = ocm
        self.origin_entity: str = subentry.data[CONF_ORIGIN]
        self.criteria = criteria_from_options(dict(subentry.data), operator_prices)
        self._live: list[LiveStation] = []
        self._live_center: Point | None = None
        self._live_time: datetime | None = None
        self._live_status = "disabled" if ocm is None else "ok"
        self._last_origin: Point | None = None
        self._ocm_auth_failed = False
        self._origin_failures = 0

    @callback
    def async_start_tracking(self) -> callback:
        """Refresh when the origin entity moves; returns the unsubscribe callback."""

        @callback
        def _moved(_event) -> None:
            origin = self._origin()
            if origin is None:
                return
            if self._last_origin is None or haversine_km(origin, self._last_origin) >= MIN_MOVE_KM:
                self.hass.async_create_task(self.async_request_refresh())

        return async_track_state_change_event(self.hass, [self.origin_entity], _moved)

    def _origin(self) -> Point | None:
        state = self.hass.states.get(self.origin_entity)
        if state is None:
            return None
        try:
            return float(state.attributes["latitude"]), float(state.attributes["longitude"])
        except (KeyError, TypeError, ValueError):
            return None

    async def _async_refresh_live(self, origin: Point) -> None:
        if self._ocm is None or self._ocm_auth_failed:
            return
        now = dt_util.utcnow()
        fresh = (
            self._live_time is not None
            and now - self._live_time < LIVE_REFRESH
            and self._live_center is not None
            and haversine_km(origin, self._live_center) < self.criteria.radius_km / 2
        )
        if fresh:
            return
        try:
            self._live = await self._ocm.async_get_around(
                origin[0], origin[1], self.criteria.radius_km
            )
        except OcmAuthError:
            # Keep serving registry-only results and ask the user for a new key. The reload that
            # follows a successful reauth creates fresh coordinators, so no retries until then.
            _LOGGER.error("Open Charge Map rejected the API key; live data disabled")
            self._live_status = "error"
            self._live = []
            self._ocm_auth_failed = True
            self.config_entry.async_start_reauth(self.hass)
        except OcmError as err:
            _LOGGER.warning("Open Charge Map unavailable: %s", err)
            self._live_status = "error"
        else:
            self._live_status = "ok"
            self._live_center = origin
            self._live_time = now

    @property
    def _issue_id(self) -> str:
        return f"{ISSUE_ORIGIN_PREFIX}{self.subentry.subentry_id}"

    @callback
    def _track_origin(self, available: bool) -> None:
        """Raise a repair issue when the origin entity stays unusable for a while."""
        if available:
            self._origin_failures = 0
            ir.async_delete_issue(self.hass, DOMAIN, self._issue_id)
            return
        self._origin_failures += 1
        if self._origin_failures >= ORIGIN_FAILURES_BEFORE_ISSUE:
            ir.async_create_issue(
                self.hass,
                DOMAIN,
                self._issue_id,
                is_fixable=False,
                severity=ir.IssueSeverity.WARNING,
                translation_key="origin_unavailable",
                translation_placeholders={
                    "name": self.subentry.title,
                    "entity": self.origin_entity,
                },
            )

    async def _async_update_data(self) -> SearchData:
        origin = self._origin()
        now = dt_util.now()
        self._track_origin(origin is not None)
        if origin is None:
            return SearchData([], None, self._live_status, now)
        await self._async_refresh_live(origin)
        index = self._registry.data
        results = await self.hass.async_add_executor_job(
            search_around, index, origin, self.criteria, self._live, now
        )
        self._last_origin = origin
        return SearchData(results, origin, self._live_status, now)


def build_ocm_client(hass: HomeAssistant, api_key: str | None) -> OpenChargeMapClient | None:
    """Return an OCM client when a key is configured."""
    if not api_key:
        return None
    return OpenChargeMapClient(async_get_clientsession(hass), api_key)
