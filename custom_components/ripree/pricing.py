"""Price helpers: parsing free text tariffs and operator overrides."""

from __future__ import annotations

import re

from .models import LiveStation, Station

PRICE_SOURCE_USER = "user"
PRICE_SOURCE_OCM = "open_charge_map"

_NUMBER = r"(\d{1,2}(?:[.,]\d{1,4})?)"
_PRICE_PATTERNS = [
    re.compile(rf"{_NUMBER}\s*(?:€|eur(?:os?)?)\s*(?:/|per|por|x)?\s*kwh", re.I),
    re.compile(rf"(?:€|eur(?:os?)?)\s*{_NUMBER}\s*(?:/|per|por|x)?\s*kwh", re.I),
    re.compile(rf"{_NUMBER}\s*(?:cts?|cents?|c[eé]ntimos?)\s*/?\s*kwh", re.I),
]
_FREE = re.compile(r"\b(free|gratis|gratuito)\b", re.I)
MAX_SANE_PRICE = 2.0


def parse_usage_cost(text: str | None) -> float | None:
    """Best-effort extraction of a price in EUR/kWh from a free-text tariff."""
    if not text:
        return None
    for index, pattern in enumerate(_PRICE_PATTERNS):
        match = pattern.search(text)
        if match:
            value = float(match.group(1).replace(",", "."))
            if index == 2:
                value /= 100
            if 0 <= value <= MAX_SANE_PRICE:
                return round(value, 4)
    if _FREE.search(text):
        return 0.0
    return None


def parse_operator_prices(text: str | None) -> dict[str, float]:
    """Parse 'operator = price' lines into a lowercase-keyed dict."""
    prices: dict[str, float] = {}
    for line in (text or "").splitlines():
        if "=" not in line:
            continue
        key, _, raw = line.rpartition("=")
        key = key.strip().lower()
        try:
            value = float(raw.strip().replace(",", ".").removesuffix("€/kWh").strip())
        except ValueError:
            continue
        if key and 0 <= value <= MAX_SANE_PRICE:
            prices[key] = value
    return prices


def resolve_price(
    station: Station,
    live: LiveStation | None,
    operator_prices: dict[str, float],
) -> tuple[float | None, str | None]:
    """Return (price, source). User-defined operator prices take priority."""
    operator_id = station.operator_id.lower()
    operator = station.operator.lower()
    for key, value in operator_prices.items():
        if key == operator_id or (operator and key in operator):
            return value, PRICE_SOURCE_USER
    if live is not None and live.price_eur_kwh is not None:
        return live.price_eur_kwh, PRICE_SOURCE_OCM
    return None, None
