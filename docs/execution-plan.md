# RoadZilla Execution Plan

## Development Approach

RoadZilla will be developed in stages. The frontend will be completed first using mock data, followed by the backend and core algorithms. External APIs will then be integrated, followed by testing and deployment.

Each stage will be verified before moving to the next.

## Phase 1: Frontend

Build the complete user interface using mock route and weather data.

Tasks:
- Trip input form
- Origin and destination search UI
- Departure date and time
- Load weight input
- Checkpoint interval selector
- Route result cards
- Interactive map
- Route selection
- Checkpoint markers and popups
- Risk summaries
- Continuous checkpoint-derived corridor risk heatmap (implemented)
- 0–48-hour forecast slider
- Recent Trips section
- Automatic browser persistence using IndexedDB

**Completion criteria:** The frontend works end-to-end with mock data, including map interactions and automatic saved trip history.

## Phase 2: Backend Foundation

Create the Django project and REST API.

Tasks:
- Django configuration
- Django REST Framework setup
- Request validation
- Health endpoint
- API response structure
- Routing service interface
- Weather service interface

**Current status:** Django backend, Geoapify heavy-truck route endpoint, and forecast-backed checkpoint analysis are implemented.

**Completion criteria:** The backend returns exactly three materially distinct normalized route corridors when available (otherwise a clear error) and structured forecast-backed route analysis.

## Phase 3: Core Algorithms

Implement:
- Route geometry processing
- Checkpoint generation
- ETA estimation
- Weather risk classification
- Load-specific risk rules
- Risk-mile aggregation
- Route recommendation

**Completion criteria:** Unit tests cover risk thresholds, checkpoint intervals, load rules, and route ranking.

## Phase 4: External API Integration

Connect:
- Open-Meteo geocoding (implemented in the frontend)
- Geoapify Routing API heavy-truck route generation through Django (implemented)
- Open-Meteo hourly forecasts at route checkpoints (implemented)

Add:
- Request batching (implemented, up to 25 locations/request)
- Weather caching (implemented)
- API timeouts (implemented)
- Error handling (implemented)
- Weather unit normalization (implemented)

**Current status:** Geoapify heavy-truck routes, geometry, distance, drive time, checkpoint generation, proportional ETAs, batched Open-Meteo hourly weather, and weather and cargo-adjusted risk thresholds are integrated. The backend requires three corridors whose every pair has at least 50% distinct mileage-spaced checkpoints in both directions (checkpoint farther than 3 miles from the other route geometry), plus full-path geometry deduplication. It uses standard route preferences and up to 60 bounded multi-location avoidance requests in batches of six, then errors rather than returning near-duplicates. Cargo-adjusted checkpoint risk, risk-mile summaries, route ranking, and frontend risk summaries/recommendation are implemented and unit-tested. The 0–48-hour forecast slider and continuous checkpoint-derived corridor risk heatmap are implemented. The SVG heat layer follows road geometry, interpolates risk between hourly checkpoints, sits below route lines/markers, and shows unknown intervals in gray. Weather caching is implemented with a 30-minute per-coordinate local-memory cache and tests for cache hits, expiry, and missing-weather handling. Saved trip history is implemented with Dexie/IndexedDB: completed analyses are saved automatically, listed, and deleted. Opening a saved trip preserves the stored road geometry/distance/duration and refreshes checkpoint weather, cargo-adjusted risk, and ranking only. The weather refresh endpoint does not call Geoapify or regenerate route paths. Empty-history and storage-error states are handled. Browser QA has been completed by the user. Earlier live provider-backed route-diversity checks passed for four representative city pairs under the previous geometry-only rule. The stricter 50% checkpoint-diversity rule is covered by synthetic automated tests; a new live-provider run remains to be performed with a configured Geoapify key. The user confirms all project testing is complete. Remaining submission work is deployment and recording the 5–10 minute walkthrough. No on-road or production validation is planned for this prototype.

**Completion criteria:** The local prototype returns route alternatives with forecast-backed checkpoints, cargo-adjusted risk summaries, and a recommendation based on available weather and route data, even when some checkpoint forecasts are missing.

## Phase 5: Frontend and Backend Integration

Replace frontend mock services with Django API calls.

Verify:
- Loading states
- API errors
- Route selection
- Checkpoint popups
- Heatmap slider and checkpoint popups (browser QA completed by user)
- Recent analyses auto-save and reopen with weather-only refresh of saved route geometry (implemented and tested)

**Completion criteria:** The full application works locally using real external APIs.

## Phase 6: Testing and Performance

Test:
- Risk threshold boundaries
- API request and response validation
- External API failures
- Large checkpoint sets
- Route recommendation correctness
- Map rendering performance
- Browser persistence

**Completion criteria:** Automated tests pass and realistic trips remain responsive.

## Phase 7: Deployment

A hosted application is a required deliverable. Deploy the frontend and Django backend to the chosen hosting providers, then configure the production API URL, CORS, secrets, and health checks.

Tasks:
- Configure frontend and backend projects
- Set API connection
- Configure CORS
- Configure production settings
- Verify HTTPS
- Verify health checks
- Test external API access

**Completion criteria:** The deployed application successfully analyzes a trip using real APIs.

## Phase 8: Final Delivery

Tasks:
- Update README
- Complete technical documentation
- Verify the hosted application
- Prepare a 5–10 minute walkthrough
- Record the final demo

**Completion criteria:** The GitHub repository, hosted application, and walkthrough are ready for submission.
