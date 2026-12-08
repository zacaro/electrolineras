"""Presentation helpers shared by sensors and services."""

from __future__ import annotations

import re
from typing import Any

from .models import Result, Station

MAPS_URL = "https://www.google.com/maps/search/?api=1&query={lat},{lon}"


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
_MAX_TITLE_LEN = 48
_DECIMAL_COMMA_LANGUAGES = {"es", "ca", "gl", "eu", "pt", "fr", "de", "it", "nl", "pl", "ru", "tr"}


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


def format_price(price: float, language: str = "en") -> str:
    """Format a price in EUR/kWh with the decimal separator of the language."""
    text = f"{price:.2f}"
    if language.split("-")[0].lower() in _DECIMAL_COMMA_LANGUAGES:
        text = text.replace(".", ",")
    return f"{text} €/kWh"


def result_title(result: Result, language: str = "en") -> str:
    """Return 'Operator · 250 kW · 0,39 €/kWh', plus the station name when it fits."""
    station = result.station
    operator = short_operator(station.operator)
    name = display_name(station)
    parts = [operator or name]
    power = station.max_power_for(None)
    if power:
        parts.append(f"{power:g} kW")
    if result.price_eur_kwh is not None:
        parts.append(format_price(result.price_eur_kwh, language))
    title = " · ".join(parts)
    if operator and name.lower() not in operator.lower():
        with_name = f"{title} · {name}"
        if len(with_name) <= _MAX_TITLE_LEN:
            return with_name
    return title
