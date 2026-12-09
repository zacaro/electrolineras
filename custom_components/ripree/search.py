"""Search, matching and scoring of charging stations."""

from __future__ import annotations

import math
import re
from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import datetime

from .attributes import short_operator
from .geo import Point, bounding_box, distance_to_polyline, haversine_km
from .models import LiveStation, Result, Station
from .pricing import resolve_price

MATCH_DISTANCE_KM = 0.12
CLOSE_MATCH_KM = 0.04
GRID_SIZE_DEG = 0.1
UNKNOWN_PRICE_SCORE = 0.4
POWER_REFERENCE_KW = 150.0
POINTS_REFERENCE = 6

PREF_BALANCED = "balanced"
PREF_CLOSEST = "closest"
PREF_CHEAPEST = "cheapest"
PREF_FASTEST = "fastest"
PREFERENCES = [PREF_BALANCED, PREF_CLOSEST, PREF_CHEAPEST, PREF_FASTEST]

# distance, power, price, points, open
WEIGHTS: dict[str, tuple[float, float, float, float, float]] = {
    PREF_BALANCED: (0.30, 0.25, 0.25, 0.10, 0.10),
    PREF_CLOSEST: (0.85, 0.05, 0.04, 0.03, 0.03),
    PREF_CHEAPEST: (0.20, 0.10, 0.60, 0.05, 0.05),
    PREF_FASTEST: (0.20, 0.55, 0.10, 0.10, 0.05),
}

_DAYS = {
    "lunes": 0,
    "martes": 1,
    "miercoles": 2,
    "miércoles": 2,
    "jueves": 3,
    "viernes": 4,
    "sabado": 5,
    "sábado": 5,
    "domingo": 6,
}
_DAY_RANGE = re.compile(
    r"(lunes|martes|mi[eé]rcoles|jueves|viernes|s[aá]bado|domingo)\s*"
    r"\((\d{1,2}):(\d{2})\s*-\s*(\d{1,2}):(\d{2})\)",
    re.I,
)


@dataclass(slots=True)
class Criteria:
    """User search criteria."""

    radius_km: float = 10.0
    min_power_kw: float = 0.0
    connectors: frozenset[str] = frozenset()
    min_points: int = 1
    only_24h: bool = False
    only_open_now: bool = False
    only_operational: bool = False
    only_public: bool = False
    only_with_price: bool = False
    only_direct_payment: bool = False
    max_price: float | None = None
    preference: str = PREF_BALANCED
    max_results: int = 5
    operator_prices: dict[str, float] = field(default_factory=dict)


def is_open_now(hours: str, now: datetime) -> bool | None:
    """Return whether the opening hours label says open at 'now' (None if unknown)."""
    ranges = _DAY_RANGE.findall(hours or "")
    if not ranges:
        return None
    minutes = now.hour * 60 + now.minute
    weekday = now.weekday()
    yesterday = (weekday - 1) % 7
    for day, sh, sm, eh, em in ranges:
        day_no = _DAYS[day.lower()]
        start, end = int(sh) * 60 + int(sm), int(eh) * 60 + int(em)
        if end >= start:
            if day_no == weekday and start <= minutes <= end:
                return True
        else:  # overnight range
            if day_no == weekday and minutes >= start:
                return True
            if day_no == yesterday and minutes <= end:
                return True
    return False


class StationIndex:
    """Grid-based spatial index over stations."""

    def __init__(self, stations: Iterable[Station]) -> None:
        """Build the index."""
        self.stations = list(stations)
        self._grid: dict[tuple[int, int], list[Station]] = defaultdict(list)
        for station in self.stations:
            self._grid[self._cell(station.latitude, station.longitude)].append(station)

    @staticmethod
    def _cell(lat: float, lon: float) -> tuple[int, int]:
        return math.floor(lat / GRID_SIZE_DEG), math.floor(lon / GRID_SIZE_DEG)

    def around(self, center: Point, radius_km: float) -> list[tuple[Station, float]]:
        """Return (station, distance_km) within the radius."""
        min_lat, max_lat, min_lon, max_lon = bounding_box(center, radius_km)
        row0, col0 = self._cell(min_lat, min_lon)
        row1, col1 = self._cell(max_lat, max_lon)
        found = []
        for row in range(row0, row1 + 1):
            for col in range(col0, col1 + 1):
                for station in self._grid.get((row, col), ()):
                    dist = haversine_km(center, (station.latitude, station.longitude))
                    if dist <= radius_km:
                        found.append((station, dist))
        return found


def _same_operator(station: Station, candidate: LiveStation) -> bool:
    """Return True when the live station mentions a distinctive word of the operator name."""
    words = re.findall(r"[a-záéíóúñü]{4,}", short_operator(station.operator).lower())
    haystack = f"{candidate.operator} {candidate.name}".lower()
    return any(word in haystack for word in words)


def match_live(stations: Iterable[Station], live: Sequence[LiveStation]) -> dict[str, LiveStation]:
    """Match each registry station to the nearest live station.

    Within ~40 m the match is accepted on location alone; up to ~120 m the operators must agree,
    otherwise neighbouring stations of different operators would borrow each other's status.
    """
    matches: dict[str, LiveStation] = {}
    if not live:
        return matches
    for station in stations:
        best: tuple[float, LiveStation] | None = None
        for candidate in live:
            if abs(candidate.latitude - station.latitude) > 0.003:
                continue
            dist = haversine_km(
                (station.latitude, station.longitude),
                (candidate.latitude, candidate.longitude),
            )
            close = dist <= CLOSE_MATCH_KM
            if (close or (dist <= MATCH_DISTANCE_KM and _same_operator(station, candidate))) and (
                best is None or dist < best[0]
            ):
                best = (dist, candidate)
        if best:
            matches[station.id] = best[1]
    return matches


