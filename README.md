# RoadZilla

RoadZilla helps truck drivers compare routes using travel time, weather conditions, and cargo weight. It presents route options with weather-related risk information so drivers can make a more informed choice before a trip.

## What the application does

Enter an origin, destination, departure date and time, and cargo weight. RoadZilla displays route options on an interactive map and compares them using:

- Estimated distance and driving time
- Weather conditions along each route
- Weather and cargo-adjusted risk at route checkpoints
- Distance covered under each risk category
- A route ranking and recommendation

You can explore the forecast for the next 48 hours. The map updates its checkpoint markers and route heatmap as you move through the forecast timeline. Areas without weather data are shown as unknown rather than being treated as safe.

## How routes are compared

RoadZilla ranks routes using the following priorities:

1. Fewest miles classified as Severe or No Travel
2. Fewest miles classified as High risk
3. Lowest average risk
4. Shortest estimated driving time

Weather risk is grouped into Low, Moderate, High, Severe, and No Travel. The assessment considers wind, rain, and snowfall. Wind gusts are used when available; otherwise, sustained wind is used.

### Cargo-weight adjustments

Cargo weight can increase the risk level in high-wind conditions:

- Wind at or above 55 mph: No Travel for any cargo weight.
- Wind from 45 to 54 mph: No Travel when cargo exceeds 30,000 lb.
- Wind from 35 to 44 mph: Severe when cargo exceeds 40,000 lb.

The stricter of the weather-based and cargo-adjusted risk levels is used.

### Weather risk thresholds

| Condition | Low | Moderate | High | Severe | No Travel |
| --- | ---: | ---: | ---: | ---: | ---: |
| Wind | <25 mph | 25–34 mph | 35–44 mph | 45–54 mph | ≥55 mph |
| Rain | <0.10 in/hr | 0.10–0.25 | 0.25–0.50 | 0.50–1.00 | >1.00 |
| Snow | <0.5 in/hr | 0.5–1.0 | 1.0–2.0 | 2.0–3.0 | >3.0 |

## Trip history

Completed route comparisons are saved automatically in the current browser. You can reopen or delete saved trips. Reopening a trip refreshes its weather and risk information while retaining the route originally saved. Trip history is local to the browser and is not synced between devices or accounts.

## Technology

- **Frontend:** React, TypeScript, Vite, Ant Design, and MapLibre GL JS
- **Backend:** Django and Django REST Framework
- **Storage:** Browser-based trip history

## Getting started

### Prerequisites

- Node.js and npm
- Python 3.12
- A routing service API key configured on the backend

### Backend

```bash
cd backend
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -r requirements.txt
cp .env.example .env
```

Add your routing service API key and a strong `DJANGO_SECRET_KEY` to `backend/.env`. Keep secret keys on the backend and never add them to frontend environment variables or browser code.

Start the backend:

```bash
.venv/bin/python manage.py runserver 127.0.0.1:8000
```

### Frontend

In a separate terminal:

```bash
cd frontend
npm install
npm run dev
```

To create a production build:

```bash
npm run build
```

When the backend is running at a different address, set `VITE_API_BASE_URL` in `frontend/.env.local` to that backend URL.

## Documentation

- [System Architecture](docs/architecture.md)
- [Execution Plan](docs/execution-plan.md)
- [Component Library Guide](docs/component-library.md)

## Project scope

RoadZilla is a student prototype for comparing routes. It is not dispatch software or certified truck navigation. Forecasts may differ from actual road conditions, checkpoint arrival times are estimates, and the risk categories are screening logic rather than official closure guidance. Always verify current road conditions, official advisories, and vehicle restrictions before travelling.
