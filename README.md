# RoadZilla

RoadZilla is a truck-route comparison prototype that is being built to combine truck routing, weather conditions, cargo load, and travel time.

## What the application does

Enter the trip details:

- Origin and destination
- Departure date and time
- Load weight

The frontend provides live place autocomplete and geocodes origin/destination with the Open-Meteo Geocoding API. Selecting a suggestion retains its coordinates and places the trip on the map; manually entered places are geocoded on submit. Route geometry, route distance, and drive time come from Geoapify Routing API using its fixed `heavy_truck` profile through a server-side Django endpoint. The backend requests balanced, short, fewer-maneuvers, toll-avoiding, ferry-avoiding, and highway-avoiding routes. It deduplicates paths using sampled geometry and uses checkpoint-based corridor avoidance progressively when candidate routes overlap. It only requires a genuinely different checkpoint between a route pair, while full-path geometry deduplication rejects near-identical roads. This avoids forcing large detours with a fixed checkpoint percentage. If the provider/network cannot supply them, the request returns a clear error rather than near-duplicates. The backend generates checkpoints along the returned road geometry, estimates arrival time by distributing route duration proportionally by distance, and requests hourly Open-Meteo weather at each checkpoint. Wind, gusts, rain, snowfall, temperature, precipitation probability, weather code, and threshold-based weather risk are returned with the route. Weather requests are batched by up to 25 coordinates. Raw hourly responses are cached per rounded checkpoint coordinate and forecast/archive window for 30 minutes using Django local-memory cache, so repeated and overlapping trips can reuse provider data. This cache is per backend process and is an optimization, not shared persistence. Forecasts are available up to 16 days ahead; past departures use Open-Meteo's archived forecast service where available (coverage from 2022). Missing/out-of-window weather is explicitly marked unavailable rather than treated as safe.

The checkpoint risk screen classifies weather into Low, Moderate, High, Severe, and No Travel using the thresholds below. It uses forecast wind gusts when available, otherwise sustained wind, plus hourly rain and snowfall. The route-risk engine applies the documented payload/wind rules, calculates risk miles, and ranks routes when all three routes have complete checkpoint weather. Missing weather is unknown, never Low.

RoadZilla compares routes using these priorities, in order:

1. Fewest Severe-or-No-Travel miles
2. Fewest High-risk miles (High category only, after Severe/No Travel miles)
3. Lowest average risk
4. Shortest travel time

## What the driver can see

The route-results screen shows Geoapify truck-route alternatives, distance and drive time, Open-Meteo hourly weather, checkpoint risk, risk-mile summaries, route ranking, and a recommended route even when weather coverage is partial. Checkpoint popups show weather risk and any cargo-rule adjustment. The interactive 0–48-hour forecast slider updates a continuous, translucent weather-risk heatmap along the actual road geometry and the checkpoint markers. The corridor heatmap interpolates risk between forecast checkpoints; it is not a radar/grid weather layer. Unknown checkpoint intervals are gray, never low-risk.

RoadZilla is a student prototype for route comparison, not dispatch software or certified truck navigation. Forecasts are not observations of road conditions, checkpoint ETAs are proportional estimates, and weather risk thresholds are screening logic rather than official closure guidance. Verify official advisories and vehicle restrictions before driving.

## Weather risk thresholds

| Condition |         Low |  Moderate |      High |    Severe | No Travel |
| --------- | ----------: | --------: | --------: | --------: | --------: |
| Wind      |     <25 mph | 25–34 mph | 35–44 mph | 45–54 mph |   ≥55 mph |
| Rain      | <0.10 in/hr | 0.10–0.25 | 0.25–0.50 | 0.50–1.00 |     >1.00 |
| Snow      |  <0.5 in/hr |   0.5–1.0 |   1.0–2.0 |   2.0–3.0 |      >3.0 |

## Load-based risk rules

These documented prototype rules adjust the checkpoint risk using cargo payload weight (not gross truck weight):

- Wind speed of 55 mph or higher means No Travel for any load.
- Wind speed of 45–54 mph means No Travel when cargo is greater than 30,000 lb.
- Wind speed of 35–44 mph means Severe risk when cargo is greater than 40,000 lb.
- The wind value is gust speed when available, otherwise sustained wind. The stricter of weather risk and load-adjusted risk is used.

Risk miles are estimated by assigning each checkpoint risk to the segment since the previous checkpoint. Severe-risk mileage includes Severe and No Travel segments; No Travel miles are also reported separately. Unknown forecast segments are reported separately and penalized when comparing routes; the prototype still recommends the best route using available weather, coverage, and drive time. Ranking prioritizes fewest Severe-or-No-Travel miles, fewest High-category miles, lowest average risk score, then shortest drive time. These are transparent prototype screening rules, not validated safety guidance.

