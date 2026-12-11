"""Reauthentication, repair issues and diagnostics."""

import time
from datetime import timedelta
from unittest.mock import AsyncMock, patch

from homeassistant.config_entries import SOURCE_REAUTH
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import issue_registry as ir
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.ripree.const import (
    CONF_OCM_API_KEY,
    CONF_OPERATOR_PRICES,
    DOMAIN,
    ISSUE_ORIGIN_PREFIX,
    ISSUE_REGISTRY_STALE,
)
from custom_components.ripree.coordinator import RegistryCoordinator
from custom_components.ripree.diagnostics import async_get_config_entry_diagnostics
from custom_components.ripree.ocm import OcmAuthError, OpenChargeMapClient
from custom_components.ripree.ripree_source import RIPREE_URL

from .conftest import FIXTURE, MADRID
from .test_integration import _entry, _setup


def _reauth_flows(hass: HomeAssistant) -> list:
    return [
        flow
        for flow in hass.config_entries.flow.async_progress_by_handler(DOMAIN)
        if flow["context"]["source"] == SOURCE_REAUTH
    ]


async def test_ocm_auth_failure_starts_reauth_and_stops_retrying(
    hass: HomeAssistant, registry
) -> None:
    entry = _entry("bad")
    failing = AsyncMock(side_effect=OcmAuthError("no"))
    with patch.object(OpenChargeMapClient, "async_get_around", failing):
        await _setup(hass, entry)
        calls = failing.call_count
        assert calls >= 1
        assert len(_reauth_flows(hass)) == 1

        for coordinator in entry.runtime_data.searches.values():
            await coordinator.async_refresh()
        assert failing.call_count == calls  # no hammering Open Charge Map with a bad key

    # Registry-only results keep working
    assert hass.states.get("sensor.home_matching_stations").state == "3"


async def test_reauth_updates_key_and_reloads(hass: HomeAssistant, registry) -> None:
    entry = _entry("old")
    entry.add_to_hass(hass)
    hass.config_entries.async_update_entry(
        entry, options={CONF_OCM_API_KEY: "old", CONF_OPERATOR_PRICES: "es*tsl = 0.52"}
    )
    hass.states.async_set("zone.home", "0", {"latitude": MADRID[0], "longitude": MADRID[1]})
    with patch.object(
        OpenChargeMapClient, "async_get_around", AsyncMock(side_effect=OcmAuthError("no"))
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    flow = _reauth_flows(hass)[0]
    assert flow["step_id"] == "reauth_confirm"

    with patch.object(OpenChargeMapClient, "async_get_around", AsyncMock(return_value=[])):
        # A key that is still rejected keeps the form open with an error
        with patch.object(
            OpenChargeMapClient, "async_get_around", AsyncMock(side_effect=OcmAuthError("no"))
        ):
            result = await hass.config_entries.flow.async_configure(
                flow["flow_id"], {CONF_OCM_API_KEY: "still-bad"}
            )
        assert result["type"] is FlowResultType.FORM
        assert result["errors"] == {"base": "invalid_auth"}

        result = await hass.config_entries.flow.async_configure(
            flow["flow_id"], {CONF_OCM_API_KEY: "good"}
        )
        await hass.async_block_till_done()
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"
    assert entry.data[CONF_OCM_API_KEY] == "good"
    assert entry.options[CONF_OCM_API_KEY] == "good"  # options take precedence over data
    assert entry.options[CONF_OPERATOR_PRICES] == "es*tsl = 0.52"
    assert hass.states.get("sensor.home_matching_stations").attributes["live_status"] == "ok"


async def test_stale_registry_raises_and_clears_issue(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, index
) -> None:
    entry = MockConfigEntry(domain=DOMAIN, data={})
    entry.add_to_hass(hass)
    old = time.time() - timedelta(days=4).total_seconds()
    coordinator = RegistryCoordinator(hass, entry)

    aioclient_mock.get(RIPREE_URL, status=503)
    with patch("custom_components.ripree.coordinator._load_cache", return_value=(index, old)):
        await coordinator.async_refresh()
    issue = ir.async_get(hass).async_get_issue(DOMAIN, ISSUE_REGISTRY_STALE)
    assert issue is not None
    assert issue.translation_placeholders == {"days": "4"}

    # Still failing: the issue stays and the old data keeps being served
    await coordinator.async_refresh()
    assert coordinator.data is index
    assert ir.async_get(hass).async_get_issue(DOMAIN, ISSUE_REGISTRY_STALE)

    # A successful download clears it
    aioclient_mock.clear_requests()
    aioclient_mock.get(RIPREE_URL, content=FIXTURE.read_bytes())
    coordinator._cache_path = hass.config.path("ripree_test_cache.json")
    await coordinator.async_refresh()
    assert ir.async_get(hass).async_get_issue(DOMAIN, ISSUE_REGISTRY_STALE) is None


async def test_origin_issue_after_repeated_failures_and_cleanup(
    hass: HomeAssistant, registry
) -> None:
    entry = _entry()
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()  # first refresh without origin: 1 failure
    subentry_id = next(iter(entry.subentries))
    issue_id = f"{ISSUE_ORIGIN_PREFIX}{subentry_id}"
    coordinator = entry.runtime_data.searches[subentry_id]
    registry_issues = ir.async_get(hass)
    assert registry_issues.async_get_issue(DOMAIN, issue_id) is None

    await coordinator.async_refresh()
    assert registry_issues.async_get_issue(DOMAIN, issue_id) is None
    await coordinator.async_refresh()  # third consecutive failure
    issue = registry_issues.async_get_issue(DOMAIN, issue_id)
    assert issue is not None
    assert issue.translation_placeholders == {"name": "Home", "entity": "zone.home"}

    hass.states.async_set("zone.home", "0", {"latitude": MADRID[0], "longitude": MADRID[1]})
    await coordinator.async_refresh()
    assert registry_issues.async_get_issue(DOMAIN, issue_id) is None

    # Deleting the integration removes whatever is left
    await coordinator.async_refresh()
    hass.states.async_remove("zone.home")
    for _ in range(3):
        await coordinator.async_refresh()
    assert registry_issues.async_get_issue(DOMAIN, issue_id) is not None
    await hass.config_entries.async_remove(entry.entry_id)
    assert registry_issues.async_get_issue(DOMAIN, issue_id) is None


async def test_diagnostics_redacts_secrets_and_location(hass: HomeAssistant, registry) -> None:
    entry = _entry("super-secret-key")
    with patch.object(OpenChargeMapClient, "async_get_around", AsyncMock(return_value=[])):
        await _setup(hass, entry)
    diagnostics = await async_get_config_entry_diagnostics(hass, entry)

    assert diagnostics["entry"]["data"][CONF_OCM_API_KEY] == "**REDACTED**"
    assert diagnostics["registry"]["stations"] == 11
    assert diagnostics["live_data_enabled"] is True
    search = next(iter(diagnostics["searches"].values()))
    assert search["origin"] == "**REDACTED**"
    assert search["criteria"]["connectors"] == ["ccs2"]
    assert "operator_prices" not in search["criteria"]
    assert len(search["results"]) == 3
    assert search["results"][0]["rank"] == 1
    assert diagnostics["operator_prices"] == {"es*tsl": 0.52}
    text = str(diagnostics)
    assert "super-secret-key" not in text
    assert str(MADRID[0]) not in text
