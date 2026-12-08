# RoadZilla: System Architecture

## 1. Purpose

RoadZilla is a weather-aware truck route comparison prototype. A driver enters an origin, destination, departure date/time, cargo weight, and checkpoint interval. The application obtains truck-routing alternatives, samples forecast weather along each route at estimated arrival times, applies weather and load risk rules, and recommends a route using the required priority order.

RoadZilla is a decision-support prototype, not certified truck navigation or an official road-closure service. Drivers must verify vehicle restrictions, road conditions, and official advisories before travel.

## 2. High-level architecture

```mermaid
flowchart LR
    Driver[Truck driver] --> UI[React + TypeScript UI]
    UI --> Map[MapLibre map and route overlays]
    UI --> API[Django REST API]
    API --> Geo[Geoapify routing and geocoding]
    API --> Weather[Open-Meteo forecast / historical forecast]
    API --> Analysis[Checkpoint ETA, weather risk, load rules, route ranking]
    Analysis --> API
    API --> UI
    UI --> LocalDB[Browser IndexedDB trip history]
    Tiles[OpenFreeMap map tiles/style] --> Map
```

The frontend owns trip entry, progressive route/weather presentation, map rendering, forecast-time interaction, and browser-local trip history. The Django backend validates requests, calls external providers, processes route geometry, schedules route weather independently, computes checkpoint risk and route summaries, and streams results to the frontend. Provider credentials remain on the backend.

## 3. Technology and services

| Layer | Technology / service | Responsibility |
|---|---|---|
| Frontend | React, TypeScript, Vite | UI and client-side application |
| UI components | Ant Design | Inputs, controls, layout components |
| Mapping | MapLibre GL JS, OpenFreeMap | Map, route geometry, checkpoints and overlays |
| Browser storage | IndexedDB via Dexie.js | Saved analyses on the current browser/device |
| Backend | Python, Django, Django REST Framework | Validation, provider integration, analysis API |
| Truck routing | Geoapify Routing API, `heavy_truck` profile | Route alternatives and route geometry |
| Geocoding | Open-Meteo Geocoding API | Convert location text into coordinates |
| Weather | Open-Meteo Forecast and Historical Forecast APIs | Hourly weather values for checkpoint coordinates |
| Source/deployment | GitHub, Vercel | Source control and hosted frontend/backend |

The exact deployment configuration and provider limits depend on the configured hosting projects and API accounts.

## 4. Request and processing flow

1. The driver enters trip details and selects a checkpoint interval of 10, 25, or 50 miles.
2. The frontend sends the trip request to Django.
3. The backend validates values and geocodes origin and destination as needed.
4. Route discovery queries Geoapify using truck routing and bounded route-diversity strategies. Candidates are normalized and checked for meaningful geometric/checkpoint differences; provider-returned geometry is used rather than fabricated paths.
5. When a route is accepted, its route event is emitted to the frontend and its weather analysis starts independently. Route discovery and per-route weather work are concurrent and bounded, so a slow weather response for one route should not hold back other route geometry.
6. Each route is divided into checkpoints at the selected distance interval. The final endpoint is included where applicable.
7. The backend estimates each checkpoint's arrival time by distributing the provider's route duration proportionally over route distance. This is an approximation, not traffic-aware navigation.
8. Weather requests for checkpoint coordinates are grouped into bounded batches. The backend selects hourly weather near the checkpoint's estimated arrival time and normalizes values to the units used by the risk rules.
9. Weather thresholds and cargo-weight adjustments determine the checkpoint risk. Route risk-mile summaries and ranking are calculated from the checkpoint results.
10. The frontend displays routes, checkpoint details, risk summaries, recommendation, and forecast-time heatmap. Weather events may arrive after route geometry and may arrive in a different order for different routes.

## 5. Route discovery

The backend uses Geoapify's `heavy_truck` routing profile and bounded provider strategies/route-corridor avoidance to seek three distinct route options:

- **Route 1:** request the provider's shortest truck route first (balanced is a fallback if the short strategy fails).
- **Route 2:** request five truck-friendly strategies concurrently and select the shortest candidate that passes the route-difference checks. If those strategies converge, additional bounded requests avoid spaced points along Route 1.
- **Route 3:** calculate geographic midpoints between Routes 1 and 2 at several shared progress fractions. Concurrent provider requests route through single or paired gap waypoints while avoiding points on the existing corridors. A limited set of ordinary/avoidance requests is retained as fallback.

Route difference is checked using mileage-spaced checkpoints and distance to the other route's road geometry, not just provider strategy labels. The standard distinctness check requires at least two differing checkpoints and 15% divergence in both directions; gap-targeted candidates use a relaxed 5% in both directions, still requiring at least two differing checkpoints. Route 3 candidates are limited to at most 1.8 times the shortest selected route and are scored for divergence, with a preference for qualifying gap-targeted candidates. Route requests run concurrently with a maximum of five provider calls in flight for a search phase and a bounded budget of up to nine Route 3 probes.

Route discovery is bounded to limit latency and API-credit consumption. Gap waypoints are routing targets, not a guarantee that the provider will return a road through that exact visual gap. If the routing provider cannot return enough sufficiently distinct truck routes, the application should report that condition rather than inventing route geometry or presenting near-identical routes as meaningfully different.

Geoapify's configured truck profile has provider-defined vehicle assumptions. RoadZilla does not model every vehicle-specific restriction such as exact dimensions, axle configuration, or axle loads. A route response is not a guarantee of legal access or safety for a particular truck.

