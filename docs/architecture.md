# RoadZilla Architecture

## Overview

RoadZilla helps truck drivers compare routes based on weather conditions, cargo weight, and estimated travel time.

The application generates route alternatives, analyzes weather along each route, applies load-specific risk rules, and recommends the safest practical route.

## Technology Stack

### Frontend
- React
- TypeScript
- Vite
- Ant Design
- MapLibre GL JS
- OpenFreeMap
- IndexedDB with Dexie.js

### Backend
- Python
- Django
- Django REST Framework

### External APIs
- Geoapify Routing API (`heavy_truck` profile and route preferences)
- Open-Meteo Geocoding API
- Open-Meteo Forecast API

### Hosting
- Vercel for the frontend
- Vercel for the Django backend
- GitHub for source control

## System Architecture

The frontend handles user interaction and map visualization. Django validates trip input, retrieves truck routes from Geoapify, creates route checkpoints, estimates checkpoint arrival times, and enriches them with Open-Meteo hourly weather and weather-only risk. Cargo-specific risk adjustment, risk-mile summaries, and route recommendation are implemented in the route analysis layer.

The backend communicates with Geoapify and Open-Meteo. It returns normalized route geometry, distance, duration, vehicle-profile metadata, provider notices, checkpoint coordinates and estimated arrival times, hourly weather values, and weather-only risk. Missing weather is marked unavailable. Raw hourly responses are cached by rounded coordinate and forecast/archive window for 30 minutes in Django local-memory cache; cache entries are process-local and expire automatically.

## External APIs

### Geoapify Routing API

The Django backend calls Geoapify's Routing API with `mode=heavy_truck`. It requests six standard strategies (balanced, short, less-maneuvers, and toll/ferry/highway avoidance), normalizes GeoJSON geometry, distance, and travel time, and compares routes using equally spaced samples along their full geometry. A candidate must differ across a substantial part of the journey; a small local detour is not accepted as a separate route. If the first strategies overlap, the backend probes bounded alternatives using multiple location barriers along existing route corridors. Checkpoint comparison uses the selected 10/25/50-mile interval. Instead of a fixed percentage, a route pair needs at least one distinct checkpoint in each direction, while full-path geometry deduplication remains the primary protection against near-identical routes. This lets the provider choose practical roads rather than forcing long detours. The backend probes up to 60 bounded corridor-avoidance requests in batches of six, stopping early when three routes pass; it returns a clear error rather than near-duplicates if the network/provider cannot satisfy the threshold. The attempt budget is bounded because each request consumes provider credits.

The key is read from the backend environment (`GEOAPIFY_API_KEY`) and is never exposed to Vite. Geoapify's fixed heavy-truck profile supports up to 40 metric tonnes and 4.1 m height; the integration does not apply exact custom width, length, axle load, or axle-count restrictions. The backend estimates current vehicle weight from the configured empty weight plus cargo payload and rejects estimated weight above 40,000 kg.

Geoapify route strategies are separate API calls and consume credits. A route response is not a guarantee that every restriction is captured or that the route is safe/legal for a specific truck. Verify actual vehicle details and restrictions before driving.

### Open-Meteo

Used to obtain weather forecasts for route checkpoints.

The backend requests hourly weather at checkpoint coordinates and selects the nearest hourly value to each estimated arrival time. Forecasts use the Forecast API for up to 16 days; past dates use the Historical Forecast API where available (coverage from 2022). Locations are batched in groups of up to 25. Units are normalized to °F, mph, inches/hour, and percent.

Raw hourly responses are cached per rounded coordinate and forecast/archive window for 30 minutes using Django local-memory cache. Missing or out-of-window weather is marked unavailable rather than treated as safe.

### MapLibre and OpenFreeMap

MapLibre GL JS renders the interactive map.

OpenFreeMap provides the map style and tiles. RoadZilla displays route geometry, checkpoints, risk markers, and a translucent corridor risk heatmap in an SVG overlay. Heat colors are interpolated between checkpoint risk values and follow the route geometry; the selected route is emphasized. The 0–48-hour slider changes the checkpoint forecast values feeding the overlay. Gray denotes unavailable weather. This is a checkpoint-derived risk visualization, not a gridded radar/weather map.

## Route Analysis

A route analysis request follows these steps:

