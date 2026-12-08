"""Open Charge Map client (real-time-ish source: status and tariff text)."""

from __future__ import annotations

from typing import Any

import aiohttp

from .models import LiveStation
from .pricing import parse_usage_cost

OCM_URL = "https://api.openchargemap.io/v3/poi"
OCM_STATION_URL = "https://map.openchargemap.io/?id={id}"
MAX_RESULTS = 500
# OCM usage types: 2 = private (staff/visitors/customers), 3 = private restricted access,
# 6 = privately owned (notice required)
OCM_PRIVATE_USAGE_IDS = {2, 3, 6}


class OcmError(Exception):
    """Generic Open Charge Map error."""


class OcmAuthError(OcmError):
    """The API key was rejected."""


def parse_poi(poi: dict[str, Any]) -> LiveStation | None:
    """Convert an OCM POI into a LiveStation."""
    address = poi.get("AddressInfo") or {}
    lat, lon = address.get("Latitude"), address.get("Longitude")
    if lat is None or lon is None:
        return None
    status = poi.get("StatusType") or {}
    usage = poi.get("UsageType") or {}
    usage_cost = (poi.get("UsageCost") or "").strip()
    return LiveStation(
        id=str(poi.get("ID")),
        name=address.get("Title") or "",
        operator=(poi.get("OperatorInfo") or {}).get("Title") or "",
        latitude=float(lat),
        longitude=float(lon),
        price_eur_kwh=parse_usage_cost(usage_cost),
        usage_cost=usage_cost,
        operational=status.get("IsOperational"),
        status=status.get("Title") or "",
        last_status_update=poi.get("DateLastStatusUpdate"),
        usage_type=usage.get("Title") or "",
        private=None if usage.get("ID") is None else usage.get("ID") in OCM_PRIVATE_USAGE_IDS,
        url=OCM_STATION_URL.format(id=poi.get("ID")),
    )


class OpenChargeMapClient:
    """Minimal async client for the OCM POI endpoint."""

    def __init__(self, session: aiohttp.ClientSession, api_key: str) -> None:
        """Initialize the client."""
        self._session = session
        self._api_key = api_key

    async def async_get_around(
        self, latitude: float, longitude: float, radius_km: float
    ) -> list[LiveStation]:
        """Return stations around a point."""
        params = {
            "output": "json",
            "countrycode": "ES",
            "latitude": f"{latitude:.6f}",
            "longitude": f"{longitude:.6f}",
            "distance": f"{radius_km:.1f}",
            "distanceunit": "KM",
            "maxresults": str(MAX_RESULTS),
            "compact": "false",
            "verbose": "false",
        }
        try:
            async with self._session.get(
                OCM_URL,
                params=params,
                headers={"X-API-Key": self._api_key},
                timeout=aiohttp.ClientTimeout(total=30),
            ) as response:
                if response.status in (401, 403):
                    raise OcmAuthError("Open Charge Map rejected the API key")
                if response.status != 200:
                    raise OcmError(f"Open Charge Map returned HTTP {response.status}")
                payload = await response.json(content_type=None)
        except (aiohttp.ClientError, TimeoutError) as err:
            raise OcmError(f"Error talking to Open Charge Map: {err}") from err
        if not isinstance(payload, list):
            raise OcmError("Unexpected Open Charge Map response")
        return [s for poi in payload if (s := parse_poi(poi)) is not None]
