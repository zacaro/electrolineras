# Data sources (Phase 0 findings)

Verified on 2026-12-08.

## RIPREE (MITERD) — registry, no credentials

- Published through the DGT National Access Point as DATEX II v3 `EnergyInfrastructureTablePublication`:
  `https://nap.dgt.es/datex2/v3/miterd/EnergyInfrastructureTablePublication/electrolineras.xml`
- Public, no authentication, ~84 MB uncompressed / ~2.7 MB gzip. No `ETag`/`Last-Modified`, so the
  integration downloads it at most once per 24 h and caches the parsed result in `.storage/ripree_stations.json`.
- 12,182 sites / 36,222 charge points / 86,870 connectors. Many sites are single chargers at the same
  physical location, so the integration merges same-operator sites within 40 m (→ ~10.5k stations).
- Per site: name, operator (`ES*IBD` = Iberdrola…), address (free text lines), coordinates, opening hours
  (text label), type of site, authentication methods. Per point: connector type, mode (AC/DC), max power (W).
- **Not available:** price, real-time availability/status. `accessibility` is empty for every site.

## Open Charge Map — live status + tariff text (free API key)

- `https://api.openchargemap.io/v3/poi` requires an API key (HTTP 403 without it); keys are free.
- Provides `StatusType.IsOperational` and a free-text `UsageCost`. The tariff is parsed best-effort
  (`0,45 €/kWh`, `€0.39/kWh`, `45 cent/kWh`, `free`). Many Spanish entries have no usable tariff.
- It is not true real-time per-connector availability.

## Other NAP datasets

NAP only publishes the RIPREE dataset for charging points; there is no price or status feed.

## Operator price overrides

Because no official price feed exists, users can declare prices per operator (`Iberdrola = 0.45`).
Priority: user override > Open Charge Map parsed price > unknown.

## Car UIs

The Android Auto documentation states the navigation screen lists `zone`, `person`, `sensor` and
`device_tracker` entities that have a location. Hence best-station sensors carry `latitude`/`longitude`
attributes and their friendly name contains the station, power and price. CarPlay behaviour has not been
verified (docs page unavailable) — see the roadmap in the README.
