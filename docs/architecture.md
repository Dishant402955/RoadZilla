# RoadZilla: System Architecture

## 1. Purpose

RoadZilla is a weather-aware truck route comparison prototype. A driver enters an origin, destination, departure date/time, cargo weight, and checkpoint interval. The application obtains truck-routing alternatives, samples forecast weather along each route at estimated arrival times, applies weather and load risk rules, and recommends a route using the required priority order.

RoadZilla is a decision-support prototype, not certified truck navigation or an official road-closure service. Drivers must verify vehicle restrictions, road conditions, and official advisories before travel.

## 2. System architecture

The diagrams below separate the **deployment boundary**, **application components**, and **external providers**. RoadZilla has two Vercel services: the React/Vite frontend and the Django backend. The browser calls Django through the `/api/*` rewrite. Open-Meteo geocoding and OpenFreeMap map tiles/styles are browser-side requests; Geoapify routing/reverse geocoding and Open-Meteo checkpoint weather are backend-side requests.

### 2.1 Deployment and service boundaries

```mermaid
flowchart TB
    Driver[Driver]
    subgraph Browser[User browser]
        UI[RoadZilla React app<br/>Trip form and planner state]
        Map[MapLibre map<br/>Routes, checkpoints, risk overlay]
        Local[IndexedDB<br/>Saved analyses on this browser]
    end

    subgraph Vercel[Vercel deployment]
        Frontend[Vite frontend service<br/>Serves React app and static assets]
        Rewrite[Routing rewrite<br/>/api/* to backend, /* to frontend]
        Backend[Django service<br/>Django REST Framework API]
    end

    subgraph Providers[External third-party services]
        Geo[Geoapify Routing API<br/>heavy_truck route alternatives]
        GeoReverse[Geoapify Reverse Geocoding API<br/>Optional checkpoint locality names]
        MeteoGeo[Open-Meteo Geocoding API<br/>Place name to coordinates]
        MeteoWeather[Open-Meteo Forecast API<br/>Hourly checkpoint weather]
        MeteoArchive[Open-Meteo Historical Forecast API<br/>Archived forecast for past departure times]
        Tiles[OpenFreeMap<br/>Map style and vector tiles]
    end

    Driver --> UI
    UI --> Frontend
    Frontend --> UI
    UI -->|/api/* requests and SSE stream| Rewrite
    Rewrite --> Backend
    Backend -->|Truck route requests; backend API key| Geo
    Geo -->|Route geometry and duration| Backend
    Backend -->|Reverse geocode checkpoint coordinates; same backend key| GeoReverse
    GeoReverse -->|Nearby locality and region names| Backend
    Backend -->|Forecast requests; no Open-Meteo key| MeteoWeather
    Backend -->|Past forecast requests; no Open-Meteo key| MeteoArchive
    MeteoWeather --> Backend
    MeteoArchive --> Backend
    Backend -->|Route/weather results| Rewrite
    Rewrite -->|JSON or Server-Sent Events| UI
    UI -->|Location search directly from browser| MeteoGeo
    MeteoGeo -->|Names and coordinates| UI
    Map -->|Style and map tile requests| Tiles
    Tiles --> Map
    UI -->|Save/load completed trip| Local
    Local --> UI
```

**Deployment notes:** Vercel hosts the frontend and backend as separate services. Its rewrite sends `/api/*` to Django and other paths to the frontend. `GEOAPIFY_API_KEY` is configured only in the backend environment and is used for truck routing and optional checkpoint reverse geocoding. Open-Meteo's public forecast/geocoding endpoints used here do not require a key. Map style and tile requests are made by MapLibre in the browser. Django has a default SQLite configuration, but route analyses are not stored in a backend database; saved analyses live in browser IndexedDB.

### 2.2 Application components and request/data flow

