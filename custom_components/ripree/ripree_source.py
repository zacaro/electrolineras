"""Download and parse the RIPREE registry published by MITERD through DGT NAP."""

from __future__ import annotations

import math
import re
from collections.abc import Iterable
from typing import IO
from xml.etree import ElementTree as ET

from .geo import haversine_km
from .models import (
    CONNECTOR_OTHER,
    DATEX_CONNECTORS,
    ChargePoint,
    Connector,
    Station,
)

_MERGE_DISTANCE_KM = 0.04
_MERGE_CELL_DEG = 0.0005  # ~55 m, larger than the merge distance

RIPREE_URL = (
    "https://nap.dgt.es/datex2/v3/miterd/EnergyInfrastructureTablePublication/electrolineras.xml"
)

_NS = {
    "egi": "http://datex2.eu/schema/3/energyInfrastructure",
    "fac": "http://datex2.eu/schema/3/facilities",
    "loc": "http://datex2.eu/schema/3/locationReferencing",
    "locx": "http://datex2.eu/schema/3/locationExtension",
    "com": "http://datex2.eu/schema/3/common",
}
_SITE_TAG = f"{{{_NS['egi']}}}energyInfrastructureSite"

_ALL_DAY = re.compile(r"\(\s*00:00\s*-\s*23:59\s*\)")
_ADDRESS_PREFIX = re.compile(
    r"^(Direcci[oó]n|Municipio|Provincia|Comunidad Aut[oó]noma)\s*:\s*", re.I
)


def _text(node: ET.Element | None, path: str) -> str:
    """Return the stripped text of a child element."""
    if node is None:
        return ""
    child = node.find(path, _NS)
    return (child.text or "").strip() if child is not None else ""


def _is_24h(label: str) -> bool:
    """Return True when every day of the week is open all day."""
    return len(_ALL_DAY.findall(label)) >= 7


def _address_lines(site: ET.Element) -> dict[str, str]:
    """Return the address lines keyed by the first four letters of their label."""
    lines: dict[str, str] = {}
    for value in site.iterfind(
        ".//locx:address/locx:addressLine/locx:text/com:values/com:value", _NS
    ):
        raw = (value.text or "").strip()
        match = _ADDRESS_PREFIX.match(raw)
        if match:
            lines[match.group(1).lower()[:4]] = raw[match.end() :].strip()
    return lines


def _parse_point(point: ET.Element) -> ChargePoint | None:
    """Parse a refill point."""
    connectors = []
    for conn in point.iterfind("egi:connector", _NS):
        raw_type = _text(conn, "egi:connectorType")
        try:
            power = float(_text(conn, "egi:maxPowerAtSocket") or 0) / 1000
        except ValueError:
            power = 0.0
        connectors.append(
            Connector(
                type=DATEX_CONNECTORS.get(raw_type, CONNECTOR_OTHER),
                power_kw=round(power, 2),
                dc=_text(conn, "egi:chargingMode").endswith("DC"),
            )
        )
    if not connectors:
        return None
    return ChargePoint(id=point.get("id", ""), connectors=tuple(connectors))


def _parse_site(site: ET.Element) -> Station | None:
    """Parse a site into a Station, skipping entries without coordinates."""
    try:
        lat = float(_text(site, ".//loc:coordinatesForDisplay/loc:latitude"))
        lon = float(_text(site, ".//loc:coordinatesForDisplay/loc:longitude"))
    except ValueError:
        return None
    points = tuple(
        point
        for raw in site.iterfind(".//egi:refillPoint", _NS)
        if (point := _parse_point(raw)) is not None
    )
    if not points:
        return None
    lines = _address_lines(site)
    hours = _text(site, "fac:operatingHours/fac:label")
    operator = site.find("fac:operator", _NS)
    return Station(
        id=site.get("id", ""),
        name=_text(site, "fac:name/com:values/com:value"),
        operator=_text(operator, "fac:name/com:values/com:value"),
        operator_id=operator.get("id", "") if operator is not None else "",
        latitude=lat,
        longitude=lon,
        address=lines.get("dire", ""),
        municipality=lines.get("muni", ""),
        province=lines.get("prov", ""),
        postcode=_text(site, ".//locx:address/locx:postcode"),
        hours=hours,
        is_24h=_is_24h(hours),
        site_type=_text(site, "egi:typeOfSite"),
        auth_methods=frozenset(
            (method.text or "").strip()
            for method in site.iterfind(".//egi:authenticationAndIdentificationMethods", _NS)
            if (method.text or "").strip()
        ),
        points=points,
    )


def merge_colocated(stations: list[Station]) -> list[Station]:
    """Merge sites of the same operator within ~40 m into one station.

    RIPREE often registers each charger as its own site, which would otherwise fill
    result lists with duplicates of a single physical location.
    """
    merged: list[Station] = []
    grid: dict[tuple[str, int, int], list[Station]] = {}
    for station in stations:
        operator = station.operator_id or station.operator
        row = math.floor(station.latitude / _MERGE_CELL_DEG)
        col = math.floor(station.longitude / _MERGE_CELL_DEG)
        target = None
        for d_row in (-1, 0, 1):
            for d_col in (-1, 0, 1):
                for other in grid.get((operator, row + d_row, col + d_col), ()):
                    if (
                        haversine_km(
                            (station.latitude, station.longitude),
                            (other.latitude, other.longitude),
                        )
                        <= _MERGE_DISTANCE_KM
                    ):
                        target = other
                        break
                if target:
                    break
            if target:
                break
        if target is None:
            merged.append(station)
            grid.setdefault((operator, row, col), []).append(station)
        else:
            target.points = target.points + station.points
            target.auth_methods = target.auth_methods | station.auth_methods
            target.is_24h = target.is_24h and station.is_24h
    return merged


def parse_ripree(source: IO[bytes] | str) -> list[Station]:
    """Stream-parse a RIPREE DATEX II file into stations."""
    stations: list[Station] = []
    for _event, elem in ET.iterparse(source, events=("end",)):
        if elem.tag != _SITE_TAG:
            continue
        station = _parse_site(elem)
        if station is not None:
            stations.append(station)
        elem.clear()
    return merge_colocated(stations)


def serialize(stations: Iterable[Station]) -> list[dict]:
    """Serialize stations for caching."""
    return [s.to_dict() for s in stations]


def deserialize(data: Iterable[dict]) -> list[Station]:
    """Deserialize cached stations."""
    return [Station.from_dict(item) for item in data]
