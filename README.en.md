# Electrolineras España (RIPREE) for Home Assistant

[![hacs](https://img.shields.io/badge/HACS-Custom-orange.svg)](https://hacs.xyz)
[![Tests](https://github.com/zacaro/electrolineras/actions/workflows/test.yaml/badge.svg)](https://github.com/zacaro/electrolineras/actions/workflows/test.yaml)
[![Validate](https://github.com/zacaro/electrolineras/actions/workflows/validate.yaml/badge.svg)](https://github.com/zacaro/electrolineras/actions/workflows/validate.yaml)

[🇪🇸 Español](README.md) · 🇬🇧 English · [🇵🇹 Português](README.pt.md)

Find the **best EV charging station in Spain** by your own criteria (near you or along a route), using the official
**RIPREE** registry (MITERD) enriched with **Open Charge Map**. The top results show up as navigable destinations in
the Home Assistant **Android Auto** app, with the price per kWh.

> Status: `0.1.0`, first working version ([changes](CHANGELOG.md)). What each source provides: [docs/data-sources.md](docs/data-sources.md).

## How it works

- The RIPREE registry (~10,000 stations, 36,000 charge points) is downloaded once a day from the DGT National Access
  Point and cached locally. It has location, operator, connector types, power and opening hours, **but no price and no
  live availability**.
- Optionally, a free [Open Charge Map API key](https://openchargemap.org/site/develop/api) adds out-of-service
  detection and the tariff text (parsed to €/kWh when possible).
- You can also declare **prices per operator** (`Iberdrola = 0.45`), which take priority over any other price.
- Each *search* ranks stations around a tracked entity (a zone, a person or a device tracker) and updates when it moves.

## Installation (HACS)

[![Open your Home Assistant instance and install this repository through HACS.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=zacaro&repository=electrolineras&category=integration)

The button opens your Home Assistant (the first time it asks for your instance URL) and takes you to this repository in HACS. Or manually:

1. HACS → Integrations → ⋮ → Custom repositories → add `https://github.com/zacaro/electrolineras` as *Integration*.
2. Install **Electrolineras España (RIPREE)** and restart Home Assistant.
3. Settings → Devices & services → Add integration → **Electrolineras España (RIPREE)**, or directly with this button:
   [![Add this integration to your Home Assistant.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=ripree)
   The first start downloads the registry (~3 MB).

## Configuration

Add searches from the integration page (**Add search**). Each search has:

| Option | Description |
|---|---|
| Origin | `zone`, `person`, `device_tracker` or `sensor` with coordinates |
| Radius | Search radius in km |
| Minimum power / connectors / minimum points | Hard filters (Type 2, CCS2, CHAdeMO…) |
| Only 24h / only open now | Opening-hours filters |
| Only operational / only public | Use Open Charge Map status and usage type: “operational” requires OCM to confirm it works (no results without an OCM key); “public” drops stations OCM reports as private. RIPREE has no access information |
| Only with known price | Drops stations without a price (from OCM or your operator prices) |
| Only with direct payment | Only stations RIPREE lists as accepting bank card or NFC, with no app or RFID card. Stations without payment data are dropped |
| Maximum price | Applied only when the price is known |
| What matters most | Balanced, closest, cheapest or fastest (scoring weights) |
| Number of sensors | How many “best station” sensors to create (1–9) |

Integration options: Open Charge Map API key and operator prices (one `operator = €/kWh` per line; the operator can be
the RIPREE code such as `ES*TSL` or part of its name).

## Entities

Per search:

- `sensor.<name>_1 … _N`: the N best stations. State = price in €/kWh (unknown when no price is known).
  Attributes include `latitude`/`longitude`, operator, address, distance, `max_power_kw`, `power_tier`, connectors,
  points, `open_now`, `price_source` and `score`. The entity id stays stable.
- `sensor.<name>_matching_stations`: count and list of results (no coordinates).
- `geo_location.<name>_1 … _N`: one marker per station (state = distance in km) for HA's **native map**.
- Diagnostic: number of stations in the registry.

### Names and icons in the car

Android Auto **sorts entities alphabetically by name**, truncates names at ~13 characters and shows the state (the
price) below. So the name is `rank - station name` (e.g. `1 - Mercado de abastos`): the rank comes first so
alphabetical order matches the ranking and these entities list before others. If the RIPREE name is just a code, the
address is used. That is also why the maximum is 9 sensors per search (`10` would sort before `2`).

The power is conveyed by the icon, computed from the connectors you filtered for: under 22 kW
`battery-charging-low`, 22–50 kW `battery-charging-medium`, 50 kW or more `battery-charging-high`. The colour is
decided by the car app, not by the integration.

### Links and map

Every station has `maps_url` (Google Maps) and, when it matches an Open Charge Map point, `ocm_url` in its attributes.
HA does not render attributes as links, but you can use them in a Markdown card:

```yaml
type: markdown
content: >
  {% for s in state_attr('sensor.home_matching_stations', 'stations') %}
  - [{{ s.operator }} · {{ s.max_power_kw }} kW]({{ s.maps_url }})
    {%- if s.ocm_url %} ([OCM]({{ s.ocm_url }})){% endif %}
  {% endfor %}
```

The `geo_location` markers appear automatically on HA's **Map** panel. For your own map card use
`geo_location_sources: [ripree]` or list the sensors directly (they carry `latitude`/`longitude`).

### Android Auto

The Home Assistant app lists `sensor` entities with a location in its navigation screen. Add the best-station sensors
as *Android Auto favorites* in the app and they will be offered as destinations.

The integration gives you the reference to decide with: rank, icon, price and **straight-line** distance from your
origin. The real route and distance are calculated by your navigation app (Waze, Google Maps…) when you pick the station.

### Service `ripree.find_along_route`

Finds stations near your trip. Give it the route as a list of points (`route`) or as `origin` and `destination`, and it
returns the stations within a maximum detour (`max_detour_km`). It supports the same filters and returns
`{results: [...]}` with `detour_km` and `route_position_km`.

With `origin` and `destination` the reference path is the direct segment between them, and detours are measured in a
straight line: a reference to compare and rank stations, while your navigation app takes care of the exact road. If you
know the itinerary, pass it in `route` with as many points as you like.

## Notices and diagnostics

- **Open Charge Map key rejected:** Home Assistant opens a reauthentication flow to enter a new key. Meanwhile the search
  keeps running on RIPREE data and does not retry with the bad key.
- **Out-of-date registry:** if the RIPREE registry has not been refreshed for more than 3 days, a notice appears under
  *Settings → System → Repairs*. It is downloaded every 24 h and the notice clears itself when it updates again.
- **Origin without a location:** if a search's origin entity has no coordinates for about 45 minutes, a notice with its
  name appears too.
- **Diagnostics:** on the integration page, *Download diagnostics* includes the registry status and each search's criteria
  and results. The OCM key and the origin's location are redacted.

## Translations

Spanish, English and Portuguese.

## Disclaimer

- Unofficial project: not affiliated with or endorsed by MITERD, the DGT or Open Charge Map.
- Part of the code and documentation was developed with the help of AI tools, and has been reviewed and tested by the author.
- RIPREE and Open Charge Map data may be outdated or incorrect (status, price, access). Operator prices are entered by you.
- Do not operate the car's screen while driving.
- The software is provided “as is”, without warranty (see the [MIT license](LICENSE)).

## Attribution

RIPREE: Ministerio para la Transición Ecológica y el Reto Demográfico, published through DGT NAP.
Live data: Open Charge Map. Code license: [MIT](LICENSE).
