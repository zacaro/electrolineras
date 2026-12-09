"""Data models for ripree."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

CONNECTOR_TYPE2 = "type2"
CONNECTOR_CCS2 = "ccs2"
CONNECTOR_CHADEMO = "chademo"
CONNECTOR_TYPE1 = "type1"
CONNECTOR_CCS1 = "ccs1"
CONNECTOR_SCHUKO = "schuko"
CONNECTOR_CEE = "cee"
CONNECTOR_TYPE3 = "type3"
CONNECTOR_OTHER = "other"

CONNECTOR_TYPES = [
    CONNECTOR_TYPE2,
    CONNECTOR_CCS2,
    CONNECTOR_CHADEMO,
    CONNECTOR_TYPE1,
    CONNECTOR_CCS1,
    CONNECTOR_SCHUKO,
    CONNECTOR_CEE,
    CONNECTOR_TYPE3,
]

# DATEX II connector names -> normalized connector types
DATEX_CONNECTORS: dict[str, str] = {
    "iec62196T2": CONNECTOR_TYPE2,
    "iec62196T2COMBO": CONNECTOR_CCS2,
    "chademo": CONNECTOR_CHADEMO,
    "iec62196T1": CONNECTOR_TYPE1,
    "iec62196T1COMBO": CONNECTOR_CCS1,
    "domesticF": CONNECTOR_SCHUKO,
    "iec60309x2single16": CONNECTOR_CEE,
    "iec60309x2three32": CONNECTOR_CEE,
    "iec62196T3A": CONNECTOR_TYPE3,
    "iec62196T3C": CONNECTOR_TYPE3,
}


@dataclass(frozen=True, slots=True)
class Connector:
    """A connector offered by a charge point."""

    type: str
    power_kw: float
    dc: bool


@dataclass(frozen=True, slots=True)
class ChargePoint:
    """A single charge point (one vehicle at a time)."""

    id: str
    connectors: tuple[Connector, ...]

    @property
    def max_power_kw(self) -> float:
        """Return the highest connector power."""
        return max((c.power_kw for c in self.connectors), default=0.0)


DIRECT_PAYMENT_METHODS = frozenset({"creditCard", "debitCard", "nfc"})


@dataclass(slots=True)
class Station:
    """A charging station (RIPREE 'site')."""

    id: str
    name: str
    operator: str
    operator_id: str
    latitude: float
    longitude: float
    address: str = ""
    municipality: str = ""
    province: str = ""
    postcode: str = ""
    hours: str = ""
    is_24h: bool = False
    site_type: str = ""
    auth_methods: frozenset[str] = frozenset()
    points: tuple[ChargePoint, ...] = field(default_factory=tuple)

    @property
    def direct_payment(self) -> bool:
        """Return True when a bank card or NFC can be used without an app or RFID card."""
        return bool(self.auth_methods & DIRECT_PAYMENT_METHODS)

    @property
    def point_count(self) -> int:
        """Return the number of charge points."""
        return len(self.points)

    @property
    def max_power_kw(self) -> float:
        """Return the highest power available."""
        return max((p.max_power_kw for p in self.points), default=0.0)

    @property
    def connector_types(self) -> frozenset[str]:
        """Return the set of connector types available."""
        return frozenset(c.type for p in self.points for c in p.connectors)

    def max_power_for(self, wanted: frozenset[str] | None) -> float:
        """Return the highest power among connectors of the wanted types."""
        return max(
            (
                c.power_kw
                for p in self.points
                for c in p.connectors
                if not wanted or c.type in wanted
            ),
            default=0.0,
        )

    def points_for(self, wanted: frozenset[str] | None) -> int:
        """Return the number of points having a wanted connector type."""
        if not wanted:
            return self.point_count
        return sum(1 for p in self.points if any(c.type in wanted for c in p.connectors))

    def to_dict(self) -> dict[str, Any]:
        """Serialize for the on-disk cache."""
        return {
            "id": self.id,
            "name": self.name,
            "operator": self.operator,
            "operator_id": self.operator_id,
            "lat": self.latitude,
            "lon": self.longitude,
            "address": self.address,
            "municipality": self.municipality,
            "province": self.province,
            "postcode": self.postcode,
            "hours": self.hours,
            "is_24h": self.is_24h,
            "site_type": self.site_type,
            "auth": sorted(self.auth_methods),
            "points": [
                [p.id, [[c.type, c.power_kw, c.dc] for c in p.connectors]] for p in self.points
            ],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Station:
        """Deserialize from the on-disk cache."""
        return cls(
            id=data["id"],
            name=data["name"],
            operator=data["operator"],
            operator_id=data["operator_id"],
            latitude=data["lat"],
            longitude=data["lon"],
            address=data["address"],
            municipality=data["municipality"],
            province=data["province"],
            postcode=data["postcode"],
            hours=data["hours"],
            is_24h=data["is_24h"],
            site_type=data["site_type"],
            auth_methods=frozenset(data.get("auth", ())),
            points=tuple(
                ChargePoint(
                    id=pid,
                    connectors=tuple(Connector(t, kw, dc) for t, kw, dc in conns),
                )
                for pid, conns in data["points"]
            ),
        )


@dataclass(slots=True)
class LiveStation:
    """A station reported by a real-time source (Open Charge Map)."""

    id: str
    name: str
    operator: str
    latitude: float
    longitude: float
    price_eur_kwh: float | None = None
    usage_cost: str = ""
    operational: bool | None = None
    status: str = ""
    last_status_update: str | None = None
    usage_type: str = ""
    private: bool | None = None
    url: str | None = None


@dataclass(slots=True)
class Result:
    """A ranked search result."""

    station: Station
    distance_km: float
    score: float
    price_eur_kwh: float | None = None
    price_source: str | None = None
    power_kw: float = 0.0
    live: LiveStation | None = None
    open_now: bool | None = None
    detour_km: float | None = None
    route_position_km: float | None = None
