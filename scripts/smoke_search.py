"""Smoke test of the search engine against the full real RIPREE feed (spike/electrolineras.xml)."""

import sys
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from custom_components.ripree.attributes import result_title  # noqa: E402
from custom_components.ripree.ripree_source import parse_ripree  # noqa: E402
from custom_components.ripree.search import Criteria, StationIndex, search_around  # noqa: E402

stations = parse_ripree(sys.argv[1])
index = StationIndex(stations)
now = datetime.now()
for label, origin in {"Madrid": (40.4168, -3.7038), "Barcelona": (41.3874, 2.1686)}.items():
    for pref in ("balanced", "fastest", "closest"):
        t = time.perf_counter()
        results = search_around(
            index,
            origin,
            Criteria(
                radius_km=15, connectors=frozenset({"ccs2"}), min_power_kw=50, preference=pref
            ),
            [],
            now,
        )
        print(f"{label} {pref}: {len(results)} in {(time.perf_counter() - t) * 1000:.0f} ms")
        for r in results[:3]:
            print(
                f"   {r.score:5.1f} {r.distance_km:5.1f} km  {result_title(r)}  [{r.station.operator[:18]}]"
            )
