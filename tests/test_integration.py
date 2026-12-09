"""Integration and config flow tests."""

from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.config_entries import ConfigSubentryData
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.ripree.const import (
    CONF_CONNECTORS,
    CONF_OCM_API_KEY,
    CONF_OPERATOR_PRICES,
    CONF_ORIGIN,
    CONF_RADIUS,
    DOMAIN,
    SUBENTRY_SEARCH,
)
from custom_components.ripree.models import LiveStation
from custom_components.ripree.ocm import OcmAuthError, OpenChargeMapClient, parse_poi

from .conftest import MADRID


def _entry(api_key: str = "") -> MockConfigEntry:
    return MockConfigEntry(
        domain=DOMAIN,
        unique_id=DOMAIN,
        data={CONF_OCM_API_KEY: api_key},
        options={CONF_OPERATOR_PRICES: "es*tsl = 0.52"},
        subentries_data=[
            ConfigSubentryData(
                data={
                    "name": "Home",
                    CONF_ORIGIN: "zone.home",
                    CONF_RADIUS: 5,
                    CONF_CONNECTORS: ["ccs2"],
                    "max_results": 3,
                    "preference": "fastest",
                },
                subentry_type=SUBENTRY_SEARCH,
                title="Home",
                unique_id=None,
            )
        ],
    )


