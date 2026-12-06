# RoadZilla

RoadZilla helps truck drivers choose safer routes by considering weather conditions, load weight, and travel time.

## What the application does

Enter the trip details:

- Origin and destination
- Departure date and time
- Load weight

The frontend provides live place autocomplete and geocodes origin/destination with the Open-Meteo Geocoding API. Selecting a suggestion retains its coordinates and places the trip on the map; manually entered places are geocoded on submit. The three route options, route lines, distances, checkpoints, and weather values are still illustrative mock data. No road-routing or forecast API is called, so these results are not navigation or real forecasts.

The application classifies weather conditions into five risk levels: Low, Moderate, High, Severe, and No Travel. It considers wind speed, rainfall intensity, snowfall intensity, and the truck's load weight when determining checkpoint risk.

RoadZilla compares the available routes and recommends the safest option using these priorities, in order:

1. Fewest Severe-risk miles
2. Fewest High-risk miles
3. Lowest average risk
4. Shortest travel time

## What the driver can see

The prototype presents route options on a map, including:

- All available routes and the recommended route
- Weather checkpoints along each route
- Checkpoint risk levels and estimated arrival times
- Route summaries, including weather-risk exposure and travel time
- A weather heatmap along the trip corridor
- A forecast slider covering the next 0–48 hours

The planned goal is to help truck drivers compare routes and understand weather-related risks. The current prototype is for UI review only, not dispatch or safety decisions.

## Weather risk thresholds

| Condition |         Low |  Moderate |      High |    Severe | No Travel |
| --------- | ----------: | --------: | --------: | --------: | --------: |
| Wind      |     <25 mph | 25–34 mph | 35–44 mph | 45–54 mph |   ≥55 mph |
| Rain      | <0.10 in/hr | 0.10–0.25 | 0.25–0.50 | 0.50–1.00 |     >1.00 |
| Snow      |  <0.5 in/hr |   0.5–1.0 |   1.0–2.0 |   2.0–3.0 |      >3.0 |

## Load-based risk rules

- Wind speed of 55 mph or higher means No Travel for any load.
- Wind speed of 45–54 mph means No Travel when the load is greater than 30,000 lb.
- Wind speed of 35–44 mph means Severe risk when the load is greater than 40,000 lb.

## Technology

The frontend is React + TypeScript + Vite, with Ant Design and MapLibre GL JS. A Django REST API and external routing/geocoding/weather integrations are planned but not yet implemented.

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

## Technical Documentation

- [System Architecture](docs/architecture.md)
- [Execution Plan](docs/execution-plan.md)

## Current prototype status

- Implemented: trip form, selectable illustrative route cards, MapLibre basemap, route overlay, start/finish markers, direction arrows, risk-colored checkpoints, and checkpoint detail popup.
- Implemented: origin/destination geocoding with Open-Meteo, coordinate-based map placement, and location-search error/loading states.
- Not implemented yet: real road/truck routing, live forecast retrieval, backend API, weather heatmap, forecast timeline, and saved trip history.
- Next milestone: real road-route geometry and alternatives from a provider with appropriate truck-routing support, followed by checkpoint ETA/weather integration. See [the implementation checklist](docs/implementation-checklist.md) and [execution plan](docs/execution-plan.md).
