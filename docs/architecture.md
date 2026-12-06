# RoadZilla Architecture

## Overview

RoadZilla helps truck drivers compare routes based on weather conditions, cargo weight, and estimated travel time.

The application generates route alternatives, analyzes weather along each route, applies load-specific risk rules, and recommends the safest practical route.

## Technology Stack

### Frontend
- React
- TypeScript
- Vite
- Tailwind CSS
- MapLibre GL JS
- OpenFreeMap
- IndexedDB with Dexie.js

### Backend
- Python
- Django
- Django REST Framework

### External APIs
- openrouteservice Geocoding API
- openrouteservice Directions API
- Open-Meteo Forecast API

### Hosting
- Vercel for the frontend
- Vercel for the Django backend
- GitHub for source control

## System Architecture

The frontend handles user interaction and map visualization. The Django backend performs route analysis, weather processing, risk calculations, and route recommendation.

The backend communicates with external routing and weather APIs. It returns the analyzed routes and checkpoint data to the frontend, which displays them on the map and saves completed analyses in the browser.

## External APIs

### openrouteservice

Used for location search and route generation.

The Geocoding API converts entered locations into coordinates. The Directions API provides route geometry, distance, duration, and available route alternatives.

The routing integration will be kept modular so the provider can be changed without rewriting the risk engine or frontend.

The hosted alternative-route feature has distance limitations, and the service is not a dedicated truck-routing engine. We must validate that it can provide useful alternatives for our demonstration routes.

### Open-Meteo

Used to obtain weather forecasts for route checkpoints.

The backend will request weather for checkpoint coordinates and estimated arrival times. Weather values will be converted into consistent units before risk calculations.

Requests will be batched and cached where possible to reduce API usage.

Missing weather data will be marked as Unknown rather than treated as safe.

### MapLibre and OpenFreeMap

MapLibre GL JS renders the interactive map.

OpenFreeMap provides the map style and tiles. RoadZilla displays route geometry, checkpoints, risk markers, and weather overlays using data returned by the backend.

## Route Analysis

A route analysis request follows these steps:

1. Validate the trip details.
2. Geocode the origin and destination.
3. Request route alternatives.
4. Process route geometry.
5. Generate checkpoints at the selected interval.
6. Estimate arrival time at each checkpoint.
7. Fetch weather for the checkpoints.
8. Apply weather and load risk rules.
9. Calculate route risk summaries.
10. Rank the routes and return the results.

## Checkpoints and ETA

Checkpoints are placed along the route at the selected interval:

- 10 miles
- 25 miles
- 50 miles

Each checkpoint contains its location, distance from the route start, estimated arrival time, weather data, and risk category.

The initial ETA calculation will distribute the route's estimated duration proportionally by distance. This is an approximation and does not fully account for traffic changes, stops, or varying speeds.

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

The highest applicable risk at a checkpoint will be used as its final risk category.

The backend will calculate the distance affected by each risk category.

## Route Recommendation

Routes are ranked using the following priorities:

1. Fewest Severe-risk miles
2. Fewest High-risk miles
3. Lowest average risk
4. Shortest estimated travel time

This is a lexicographic ranking. A route with fewer Severe-risk miles ranks higher even if it takes longer.

The recommendation will include an explanation of why the selected route ranked first.

## API Endpoints

| Endpoint | Purpose |
|---|---|
| `GET /api/health/` | Health check |
| `GET /api/geocode/` | Location search |
| `POST /api/routes/analyze/` | Analyze route alternatives |
| `GET /api/weather/corridor/` | Weather along a route |
| `GET /api/config/` | Application configuration |

The route analysis response will include route geometry, distance, duration, checkpoints, ETAs, weather values, risk summaries, ranking, and recommendation explanation.

## Browser Trip History

Completed analyses will be saved in the browser using IndexedDB and Dexie.js.

Users will be able to reopen or delete recent trip analyses. Saved data is specific to the browser and device and does not automatically synchronize between devices.

## Deployment

The React frontend will be deployed to Vercel as a static application.

The Django backend will be deployed to Vercel using its supported Django/Python runtime. Django will remain a conventional application, with Vercel managing the execution environment.

The frontend and backend will be deployed as separate Vercel projects from the same GitHub repository.

## Free-Tier Services

The project will use free services suitable for a non-commercial student and portfolio application:

- Vercel for frontend and backend hosting
- openrouteservice for routing and geocoding
- Open-Meteo for weather forecasts
- OpenFreeMap for map tiles
- GitHub for source control

The application will use batching, caching, and efficient API requests to stay within provider quotas.

## Limitations

- Weather forecasts are estimates and do not represent live road conditions.
- The initial routing provider is not a dedicated truck-routing engine.
- Three route alternatives may not be available for every trip.
- ETA estimation is approximate.
- Browser trip history is not synchronized across devices.
- Free hosting may have execution limits or cold starts.

RoadZilla provides weather-aware route comparison and does not replace official road restrictions or driver judgment.