async def _setup(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    hass.states.async_set("zone.home", "0", {"latitude": MADRID[0], "longitude": MADRID[1]})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


async def test_setup_creates_navigable_sensors(hass: HomeAssistant, registry) -> None:
    await _setup(hass, _entry())

    best = hass.states.get("sensor.home_1")
    assert best is not None
    assert best.attributes["latitude"] and best.attributes["longitude"]
    assert best.attributes["operator"].startswith("Tesla")
    assert best.attributes["price_eur_kwh"] == 0.52
    assert best.state == "0.52"
    # In HA the device name may prefix the friendly name; what matters is the tail
    assert best.attributes["friendly_name"].endswith(
        "1 · 250 kW · Madrid, Spain - Plaza de los Mostenses"
    )
    assert best.attributes["icon"] == "mdi:battery-charging-high"
    assert best.attributes["power_tier"] == "fast"
    assert best.attributes["unit_of_measurement"] == "€/kWh"

    # All remaining stations have an unknown price: state is unknown but they are listed.
    second = hass.states.get("sensor.home_2")
    assert second.state == "unknown"
    assert "ccs2" in second.attributes["connectors"]

    summary = hass.states.get("sensor.home_matching_stations")
    assert summary.state == "3"
    assert len(summary.attributes["stations"]) == 3
    assert "latitude" not in summary.attributes
    assert hass.states.get("sensor.ripree_registry_stations_in_registry").state == "11"


async def test_map_markers_and_links(hass: HomeAssistant, registry, stations) -> None:
    tesla = next(s for s in stations if s.operator_id == "ES*TSL")
    live = [
        LiveStation(
            "9",
            "t",
            "Tesla",
            tesla.latitude,
            tesla.longitude,
            operational=True,
            url="https://map.openchargemap.io/?id=9",
        )
    ]
    entry = _entry("key")
    with patch.object(OpenChargeMapClient, "async_get_around", AsyncMock(return_value=live)):
        await _setup(hass, entry)

    marker = hass.states.get("geo_location.home_1")
    assert marker is not None
    assert marker.attributes["source"] == "ripree"
    assert marker.attributes["latitude"] == pytest.approx(tesla.latitude, abs=1e-5)
    assert marker.attributes["longitude"] == pytest.approx(tesla.longitude, abs=1e-5)
    assert float(marker.state) == pytest.approx(0.9, abs=0.3)  # km from the search origin
    assert marker.attributes["friendly_name"].endswith(
        "1 · 250 kW · Madrid, Spain - Plaza de los Mostenses"
    )
    assert marker.attributes["ocm_url"] == "https://map.openchargemap.io/?id=9"
    assert marker.attributes["maps_url"].startswith("https://www.google.com/maps/search/")

    # Stations not matched in OCM still get a maps link but no OCM link.
    sensor = hass.states.get("sensor.home_2")
    assert "maps_url" in sensor.attributes
    assert "ocm_url" not in sensor.attributes
    assert hass.states.get("geo_location.home_3") is not None


async def test_unavailable_origin_keeps_setup(hass: HomeAssistant, registry) -> None:
    entry = _entry()
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get("sensor.home_matching_stations").state == "0"
    assert hass.states.get("sensor.home_matching_stations").attributes["origin_available"] is False


async def test_origin_move_triggers_refresh(hass: HomeAssistant, registry) -> None:
    from datetime import timedelta

    from freezegun import freeze_time
    from homeassistant.util import dt as dt_util
    from pytest_homeassistant_custom_component.common import async_fire_time_changed

    await _setup(hass, _entry())
    assert hass.states.get("sensor.home_matching_stations").state == "3"
    with freeze_time(dt_util.utcnow()) as frozen:
        hass.states.async_set("zone.home", "0", {"latitude": 37.0, "longitude": -5.0})
        await hass.async_block_till_done()
        frozen.tick(timedelta(seconds=60))
        async_fire_time_changed(hass)
        await hass.async_block_till_done()
    assert hass.states.get("sensor.home_matching_stations").state == "0"


async def test_live_price_from_ocm(hass: HomeAssistant, registry, stations) -> None:
    tesla = next(s for s in stations if s.operator_id == "ES*TSL")
    live = [
        LiveStation(
            "9", "t", "Tesla", tesla.latitude, tesla.longitude, price_eur_kwh=0.41, operational=True
        )
    ]
    entry = _entry("key")
    entry.add_to_hass(hass)
    hass.config_entries.async_update_entry(entry, options={})
    with patch.object(OpenChargeMapClient, "async_get_around", AsyncMock(return_value=live)):
        await _setup(hass, entry)
    assert hass.states.get("sensor.home_1").state == "0.41"
    assert hass.states.get("sensor.home_matching_stations").attributes["live_status"] == "ok"


async def test_find_along_route_service(hass: HomeAssistant, registry) -> None:
    await _setup(hass, _entry())
    response = await hass.services.async_call(
        DOMAIN,
        "find_along_route",
        {
            "route": [
                {"latitude": 40.4168, "longitude": -3.80},
                {"latitude": 40.4168, "longitude": -3.60},
            ],
            "max_detour_km": 3,
            "min_power_kw": 100,
        },
        blocking=True,
        return_response=True,
    )
    results = response["results"]
    assert len(results) == 1
    assert results[0]["operator"].startswith("Tesla")
    assert results[0]["detour_km"] <= 3


async def test_ocm_failure_does_not_break_search(hass: HomeAssistant, registry) -> None:
    entry = _entry("bad")
    with patch.object(
        OpenChargeMapClient, "async_get_around", AsyncMock(side_effect=OcmAuthError("no"))
    ):
        await _setup(hass, entry)
    assert hass.states.get("sensor.home_matching_stations").state == "3"
    assert hass.states.get("sensor.home_matching_stations").attributes["live_status"] == "error"


def test_parse_poi() -> None:
    live = parse_poi(
        {
            "ID": 5,
            "UsageCost": "0,35€/kWh",
            "AddressInfo": {"Title": "X", "Latitude": 40.1, "Longitude": -3.1},
            "OperatorInfo": {"Title": "Op"},
            "StatusType": {"IsOperational": True, "Title": "Operational"},
        }
    )
    assert live.price_eur_kwh == 0.35 and live.operational is True and live.operator == "Op"
    assert parse_poi({"ID": 1, "AddressInfo": {}}) is None


async def test_config_flow_without_key(hass: HomeAssistant) -> None:
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_OPERATOR_PRICES: "Iberdrola = 0.45"}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["options"][CONF_OPERATOR_PRICES] == "Iberdrola = 0.45"


async def test_config_flow_invalid_key(hass: HomeAssistant) -> None:
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    with patch.object(
        OpenChargeMapClient, "async_get_around", AsyncMock(side_effect=OcmAuthError("no"))
    ):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_OCM_API_KEY: "bad"}
        )
    assert result["errors"] == {"base": "invalid_auth"}


async def test_single_instance(hass: HomeAssistant) -> None:
    _entry().add_to_hass(hass)
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    assert result["type"] is FlowResultType.ABORT


async def test_add_search_subentry(hass: HomeAssistant, registry) -> None:
    entry = MockConfigEntry(domain=DOMAIN, unique_id=DOMAIN, data={CONF_OCM_API_KEY: ""})
    entry.add_to_hass(hass)
    result = await hass.config_entries.subentries.async_init(
        (entry.entry_id, SUBENTRY_SEARCH), context={"source": "user"}
    )
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"],
        {
            "name": "Work",
            CONF_ORIGIN: "zone.work",
            CONF_RADIUS: 15,
            "min_power_kw": 50,
            "min_points": 2,
            "only_24h": False,
            "only_open_now": False,
            "preference": "cheapest",
            "max_results": 4,
        },
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Work"
    assert result["data"]["min_points"] == 2
    assert result["data"]["max_results"] == 4