def _passes(
    station: Station,
    criteria: Criteria,
    live: LiveStation | None,
    price: float | None,
    open_now: bool | None,
) -> bool:
    wanted = criteria.connectors or None
    if wanted and not station.connector_types & wanted:
        return False
    if station.max_power_for(wanted) < criteria.min_power_kw:
        return False
    if station.points_for(wanted) < criteria.min_points:
        return False
    if criteria.only_24h and not station.is_24h:
        return False
    if criteria.only_open_now and open_now is False:
        return False
    if live is not None and live.operational is False:
        return False
    if criteria.only_operational and (live is None or live.operational is not True):
        return False
    if criteria.only_public and live is not None and live.private:
        return False
    if criteria.only_with_price and price is None:
        return False
    if criteria.only_direct_payment and not station.direct_payment:
        return False
    if criteria.max_price is not None and price is not None:
        return price <= criteria.max_price
    return True


def rank(
    candidates: Iterable[tuple[Station, float, float | None, float | None]],
    criteria: Criteria,
    live_by_station: dict[str, LiveStation],
    now: datetime,
    span_km: float,
) -> list[Result]:
    """Filter and score candidates.

    Each candidate is (station, distance_km, detour_km, route_position_km); the
    distance term of the score uses ``detour_km`` when present.
    """
    wanted = criteria.connectors or None
    prepared = []
    for station, dist, detour, position in candidates:
        live = live_by_station.get(station.id)
        price, source = resolve_price(station, live, criteria.operator_prices)
        open_now = True if station.is_24h else is_open_now(station.hours, now)
        if _passes(station, criteria, live, price, open_now):
            prepared.append((station, dist, detour, position, live, price, source, open_now))
    if not prepared:
        return []
    prices = [p[5] for p in prepared if p[5] is not None]
    low, high = (min(prices), max(prices)) if prices else (0.0, 0.0)
    w_dist, w_power, w_price, w_points, w_open = WEIGHTS.get(
        criteria.preference, WEIGHTS[PREF_BALANCED]
    )
    results = []
    for station, dist, detour, position, live, price, source, open_now in prepared:
        reference = detour if detour is not None else dist
        s_dist = max(0.0, 1 - reference / span_km) if span_km > 0 else 1.0
        s_power = min(station.max_power_for(wanted) / POWER_REFERENCE_KW, 1.0)
        if price is None:
            s_price = UNKNOWN_PRICE_SCORE
        else:
            s_price = 1.0 if high == low else 1 - (price - low) / (high - low)
        s_points = min(station.points_for(wanted) / POINTS_REFERENCE, 1.0)
        s_open = 1.0 if open_now else (0.5 if open_now is None else 0.0)
        score = (
            w_dist * s_dist
            + w_power * s_power
            + w_price * s_price
            + w_points * s_points
            + w_open * s_open
        )
        results.append(
            Result(
                station=station,
                distance_km=round(dist, 2),
                score=round(score * 100, 1),
                price_eur_kwh=price,
                price_source=source,
                power_kw=station.max_power_for(wanted),
                live=live,
                open_now=open_now,
                detour_km=None if detour is None else round(detour, 2),
                route_position_km=None if position is None else round(position, 1),
            )
        )
    results.sort(key=lambda r: (-r.score, r.distance_km))
    return results[: criteria.max_results]


def search_around(
    index: StationIndex,
    origin: Point,
    criteria: Criteria,
    live: Sequence[LiveStation],
    now: datetime,
) -> list[Result]:
    """Search stations around a point."""
    nearby = index.around(origin, criteria.radius_km)
    live_by_station = match_live((s for s, _ in nearby), live)
    candidates = [(s, d, None, None) for s, d in nearby]
    return rank(candidates, criteria, live_by_station, now, criteria.radius_km)


def search_along_route(
    index: StationIndex,
    route: Sequence[Point],
    max_detour_km: float,
    criteria: Criteria,
    live: Sequence[LiveStation],
    now: datetime,
) -> list[Result]:
    """Search stations within max_detour_km of a route polyline."""
    seen: dict[str, tuple[Station, float, float]] = {}
    step_km = max(max_detour_km, 1.0)
    samples = _sample_polyline(route, step_km)
    for sample in samples:
        for station, _ in index.around(sample, max_detour_km + step_km):
            if station.id in seen:
                continue
            detour, position = distance_to_polyline((station.latitude, station.longitude), route)
            if detour <= max_detour_km:
                seen[station.id] = (station, detour, position)
    stations = [item[0] for item in seen.values()]
    live_by_station = match_live(stations, live)
    origin = route[0]
    candidates = [
        (s, haversine_km(origin, (s.latitude, s.longitude)), detour, position)
        for s, detour, position in seen.values()
    ]
    return rank(candidates, criteria, live_by_station, now, max_detour_km)


def _sample_polyline(route: Sequence[Point], step_km: float) -> list[Point]:
    """Return points along the polyline spaced at most step_km apart."""
    if len(route) == 1:
        return list(route)
    samples: list[Point] = [route[0]]
    for start, end in zip(route, route[1:], strict=False):
        length = haversine_km(start, end)
        pieces = max(1, math.ceil(length / step_km))
        for i in range(1, pieces + 1):
            t = i / pieces
            samples.append((start[0] + (end[0] - start[0]) * t, start[1] + (end[1] - start[1]) * t))
    return samples