## 6. Weather checkpoints and timing

Checkpoint spacing is configurable at 10, 25, or 50 miles. Each checkpoint records its route-relative distance and coordinates, estimated arrival time, available hourly weather, and risk classification.

Checkpoint ETA is estimated from the routing provider's total duration and the checkpoint's proportional distance along the route. This does not account for traffic evolution, stops, changing speed, or local road conditions.

Weather is selected for the estimated arrival time, not merely the trip departure time. Forecast data may be unavailable for a requested date/location; unavailable data is represented as unknown and must not be treated as Low risk.

Hourly weather responses are cached using Django's local-memory cache for a limited period. This cache is process-local and is not shared across backend instances.

## 7. Weather and cargo risk

The highest applicable risk from wind, rain, snow, and cargo adjustment is assigned to each checkpoint.

| Risk | Wind | Rain | Snow |
|---|---:|---:|---:|
| Low | <25 mph | <0.10 in/hr | <0.5 in/hr |
| Moderate | 25–34 mph | 0.10–0.25 in/hr | 0.5–1.0 in/hr |
| High | 35–44 mph | 0.25–0.50 in/hr | 1.0–2.0 in/hr |
| Severe | 45–54 mph | 0.50–1.00 in/hr | 2.0–3.0 in/hr |
| No Travel | ≥55 mph | >1.00 in/hr | >3.0 in/hr |

Cargo-weight adjustments:

- Wind at or above 55 mph: No Travel for every load.
- Wind from 45–54 mph with cargo over 30,000 lb: No Travel.
- Wind from 35–44 mph with cargo over 40,000 lb: Severe.

Wind gusts are used when available; otherwise sustained wind is used. The stricter applicable weather/load classification is retained. These are screening rules supplied for the project, not validated safety standards.

## 8. Route recommendation

Routes are ranked lexicographically in this order:

1. Fewest observed Severe/No Travel miles.
2. Fewest observed High-risk miles.
3. Fewest miles with unknown weather.
4. Lowest average observed risk score.
5. Shortest estimated driving time.

Severe and No Travel miles are combined for the first ranking criterion; High-risk miles are counted separately. Average risk is calculated only over weather-covered miles. Unknown weather remains a separate penalty and is never treated as Low. A recommendation is still returned when routes exist, including when weather coverage is partial; the ranking status identifies partial coverage.

This means a route with fewer observed higher-risk miles or less unknown coverage can rank ahead of a faster route. The recommendation is a transparent prototype comparison, not a certified safety determination.

## 9. Map and heatmap

MapLibre renders provider route geometry, route selection, checkpoint markers, risk indicators, and route summaries. The weather heatmap is a corridor visualization derived from checkpoint risk values and route geometry; it is not radar imagery or a full gridded meteorological model.

The forecast slider selects a time within the 0–48-hour view. Checkpoint weather/risk and the corridor overlay update to reflect the selected forecast time. Unavailable weather is shown as unknown rather than as a safe color.

## 10. Frontend state and persistence

Route geometry and weather/risk results are delivered as separate progressive events. The UI can show accepted route geometry while its weather is still being evaluated, and update route cards/checkpoints when weather results arrive.

Completed analyses are saved in browser IndexedDB using Dexie.js. Saved trips are local to the browser/device and do not automatically synchronize. Reopening a saved analysis retains its saved route geometry and refreshes weather/risk instead of treating old weather as current.

## 11. Backend API

| Endpoint | Method | Purpose |
|---|---|---|
| `/api/health/` | GET | Backend health check |
| `/api/routes/` | POST | Non-streaming route analysis endpoint |
| `/api/routes/geometry/` | POST | Route geometry discovery without weather enrichment |
| `/api/routes/stream/` | POST | Progressive stream of accepted route geometry, per-route weather, and completion/error events |
| `/api/weather/refresh/` | POST | Refresh weather/risk for saved route geometry without route discovery |

The frontend's primary progressive workflow uses `/api/routes/stream/`. It emits route events as routes qualify, then weather events as each route's checkpoint weather finishes, followed by a completion event containing the final analysis. Geocoding is performed through the Open-Meteo Geocoding API from the frontend and is not a Django endpoint.

## 12. Deployment and secrets

The repository contains the React frontend and Django backend. The root `vercel.json` defines frontend and backend services from their respective `frontend` and `backend` roots, with `/api/*` requests rewritten to Django and other requests served by the frontend. The frontend uses its configured backend API base URL.

Backend-only secrets, including the Geoapify API key and Django secret key, belong in the backend deployment environment. They must not be committed or placed in client-exposed `VITE_` variables. Provider quotas, runtime limits, and deployment support should be checked against the active account and hosting configuration.

## 13. Known limitations

- Route alternatives and route diversity depend on provider coverage and responses for the requested trip.
- The provider's truck profile does not encode every truck's exact dimensions or axle restrictions.
- Checkpoint arrival times are proportional estimates, not traffic-aware ETAs.
- Forecasts are not observations of actual future road conditions and may be unavailable.
- The heatmap is interpolated from checkpoint weather/risk along route geometry, not a complete weather grid.
- Browser trip history is device/browser-local.
- The risk and recommendation rules are project heuristics and are not certified safety guidance.

RoadZilla helps compare weather-aware route options; the driver remains responsible for checking official restrictions and conditions.
