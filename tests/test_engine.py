"""Tests for parsing, pricing, matching and ranking."""

from datetime import datetime

import pytest

from custom_components.ripree.attributes import (
    display_name,
    power_tier,
    result_title,
    short_operator,
    tier_icon,
)
from custom_components.ripree.coordinator import _load_cache
from custom_components.ripree.geo import distance_to_polyline, haversine_km
from custom_components.ripree.models import ChargePoint, Connector, LiveStation, Result, Station
from custom_components.ripree.ocm import parse_poi
from custom_components.ripree.pricing import (
    PRICE_SOURCE_OCM,
    PRICE_SOURCE_USER,
    parse_operator_prices,
    parse_usage_cost,
)
from custom_components.ripree.ripree_source import deserialize, merge_colocated, serialize
from custom_components.ripree.search import (
    Criteria,
    is_open_now,
    match_live,
    search_along_route,
    search_around,
)

from .conftest import MADRID

NOON_MONDAY = datetime(2026, 12, 7, 12, 0)


def test_parser_reads_stations(stations):
    assert len(stations) == 11
    tesla = next(s for s in stations if s.operator_id == "ES*TSL")
    assert tesla.max_power_kw == 250
    assert tesla.point_count == 8
    assert tesla.connector_types == {"ccs2"}
    assert tesla.is_24h
    assert tesla.municipality == "Madrid"


def test_cache_roundtrip(stations):
    assert deserialize(serialize(stations))[0] == stations[0]


def test_merge_colocated_sites():
    def site(sid, lat, lon, operator="ES*X"):
        point = ChargePoint(sid, (Connector("type2", 22.0, False),))
        return Station(sid, "n", "Op", operator, lat, lon, points=(point,), is_24h=True)

    merged = merge_colocated(
        [
            site("a", 40.0, -3.0),
            site("b", 40.0001, -3.0001),  # ~14 m away, same operator -> merged
            site("c", 40.0001, -3.0001, operator="ES*Y"),  # other operator -> kept
            site("d", 40.01, -3.0),  # ~1 km away -> kept
        ]
    )
    assert [s.id for s in merged] == ["a", "c", "d"]
    assert merged[0].point_count == 2


def test_display_name_falls_back_to_address():
    def station(name):
        return Station("1", name, "ENDESA X WAY", "ES*EDX", 0, 0, address="Calle Mayor 1")

    assert display_name(station("Parking Centro")) == "Parking Centro"
    assert display_name(station("62126022680001")) == "Calle Mayor 1"


@pytest.mark.parametrize(
    ("operator", "expected"),
    [
        ("IBERDROLA CLIENTES S.A.U", "Iberdrola"),
        ("REPSOL SOLUCIONES ENERGÉTICAS SA", "Repsol"),
        ("ENDESA X WAY, S.L.", "Endesa X Way"),
        ("Etecnic Movilidad Electrica, SRL", "Etecnic"),
        ("Wenea Services Spain, S.L.", "Wenea"),
        ("WENEA EMOBILITY SERVICES S.L.", "Wenea"),
        ("TotalEnergies Charging Services España, SLU", "TotalEnergies"),
        ("(ZUNDER) Grupo Easychargar SA", "Zunder"),
        ("IONITY GmbH Sucursal en España", "Ionity"),
        ("Tesla Spain SLU", "Tesla"),
        ("CHARGING TOGETHER SL", "Charging Together"),
        ("Galp Energía España, S.A.U.", "Galp"),
        ("Consejo Insular de la Energía de Gran Canaria", "Consejo Insular de la…"),
    ],
)
def test_short_operator(operator, expected):
    assert short_operator(operator) == expected


def test_result_title_format():
    point = ChargePoint("p", (Connector("ccs2", 250.0, True),))
    station = Station("1", "Vigo, Spain", "Tesla Spain SLU", "ES*TSL", 0, 0, points=(point,))
    result = Result(station, 1.0, 90.0, price_eur_kwh=0.39, power_kw=250.0)
    # Car UIs sort alphabetically by name, so the rank leads; the price lives in the state.
    assert result_title(result, 1) == "1 · 250 kW · Vigo, Spain"
    assert result_title(result, 3) == "3 · 250 kW · Vigo, Spain"
    station.name = "62126022680001"  # bare codes fall back to the address
    station.address = "Calle Mayor 1"
    assert result_title(result, 2) == "2 · 250 kW · Calle Mayor 1"
    result.power_kw = 0
    assert result_title(result, 2) == "2 · Calle Mayor 1"