## Technology

The frontend is React + TypeScript + Vite, with Ant Design and MapLibre GL JS. The backend is Django + Django REST Framework and proxies Geoapify truck routing and Open-Meteo checkpoint weather. Provider requests stay server-side; Open-Meteo geocoding remains in the frontend.

## Frontend UI conventions

See [the component library guide](docs/component-library.md) for Ant Design usage and styling conventions.

## Frontend Setup

The React frontend is located in `frontend/` and uses Vite, TypeScript, Ant Design for UI components, MapLibre GL JS for maps, and Dexie for browser-side trip history.

```bash
cd frontend
npm install
npm run dev
```

To verify a production build:

```bash
npm run build
```

## Backend Setup (Geoapify Truck Routing)

1. Create a free Geoapify project at <https://myprojects.geoapify.com/> and copy an API key with **Routing API** access. The key is for the Geoapify Routing API, not the Geocoding API.
2. Set up the backend:

```bash
cd backend
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -r requirements.txt
cp .env.example .env
```

3. Open `backend/.env` and set `GEOAPIFY_API_KEY` to your key. Also set a strong `DJANGO_SECRET_KEY`. Never put the Geoapify key in `frontend/.env`, a `VITE_` variable, or browser code.
4. Start Django:

```bash
.venv/bin/python manage.py runserver 127.0.0.1:8000
```

5. In another terminal, run the frontend. Set `VITE_API_BASE_URL=http://127.0.0.1:8000` in `frontend/.env.local` if using a different backend address.

The integration uses Geoapify's fixed `heavy_truck` profile (maximum 40 metric tonnes and 4.1 m height). It does **not** send custom width, length, axle load, or axle count restrictions. The backend estimates current weight as the configured empty truck weight plus the entered cargo payload and rejects a request above the configured gross vehicle weight or 40,000 kg. Default empty weight is an estimate, so configure it for the intended vehicle. This is a prototype route aid, not certified navigation or a guarantee of legal passage.

The backend requests six standard heavy-truck strategies (balanced, short, fewer-maneuvers, and toll/ferry/highway avoidance), then checks full route geometry and checkpoint differences. When routes overlap, it progressively avoids checkpoint locations on the latest selected route and accepts a candidate with at least one distinct checkpoint per route pair; full-path geometry deduplication rejects near-identical corridors. If needed, it makes up to 60 bounded additional requests in batches of six using multiple location barriers, stopping early when three routes pass. These additional Geoapify requests consume credits. The stricter checkpoint-diversity rule has automated synthetic tests; a fresh live-provider verification is still needed because the remote execution environment did not have the Geoapify API key configured.

## Technical Documentation

- [System Architecture](docs/architecture.md)
- [Execution Plan](docs/execution-plan.md)

## Current prototype status

- Implemented: trip form, Geoapify heavy-truck route alternatives and geometry, provider distance/drive time, MapLibre route overlay, start/finish markers, direction arrows, selectable route cards, backend checkpoint generation and proportional ETA, batched Open-Meteo hourly weather, cargo-adjusted checkpoint risk, risk-mile summaries, route ranking, and recommendation even with partial forecast coverage.
- Implemented: origin/destination geocoding with Open-Meteo, coordinate-based map placement, and location-search error/loading states.
- Implemented: 30-minute per-coordinate Open-Meteo response cache; cache misses are batched, expired entries are refetched, and absent weather values remain unknown.
- Implemented: Django route endpoint with server-side Geoapify API key, fixed heavy-truck profile, route alternatives, response validation, and provider error handling.
- Implemented: automatic browser-local trip history with Dexie/IndexedDB, recent analyses, and delete. Completed analyses are saved automatically. Opening a saved trip reuses its stored route geometry, distance, and duration, and refreshes checkpoint weather and cargo-adjusted risk only. It does not rerun route generation or show the old weather snapshot as current.
- Remaining deliverables: deploy the frontend/backend and record the 5–10 minute walkthrough. The user confirms project testing is complete. Saved history stays in the current browser profile and is not synced to an account or backend.
- Live Geoapify routing requires `GEOAPIFY_API_KEY` in `backend/.env`. Open-Meteo forecast endpoints currently require no API key for this prototype. See [the implementation checklist](docs/implementation-checklist.md) and [execution plan](docs/execution-plan.md).

- Implemented: interactive 0–48 hour forecast timeline, continuous checkpoint-derived risk heatmap along route geometry, and forecast-colored checkpoint markers. Heat colors interpolate between hourly checkpoint risks; unknown intervals are gray/unknown. Cargo wind rules are applied to the selected hour.
