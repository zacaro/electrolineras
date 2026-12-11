"""Constants for the ripree integration."""

from datetime import timedelta

DOMAIN = "ripree"

CONF_OCM_API_KEY = "ocm_api_key"
CONF_OPERATOR_PRICES = "operator_prices"

SUBENTRY_SEARCH = "search"
CONF_ORIGIN = "origin_entity"
CONF_RADIUS = "radius_km"
CONF_MIN_POWER = "min_power_kw"
CONF_CONNECTORS = "connectors"
CONF_MIN_POINTS = "min_points"
CONF_ONLY_24H = "only_24h"
CONF_ONLY_OPEN = "only_open_now"
CONF_ONLY_OPERATIONAL = "only_operational"
CONF_ONLY_PUBLIC = "only_public"
CONF_ONLY_WITH_PRICE = "only_with_price"
CONF_ONLY_DIRECT_PAYMENT = "only_direct_payment"
CONF_MAX_PRICE = "max_price"
CONF_PREFERENCE = "preference"
CONF_MAX_RESULTS = "max_results"

DEFAULT_RADIUS_KM = 10
DEFAULT_MAX_RESULTS = 5
MAX_RESULTS_LIMIT = 9  # a single digit keeps alphabetical order equal to rank order in car UIs

REGISTRY_REFRESH = timedelta(hours=24)
REGISTRY_STALE_AFTER = timedelta(days=3)
ORIGIN_FAILURES_BEFORE_ISSUE = 3  # consecutive refreshes (~45 min) without a usable origin

ISSUE_REGISTRY_STALE = "registry_stale"
ISSUE_ORIGIN_PREFIX = "origin_unavailable_"
SEARCH_REFRESH = timedelta(minutes=15)
LIVE_REFRESH = timedelta(minutes=15)
MIN_MOVE_KM = 0.3

CACHE_FILE = "ripree_stations.json"
CACHE_VERSION = 2  # bump when the cached station format changes; older caches are re-downloaded

ATTRIBUTION = (
    "Registry: RIPREE, Ministerio para la Transición Ecológica y el Reto Demográfico "
    "(MITERD) via DGT NAP. Live data: Open Charge Map."
)
