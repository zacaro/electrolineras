"""Presentation helpers shared by sensors and services."""

from __future__ import annotations

import re
from typing import Any

from .models import Result, Station


def result_attributes(result: Result) -> dict[str, Any]:
    """Return a flat, JSON-friendly description of a result."""
    station = result.station
    live = result.live
    attrs: dict[str, Any] = {
        "latitude": station.latitude,
        "longitude": station.longitude,
        "station_name": station.name,
        "operator": station.operator,
        "address": station.address,
        "municipality": station.municipality,
        "province": station.province,
        "distance_km": result.distance_km,
        "score": result.score,
        "max_power_kw": station.max_power_for(None),
        "connectors": sorted(station.connector_types),
        "points": station.point_count,
        "is_24h": station.is_24h,
        "open_now": result.open_now,
        "hours": station.hours,
        "price_eur_kwh": result.price_eur_kwh,
        "price_source": result.price_source,
        "ripree_id": station.id,
    }
    if result.detour_km is not None:
        attrs["detour_km"] = result.detour_km
        attrs["route_position_km"] = result.route_position_km
    if live is not None:
        attrs.update(
            {
                "live_status": live.status,
                "live_status_updated": live.last_status_update,
                "usage_cost": live.usage_cost,
                "ocm_url": live.url,
            }
        )
    return attrs


_CODE_NAME = re.compile(r"^[\w*./-]*\d[\w*./-]*$")


def display_name(station: Station) -> str:
    """Return a human name; RIPREE names that are bare codes fall back to the address."""
    name = station.name.strip()
    if name and not (len(name) >= 8 and _CODE_NAME.match(name)):
        return name
    place = station.address or station.municipality
    label = f"{station.operator.title()} {place}".strip() if station.operator else place
    return label or name or station.id


def result_title(result: Result) -> str:
    """Return a compact label such as 'Iberdrola Foo · 150 kW · 0.45 €/kWh'."""
    station = result.station
    parts = [display_name(station)]
    power = station.max_power_for(None)
    if power:
        parts.append(f"{power:g} kW")
    if result.price_eur_kwh is not None:
        parts.append(f"{result.price_eur_kwh:.2f} €/kWh")
    return " · ".join(parts)