@pytest.mark.parametrize(
    ("power", "tier", "icon"),
    [
        (7.4, "slow", "mdi:battery-charging-low"),
        (21.9, "slow", "mdi:battery-charging-low"),
        (22, "medium", "mdi:battery-charging-medium"),
        (49.9, "medium", "mdi:battery-charging-medium"),
        (50, "fast", "mdi:battery-charging-high"),
        (350, "fast", "mdi:battery-charging-high"),
    ],
)
def test_power_tiers(power, tier, icon):
    point = ChargePoint("p", (Connector("ccs2", power, True),))
    result = Result(
        Station("1", "x", "Op", "ES*X", 0, 0, points=(point,)), 1.0, 1.0, power_kw=power
    )
    assert power_tier(power) == tier
    assert tier_icon(result) == icon
    assert tier_icon(None) == "mdi:ev-station"


def test_result_power_uses_wanted_connectors(index):
    # The Madrid sample has CHAdeMO/CCS2 (50 kW) and Type 2 at lower power in the same stations
    criteria = Criteria(radius_km=5, connectors=frozenset({"type2"}), max_results=20)
    for result in search_around(index, MADRID, criteria, [], NOON_MONDAY):
        assert result.power_kw == result.station.max_power_for(frozenset({"type2"}))


def test_parse_usage_cost():
    assert parse_usage_cost("0,45 €/kWh") == 0.45
    assert parse_usage_cost("€0.39/kWh, parking 2€") == 0.39
    assert parse_usage_cost("45 cent/kWh") == 0.45
    assert parse_usage_cost("Free") == 0.0
    assert parse_usage_cost("Pay at the desk") is None
    assert parse_usage_cost("99 €/kWh") is None


def test_parse_operator_prices():
    text = "Iberdrola = 0,45\nES*TSL=0.52 €/kWh\nbroken line\nfoo = abc"
    assert parse_operator_prices(text) == {"iberdrola": 0.45, "es*tsl": 0.52}


def test_open_now():
    label = "Lunes (08:00 - 20:00) Martes (22:00 - 06:00)"
    assert is_open_now(label, NOON_MONDAY) is True
    assert is_open_now(label, datetime(2026, 12, 7, 21, 0)) is False
    assert is_open_now(label, datetime(2026, 12, 8, 23, 0)) is True
    assert is_open_now(label, datetime(2026, 12, 9, 3, 0)) is True  # Tuesday overnight
    assert is_open_now("", NOON_MONDAY) is None


def test_match_live_uses_distance(stations):
    tesla = next(s for s in stations if s.operator_id == "ES*TSL")
    near = LiveStation("1", "x", "Tesla", tesla.latitude + 0.0004, tesla.longitude)
    far = LiveStation("2", "y", "Tesla", tesla.latitude + 0.01, tesla.longitude)
    assert match_live(stations, [far, near])[tesla.id] is near
    assert tesla.id not in match_live(stations, [far])


def test_search_filters_and_ranks(index):
    results = search_around(index, MADRID, Criteria(radius_km=5, min_power_kw=100), [], NOON_MONDAY)
    assert [r.station.operator_id for r in results] == ["ES*TSL"]

    results = search_around(
        index, MADRID, Criteria(radius_km=5, connectors=frozenset({"chademo"})), [], NOON_MONDAY
    )
    assert results and all("chademo" in r.station.connector_types for r in results)

    results = search_around(index, MADRID, Criteria(radius_km=5, only_24h=True), [], NOON_MONDAY)
    assert results and all(r.station.is_24h for r in results)

    results = search_around(index, MADRID, Criteria(radius_km=5, min_points=4), [], NOON_MONDAY)
    assert results and all(r.station.point_count >= 4 for r in results)


def test_radius_limits_results(index):
    results = search_around(index, MADRID, Criteria(radius_km=0.5), [], NOON_MONDAY)
    assert all(r.distance_km <= 0.5 for r in results)


def test_cheapest_preference_prefers_cheap_known_price(index, stations):
    edp = next(s for s in stations if s.operator_id == "ES*EDP")
    criteria = Criteria(
        radius_km=5,
        preference="cheapest",
        operator_prices={"es*edp": 0.20, "es*tsl": 0.60},
    )
    results = search_around(index, MADRID, criteria, [], NOON_MONDAY)
    assert results[0].station.operator_id == "ES*EDP"
    assert results[0].price_source == PRICE_SOURCE_USER
    assert results[0].price_eur_kwh == 0.20
    assert edp.id  # fixture sanity


