# RIPREE EV Charging Spain for Home Assistant

Find the best EV charging station near you (or along your route) in Spain, using the **official RIPREE registry**
(MITERD) enriched with **Open Charge Map** status/tariffs, and show the top results as navigable POIs in the
**Android Auto** Home Assistant app.

> Status: `0.1.0` – first working version. See [docs/data-sources.md](docs/data-sources.md) for what each source provides.

## How it works

- The RIPREE registry (~10k stations, 36k charge points) is downloaded once a day from the DGT NAP and cached locally.
  It has location, operator, connector types, power and opening hours — **but no price and no live availability**.
- Optionally, a free [Open Charge Map](https://openchargemap.org/site/develop/api) API key adds out-of-service
  detection and the tariff text (parsed to €/kWh when possible).
- You can also declare **prices per operator** (`Iberdrola = 0.45`), which take priority over any other price.
- Each *search* ranks stations around a tracked entity (a zone, a person or a device tracker) and updates when it moves.

## Installation (HACS)

1. HACS → Integrations → ⋮ → Custom repositories → add this repository as *Integration*.
2. Install **RIPREE EV Charging Spain** and restart Home Assistant.
3. Settings → Devices & services → Add integration → **RIPREE EV Charging Spain**. The first start downloads the registry (~3 MB).

## Configuration

Add searches from the integration page (**Add search**). Each search has:

| Option | Description |
|---|---|
| Origin | `zone`, `person`, `device_tracker` or `sensor` with coordinates |
| Radius | Search radius in km |
| Minimum power / connectors / minimum points | Hard filters (Type 2, CCS2, CHAdeMO…) |
| Only 24h / only open now | Opening-hours filters |
| Maximum price | Applied only when the price is known |
| Preference | Balanced, closest, cheapest or fastest (scoring weights) |
| Number of sensors | How many “best station” sensors to create (1–10) |

Integration options: Open Charge Map API key and operator prices (one `operator = €/kWh` per line; the operator can be
the RIPREE code such as `ES*TSL` or part of its name).

## Entities

Per search:

- `sensor.<name>_1 … _N` – the N best stations. State = price in €/kWh (unknown when no price is known).
  Attributes include `latitude`/`longitude`, operator, address, distance, `max_power_kw`, connectors, points,
  `open_now`, `price_source`, `score`. The friendly name is the station label (`Station · 150 kW · 0.45 €/kWh`),
  while the entity id stays stable.
- `sensor.<name>_matching_stations` – count and list of results (no coordinates).
- Diagnostic: number of stations in the registry.

### Android Auto

The Android Auto app lists `sensor` entities with a location in its navigation screen. Add the best-station sensors as
*Android Auto favorites* in the companion app and they will be offered as destinations.

### Service `ripree.find_along_route`

Returns stations within a maximum detour of a route (a list of points, or a straight line between `origin` and
`destination`). Supports the same filters and returns `{results: [...]}` with `detour_km` and `route_position_km`.

## Development

HA's test harness needs a POSIX system. On Windows use WSL:

```bash
scripts/wsl_setup.sh   # once: creates ~/ripree-venv with Python 3.14 + pytest-homeassistant-custom-component
scripts/wsl_test.sh    # runs the tests
```

## Roadmap

- Validate presentation in Android Auto's desktop head unit and CarPlay (CarPlay support to be verified).
- Real-time availability (e.g. DATEX II status feeds if/when published, other operators' APIs).
- Routing-aware detours (use a routing integration instead of straight lines).
- Repairs for stale data, diagnostics, brand assets, HACS default-repository submission.

## Attribution

RIPREE: Ministerio para la Transición Ecológica y el Reto Demográfico, published through DGT NAP. Live data: Open Charge Map.
