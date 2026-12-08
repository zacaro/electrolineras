"""Shared fixtures."""

from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest

from custom_components.ripree.coordinator import RegistryCoordinator
from custom_components.ripree.ripree_source import parse_ripree
from custom_components.ripree.search import StationIndex

FIXTURE = Path(__file__).parent / "fixtures" / "ripree_sample.xml"
MADRID = (40.4168, -3.7038)


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    """Enable loading custom integrations in all tests."""


@pytest.fixture
def stations():
    """Parsed sample stations."""
    return parse_ripree(str(FIXTURE))


@pytest.fixture
def index(stations):
    """Spatial index over the sample."""
    return StationIndex(stations)


@pytest.fixture
def registry(index):
    """Serve the sample registry instead of downloading it."""
    with (
        patch("custom_components.ripree.coordinator._load_cache", return_value=None),
        patch.object(RegistryCoordinator, "_async_download", AsyncMock(return_value=index)),
    ):
        yield