1. Validate the trip details.
2. Geocode the origin and destination.
3. Request route alternatives.
4. Process route geometry.
5. Generate checkpoints at the selected interval (implemented).
6. Estimate arrival time proportionally by route distance and provider duration (implemented; approximate).
7. Fetch and normalize hourly weather at checkpoints (implemented; missing values remain unavailable).
8. Apply weather threshold screening and cargo-specific adjustments (implemented).
9. Calculate risk-mile summaries, keeping missing weather unknown (implemented).
10. Rank routes and return a recommendation using available weather/coverage (implemented).

## Checkpoints and ETA

Checkpoints are placed along the route at the selected interval:

- 10 miles
- 25 miles
- 50 miles

Each checkpoint contains its location, distance from the route start, estimated arrival time, weather data, and risk category.

The ETA calculation distributes the route's estimated duration proportionally by distance. This is an approximation and does not fully account for traffic changes, stops, or varying speeds.

## Weather Risk Rules

| Risk | Wind | Rain | Snow |
|---|---:|---:|---:|
| Low | <25 mph | <0.10 in/hr | <0.5 in/hr |
| Moderate | 25–34 mph | 0.10–0.25 in/hr | 0.5–1.0 in/hr |
| High | 35–44 mph | 0.25–0.50 in/hr | 1.0–2.0 in/hr |
| Severe | 45–54 mph | 0.50–1.00 in/hr | 2.0–3.0 in/hr |
| No Travel | ≥55 mph | >1.00 in/hr | >3.0 in/hr |

### Load-specific rules

- Wind ≥55 mph: No Travel for any load.
- Wind 45–54 mph and load >30,000 lb: No Travel.
- Wind 35–44 mph and load >40,000 lb: Severe.

The highest applicable weather and cargo-adjusted risk at a checkpoint is used. Wind gusts are used when available, otherwise sustained wind. Risk-mile summaries are implemented; unavailable weather remains unknown and is not counted as Low.

## Route Recommendation

Routes are ranked using the following priorities:

1. Fewest Severe-risk miles
2. Fewest High-risk miles
3. Lowest average risk
4. Shortest estimated travel time

This is a lexicographic ranking. A route with fewer Severe-risk miles ranks higher even if it takes longer.

The response includes the recommended route ID and ranking criteria/status. Ranking is a prototype heuristic, not a validated safety model.

## API Endpoints

| Endpoint | Purpose |
|---|---|
| `GET /api/health/` | Health check |
| `GET /api/geocode/` | Location search |
| `POST /api/routes/` | Generate three truck routes with full-path deduplication and progressive checkpoint-based corridor avoidance, then return checkpoint weather/risk |
| `POST /api/weather/refresh/` | Refresh weather and cargo-adjusted risk for saved route geometry without rerouting |
| `GET /api/config/` | Application configuration |

`/api/routes/` returns route geometry, distance, duration, checkpoints, estimated arrival times, hourly weather, cargo-adjusted risk summaries, route ranking, and recommendation. `/api/weather/refresh/` accepts three saved geometries and refreshes their checkpoint weather and ranking without calling Geoapify. This is used when reopening browser-local saved analyses.

## Browser Trip History

Completed analyses are automatically saved in browser IndexedDB using Dexie.js. Users can reopen or delete recent analyses. Reopening preserves saved route geometry and recalculates checkpoint weather/risk only, so old weather is not presented as current. Saved data is specific to the browser/device and does not automatically synchronize.

## Deployment

The React frontend will be deployed to Vercel as a static application.

The Django backend will be deployed to Vercel using its supported Django/Python runtime. Django will remain a conventional application, with Vercel managing the execution environment.

The frontend and backend will be deployed as separate Vercel projects from the same GitHub repository.

## External Services and Quotas

- Geoapify Routing API for its fixed heavy_truck profile (API key and daily credits apply)
- Open-Meteo for geocoding and planned forecasts
- OpenFreeMap for map tiles
- GitHub for source control
- Vercel is the planned hosting target; verify its current Python/Django support and limits before deployment

Do not assume every provider is free for production use. Check current account plans and quotas before deployment.

## Limitations

- Weather forecasts are estimates and do not represent live road conditions.
- Geoapify uses a fixed heavy_truck profile; exact vehicle dimensions and axle loads are not applied. Verify actual restrictions and vehicle details.
- Geoapify may not provide three truck corridors meeting the checkpoint-based route-difference check for every trip; bounded avoidance attempts are used, then the app errors instead of displaying near-duplicates.
- ETA estimation is approximate.
- Browser trip history is not synchronized across devices.
- Free hosting may have execution limits or cold starts.

RoadZilla provides weather-aware route comparison and does not replace official road restrictions or driver judgment.
