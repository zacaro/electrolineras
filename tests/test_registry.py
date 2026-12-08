"""Registry download/cache and subentry reconfigure tests."""

from pathlib import Path

from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.ripree.const import DOMAIN, SUBENTRY_SEARCH
from custom_components.ripree.coordinator import (
    RegistryCoordinator,
    _load_cache,
    _parse_and_cache,
)
from custom_components.ripree.ripree_source import RIPREE_URL

from .conftest import FIXTURE
from .test_integration import _entry, _setup


def test_parse_and_cache_roundtrip(tmp_path: Path) -> None:
    cache = str(tmp_path / "cache.json")
    index = _parse_and_cache(str(FIXTURE), cache)
    loaded, saved_at = _load_cache(cache)
    assert len(loaded.stations) == len(index.stations) == 11
    assert saved_at > 0
    assert _load_cache(str(tmp_path / "missing.json")) is None


async def test_registry_downloads_and_caches(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, tmp_path: Path, monkeypatch
) -> None:
    aioclient_mock.get(RIPREE_URL, content=FIXTURE.read_bytes())
    entry = MockConfigEntry(domain=DOMAIN, data={})
    entry.add_to_hass(hass)
    coordinator = RegistryCoordinator(hass, entry)
    coordinator._cache_path = str(tmp_path / "cache.json")
    await coordinator.async_refresh()
    assert len(coordinator.data.stations) == 11
    assert Path(coordinator._cache_path).exists()
    assert not Path(f"{coordinator._cache_path}.xml").exists()

    # A fresh cache is used instead of downloading again.
    second = RegistryCoordinator(hass, entry)
    second._cache_path = coordinator._cache_path
    aioclient_mock.clear_requests()
    await second.async_refresh()
    assert len(second.data.stations) == 11
    assert aioclient_mock.call_count == 0


async def test_registry_failure_without_cache_is_not_ready(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, tmp_path: Path
) -> None:
    aioclient_mock.get(RIPREE_URL, status=503)
    entry = MockConfigEntry(domain=DOMAIN, data={})
    entry.add_to_hass(hass)
    coordinator = RegistryCoordinator(hass, entry)
    coordinator._cache_path = str(tmp_path / "cache.json")
    await coordinator.async_refresh()
    assert coordinator.last_update_success is False


async def test_reconfigure_search(hass: HomeAssistant, registry) -> None:
    entry = _entry()
    await _setup(hass, entry)
    subentry_id = next(iter(entry.subentries))
    result = await hass.config_entries.subentries.async_init(
        (entry.entry_id, SUBENTRY_SEARCH),
        context={"source": "reconfigure", "subentry_id": subentry_id},
    )
    assert result["type"] is FlowResultType.FORM
    data = dict(entry.subentries[subentry_id].data)
    data.update({"name": "Home 2", "radius_km": 8, "min_points": 1, "max_results": 2})
    result = await hass.config_entries.subentries.async_configure(result["flow_id"], data)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    await hass.async_block_till_done()
    assert entry.subentries[subentry_id].title == "Home 2"
    assert hass.states.get("sensor.home_matching_stations").state == "2"
