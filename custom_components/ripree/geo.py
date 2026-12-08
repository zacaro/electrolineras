"""Geographic helpers."""

from __future__ import annotations

import math
from collections.abc import Sequence

EARTH_RADIUS_KM = 6371.0088

Point = tuple[float, float]  # (latitude, longitude)


def haversine_km(a: Point, b: Point) -> float:
    """Return the great-circle distance in km."""
    lat1, lon1, lat2, lon2 = map(math.radians, (*a, *b))
    h = (
        math.sin((lat2 - lat1) / 2) ** 2
        + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    )
    return 2 * EARTH_RADIUS_KM * math.asin(math.sqrt(h))


def bounding_box(center: Point, radius_km: float) -> tuple[float, float, float, float]:
    """Return (min_lat, max_lat, min_lon, max_lon) enclosing the circle."""
    dlat = math.degrees(radius_km / EARTH_RADIUS_KM)
    cos_lat = max(math.cos(math.radians(center[0])), 0.01)
    dlon = math.degrees(radius_km / (EARTH_RADIUS_KM * cos_lat))
    return center[0] - dlat, center[0] + dlat, center[1] - dlon, center[1] + dlon


def _project(point: Point, origin: Point) -> tuple[float, float]:
    """Project to local planar km coordinates around origin (equirectangular)."""
    x = math.radians(point[1] - origin[1]) * math.cos(math.radians(origin[0])) * EARTH_RADIUS_KM
    y = math.radians(point[0] - origin[0]) * EARTH_RADIUS_KM
    return x, y


def distance_to_polyline(point: Point, polyline: Sequence[Point]) -> tuple[float, float]:
    """Return (distance_km to the route, km travelled along the route to the nearest spot)."""
    if len(polyline) == 1:
        return haversine_km(point, polyline[0]), 0.0
    best = (math.inf, 0.0)
    travelled = 0.0
    for start, end in zip(polyline, polyline[1:], strict=False):
        px, py = _project(point, start)
        ex, ey = _project(end, start)
        seg_len = math.hypot(ex, ey)
        t = 0.0 if seg_len == 0 else max(0.0, min(1.0, (px * ex + py * ey) / seg_len**2))
        dist = math.hypot(px - t * ex, py - t * ey)
        if dist < best[0]:
            best = (dist, travelled + t * seg_len)
        travelled += seg_len
    return best


def polyline_length_km(polyline: Sequence[Point]) -> float:
    """Return the length of a polyline in km."""
    return sum(haversine_km(a, b) for a, b in zip(polyline, polyline[1:], strict=False))