```mermaid
flowchart TB
    subgraph Frontend[Frontend - React and TypeScript]
        Form[Trip form components<br/>Origin, destination, departure, load, interval]
        Planner[Planner state and orchestration<br/>useTripPlanner / PlannerHome]
        GeoSearch[Location autocomplete<br/>Open-Meteo geocoding client]
        APIClient[Route API client<br/>JSON requests and SSE event reader]
        Results[Route results UI<br/>Route cards, notices, recommendation]
        MapUI[Map components<br/>MapLibre routes, checkpoints, endpoints]
        Timeline[Forecast timeline<br/>0-48 hour selection and heatmap update]
        Saved[Saved analyses<br/>Dexie.js over browser IndexedDB]
    end

    subgraph Backend[Django backend - Django REST Framework]
        Views[HTTP endpoint layer<br/>Validate response and stream events]
        Validation[Request validation<br/>Normalize trip and saved route input]
        RouteDiscovery[Route discovery coordinator<br/>Concurrent provider strategies and route diversity]
        GeoClient[Geoapify client<br/>Build provider request and handle errors]
        Geometry[Geometry pipeline<br/>Normalize, measure, checkpoint, compare routes]
        WeatherOrch[Weather enrichment<br/>Checkpoint creation and batch scheduling]
        ETA[Arrival-time estimator<br/>Route duration distributed by distance]
        Timezone[Timezone resolution<br/>timezonefinder and UTC matching]
        WeatherClient[Open-Meteo weather client<br/>Forecast/archive request and cache]
        Risk[Weather and cargo risk engine<br/>Wind, rain, snow and load thresholds]
        Rank[Route summary and ranking<br/>Severe, High, unknown, average risk, duration]
        Cache[(Django local-memory cache<br/>Weather 30 min; place names 7 days)]
    end

    GeoSearch -->|Coordinates| Form
    Form --> Planner
    Planner --> APIClient
    APIClient -->|POST /api/routes/stream/| Views
    APIClient -.->|Other endpoints: /routes/, /routes/geometry/, /weather/refresh/, /health/| Views
    Views --> Validation
    Validation --> RouteDiscovery
    RouteDiscovery --> GeoClient
    GeoClient -->|Truck routing request| Geoapify[(Geoapify Routing API)]
    GeoReverse[(Geoapify Reverse Geocoding API)]
    Geoapify -->|Candidate route geometry and duration| GeoClient
    WeatherOrch -->|Optional checkpoint locality lookup| GeoReverse
    GeoReverse -->|Locality names; cached for 7 days| WeatherOrch
    GeoClient --> Geometry
    Geometry -->|Accepted route geometry| Views
    Views -->|route SSE event| APIClient
    Geometry --> WeatherOrch
    WeatherOrch --> ETA
    WeatherOrch --> Timezone
    ETA --> WeatherOrch
    Timezone --> WeatherOrch
    WeatherOrch --> WeatherClient
    WeatherClient -->|Forecast request| MeteoForecast[(Open-Meteo Forecast API)]
    MeteoForecast -->|Hourly forecast| WeatherClient
    WeatherClient -->|Past forecast request| MeteoHistorical[(Open-Meteo Historical Forecast API)]
    MeteoHistorical -->|Archived hourly forecast| WeatherClient
    WeatherClient <--> Cache
    WeatherClient --> Risk
    Risk --> Rank
    Rank --> Views
    WeatherOrch -->|weather SSE event per route| Views
    Views -->|weather and complete SSE events| APIClient
    APIClient --> Results
    APIClient --> MapUI
    Results --> Timeline
    Timeline --> MapUI
    Planner --> Saved
    Saved --> Planner
```

### 2.3 Component responsibilities

| Component | Responsibility |
|---|---|
| Trip form and planner state | Collect trip inputs and coordinate the planning UI state. |
| Location autocomplete | Search place names using Open-Meteo Geocoding API directly from the browser; return selected coordinates to the trip form. |
| Route API client | Send trip requests to Django, read progressive Server-Sent Events (SSE), and update route/weather state as events arrive. |
| Route results UI | Present route cards, warnings, risk summaries, and the recommended option. |
| MapLibre components | Render provider route geometry, selected route, endpoints, checkpoints, risk markers, and the corridor heatmap. |
| Forecast timeline | Select a forecast hour in the 0–48-hour view and update the visible checkpoint weather/risk layer. |
| Saved analyses | Store and retrieve completed analyses in browser IndexedDB through Dexie.js; no cross-device sync. |
| Django endpoint layer | Expose health, route, geometry, progressive stream, and saved-route weather-refresh endpoints. |
| Request validation | Validate and normalize trip inputs, departure time, cargo weight, checkpoint spacing, and saved route geometry. |
| Route discovery | Run bounded Geoapify route strategies concurrently and seek distinct truck-route alternatives. |
| Geometry pipeline | Normalize provider geometry, measure route distance/duration, evaluate route diversity, and prepare checkpoints. |
| Weather enrichment | Build checkpoint shells, estimate arrival times, group checkpoint weather requests, and attach returned weather. |
| Timezone/ETA components | Resolve the origin's timezone with timezonefinder and estimate checkpoint arrival from route duration and distance. |
| Weather client/cache | Query Open-Meteo forecast or historical-forecast endpoints; reuse cached coordinate-level responses. |
| Risk engine | Classify checkpoint weather and apply the specified cargo-weight adjustments. |
| Route ranking | Summarize risk miles and rank alternatives using the documented priority order. |
| Vercel | Host frontend and backend services and route `/api/*` requests to Django. |
| Geoapify | External truck-routing and reverse-geocoding provider; requires `GEOAPIFY_API_KEY` on the backend. |
| Open-Meteo | External geocoding and weather provider; public endpoints used by this project require no API key. |
| OpenFreeMap | External map style/vector-tile provider used by MapLibre in the browser. |

## 3. Technology and services

| Layer | Technology / service | Responsibility |
|---|---|---|
| Frontend | React, TypeScript, Vite | UI and client-side application |
| UI components | Ant Design | Inputs, controls, layout components |
| Mapping | MapLibre GL JS, OpenFreeMap | Map, route geometry, checkpoints and overlays |
| Browser storage | IndexedDB via Dexie.js | Saved analyses on the current browser/device |
| Backend | Python, Django, Django REST Framework | Validation, provider integration, analysis API |
| Truck routing | Geoapify Routing API, `heavy_truck` profile | Route alternatives and route geometry |
| Checkpoint place names | Geoapify Reverse Geocoding API | Optional nearby locality names for checkpoint display |
| Geocoding | Open-Meteo Geocoding API | Convert location text into coordinates |
| Weather | Open-Meteo Forecast and Historical Forecast APIs | Hourly weather values for checkpoint coordinates |
| Source/deployment | GitHub, Vercel | Source control and hosted frontend/backend |

The exact deployment configuration and provider limits depend on the configured hosting projects and API accounts.

## 4. Request and processing flow

1. The driver enters trip details and selects a checkpoint interval of 10, 25, or 50 miles.
2. The frontend sends the trip request to Django.
3. The frontend resolves origin and destination text through Open-Meteo Geocoding and sends coordinates; the backend validates the trip and resolves the origin timezone.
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
