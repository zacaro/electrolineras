"""Presentation helpers shared by sensors and services."""

from __future__ import annotations

import re
from typing import Any

from .models import Result, Station

MAPS_URL = "https://www.google.com/maps/search/?api=1&query={lat},{lon}"

SLOW_BELOW_KW = 22.0
MEDIUM_BELOW_KW = 50.0
TIER_SLOW, TIER_MEDIUM, TIER_FAST = "slow", "medium", "fast"
# Car UIs tint icons themselves, so the speed tier is conveyed by the glyph.
TIER_ICONS = {
    TIER_SLOW: "mdi:battery-charging-low",
    TIER_MEDIUM: "mdi:battery-charging-medium",
    TIER_FAST: "mdi:battery-charging-high",
}


def power_tier(power_kw: float) -> str:
    """Classify a charging power: slow (<22 kW), medium (<50 kW) or fast."""
    if power_kw < SLOW_BELOW_KW:
        return TIER_SLOW
    if power_kw < MEDIUM_BELOW_KW:
        return TIER_MEDIUM
    return TIER_FAST


def tier_icon(result: Result | None) -> str:
    """Return the icon matching the power tier of a result."""
    if result is None:
        return "mdi:ev-station"
    return TIER_ICONS[power_tier(result.power_kw)]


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
        "max_power_kw": result.power_kw,
        "power_tier": power_tier(result.power_kw),
        "connectors": sorted(station.connector_types),
        "points": station.point_count,
        "is_24h": station.is_24h,
        "payment_methods": sorted(station.auth_methods),
        "direct_payment": station.direct_payment,
        "open_now": result.open_now,
        "hours": station.hours,
        "price_eur_kwh": result.price_eur_kwh,
        "price_source": result.price_source,
        "ripree_id": station.id,
        "maps_url": MAPS_URL.format(lat=station.latitude, lon=station.longitude),
    }
    if result.detour_km is not None:
        attrs["detour_km"] = result.detour_km
        attrs["route_position_km"] = result.route_position_km
    if live is not None:
        attrs.update(
            {
                "live_status": live.status,
                "live_status_updated": live.last_status_update,
                "usage_type": live.usage_type,
                "usage_cost": live.usage_cost,
                "ocm_url": live.url,
            }
        )
    return attrs


_CODE_NAME = re.compile(r"^[\w*./-]*\d[\w*./-]*$")
_PAREN_BRAND = re.compile(r"^\(([^)]+)\)\s*")
_LEGAL_TAIL = re.compile(
    r"[,\s]+(?:S\.?\s?L\.?\s?U?\.?|S\.?\s?A\.?\s?U?\.?|SRL|GmbH|Ltd\.?)(?:[\s,.].*)?$", re.I
)
# Trailing words that add no identity to an operator name ("Wenea Services Spain" -> "Wenea")
_GENERIC_WORDS = {
    "clientes",
    "soluciones",
    "energéticas",
    "energeticas",
    "energía",
    "energia",
    "services",
    "servicios",
    "spain",
    "españa",
    "espana",
    "comercial",
    "movilidad",
    "electrica",
    "eléctrica",
    "emobility",
    "e-mobility",
    "charging",
    "recarga",
    "sucursal",
    "en",
}
_SMALL_WORDS = {"way", "de", "la", "del", "los", "las", "the", "and", "one"}
_MAX_OPERATOR_LEN = 22


def short_operator(operator: str) -> str:
    """Return an operator name without legal forms ('IBERDROLA CLIENTES S.A.U' -> 'Iberdrola')."""
    name = operator.strip()
    if brand := _PAREN_BRAND.match(name):
        name = brand.group(1)
    name = _LEGAL_TAIL.sub("", name).replace(",", "").strip()
    words = name.split()
    while len(words) > 1 and words[-1].lower() in _GENERIC_WORDS:
        words.pop()
    if " ".join(words).isupper():
        words = [
            w if len(w) <= 3 and w.lower() not in _SMALL_WORDS else w.capitalize() for w in words
        ]
    label = " ".join(words)
    if len(label) > _MAX_OPERATOR_LEN:
        label = label[: _MAX_OPERATOR_LEN - 1].rstrip() + "…"
    return label


def display_name(station: Station) -> str:
    """Return a human station name; RIPREE names that are bare codes fall back to the address."""
    name = station.name.strip()
    if name and not (len(name) >= 8 and _CODE_NAME.match(name)):
        return name
    return station.address or station.municipality or name or station.id


def result_title(result: Result, rank: int) -> str:
    """Return 'rank · power · place', e.g. '1 · 150 kW · Vigo, Spain'.

    Android Auto sorts entities alphabetically by name and truncates at ~13 characters while
    showing the state (the price) below, so the rank comes first to keep the ranking order.
    """
    parts = [str(rank)]
    if result.power_kw:
        parts.append(f"{result.power_kw:g} kW")
    parts.append(display_name(result.station))
    return " · ".join(parts)