def test_live_price_and_outage(index, stations):
    tesla = next(s for s in stations if s.operator_id == "ES*TSL")
    wenea = next(s for s in stations if s.id == "2024004176")
    live = [
        LiveStation(
            "1", "t", "Tesla", tesla.latitude, tesla.longitude, price_eur_kwh=0.48, operational=True
        ),
        LiveStation("2", "w", "Wenea", wenea.latitude, wenea.longitude, operational=False),
    ]
    results = search_around(index, MADRID, Criteria(radius_km=5), live, NOON_MONDAY)
    by_id = {r.station.id: r for r in results}
    assert by_id[tesla.id].price_source == PRICE_SOURCE_OCM
    assert by_id[tesla.id].price_eur_kwh == 0.48
    assert wenea.id not in by_id  # out of service stations are excluded


def test_quality_filters(index, stations):
    tesla = next(s for s in stations if s.operator_id == "ES*TSL")
    wenea = next(s for s in stations if s.id == "2024004176")
    live = [
        LiveStation("1", "t", "Tesla", tesla.latitude, tesla.longitude, operational=True),
        LiveStation("2", "w", "Wenea", wenea.latitude, wenea.longitude, private=True),
    ]

    def ids(**kwargs):
        criteria = Criteria(radius_km=5, max_results=50, **kwargs)
        return {r.station.id for r in search_around(index, MADRID, criteria, live, NOON_MONDAY)}

    everything = ids()
    assert {tesla.id, wenea.id} <= everything

    # Only stations whose operational status is confirmed by the live source
    assert ids(only_operational=True) == {tesla.id}
    # Private stations reported by the live source are dropped; unknown ones are kept
    public = ids(only_public=True)
    assert wenea.id not in public and tesla.id in public
    assert len(public) == len(everything) - 1
    # Only stations with a known price (here from the operator override)
    assert ids(only_with_price=True, operator_prices={"es*tsl": 0.5}) == {tesla.id}
    assert ids(only_with_price=True) == set()


def test_direct_payment_filter(index, stations):
    tesla = next(s for s in stations if s.operator_id == "ES*TSL")
    assert tesla.auth_methods == {"apps", "nfc"} and tesla.direct_payment
    assert not next(s for s in stations if s.operator_id == "ES*EDP").direct_payment

    criteria = Criteria(radius_km=5, max_results=50, only_direct_payment=True)
    results = search_around(index, MADRID, criteria, [], NOON_MONDAY)
    assert [r.station.id for r in results] == [tesla.id]
    assert results[0].station.direct_payment


def test_cache_without_version_is_discarded(tmp_path):
    path = tmp_path / "old.json"
    path.write_text('{"saved_at": 1, "stations": []}', encoding="utf-8")
    assert _load_cache(str(path)) is None


def test_parse_poi_usage_type():
    base = {"ID": 1, "AddressInfo": {"Latitude": 1, "Longitude": 2}}
    assert parse_poi({**base, "UsageType": {"ID": 1, "Title": "Public"}}).private is False
    assert parse_poi({**base, "UsageType": {"ID": 3, "Title": "Private"}}).private is True
    assert parse_poi(base).private is None


def test_max_price_ignores_unknown(index):
    criteria = Criteria(radius_km=5, max_price=0.3, operator_prices={"es*tsl": 0.6})
    ids = {r.station.operator_id for r in search_around(index, MADRID, criteria, [], NOON_MONDAY)}
    assert "ES*TSL" not in ids
    assert "ES*EDP" in ids  # unknown price is not excluded


def test_polyline_distance():
    route = [(40.0, -3.0), (40.0, -2.0)]
    dist, along = distance_to_polyline((40.045, -2.5), route)
    assert abs(dist - 5.0) < 0.1
    assert abs(along - haversine_km((40.0, -3.0), (40.0, -2.5))) < 1.0


def test_search_along_route(index):
    route = [(40.4168, -3.80), (40.4168, -3.60)]
    results = search_along_route(index, route, 3.0, Criteria(max_results=20), [], NOON_MONDAY)
    assert results
    assert all(r.detour_km <= 3.0 for r in results)
    assert all(isinstance(r.station, Station) for r in results)
    far = search_along_route(index, [(37.0, -5.0), (37.1, -5.0)], 3.0, Criteria(), [], NOON_MONDAY)
    assert far == []
