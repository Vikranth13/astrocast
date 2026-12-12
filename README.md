# AstroCast

AstroCast is a full-stack astronomy and space-weather intelligence platform that helps users understand when and where sky-observing conditions are favorable.

It combines local weather forecasts, astronomy data, and NOAA space-weather measurements into clear scores, risk levels, freshness indicators, and plain-English explanations.

## Why AstroCast

People interested in astronomy often need to check several sources before deciding whether to observe the sky.

A general weather application may report clouds, rain, wind, or visibility, but it usually does not explain how those conditions affect stargazing. Scientific space-weather sources provide useful information about geomagnetic activity, but the raw measurements can be difficult for beginners to interpret.

AstroCast brings these signals together in one application.

## Current Capabilities

### Local Stargazing Forecasts

Users can search for a city and receive:

- Location name, region, country, latitude, and longitude
- Forecast time
- Cloud-cover percentage
- Precipitation probability
- Temperature
- Wind speed
- Visibility
- Stargazing score from 0 to 100
- Rating such as Excellent, Good, Okay, Poor, or Bad
- Plain-English explanation of the score
- Score breakdown showing what each condition cost, and the limiting factor
- Hourly conditions for tonight, twelve readings from 18:00 local time
- The best observing window: the longest run of hours rated Good or better

### NOAA Space-Weather Ingestion

AstroCast ingests three NOAA Space Weather Prediction Center products: the Planetary K-index, alerts, watches, and warnings, and real-time solar wind.

The ingestion pipeline:

- Calls the NOAA SWPC API
- Applies HTTP timeouts and error handling
- Validates source records with Pydantic
- Normalizes NOAA data into AstroCast’s internal format
- Converts timestamps to UTC
- Preserves the raw NOAA payload
- Generates deterministic SHA-256 deduplication keys
- Stores measurements in PostgreSQL
- Skips records that already exist
- Records successful and failed fetch attempts

NOAA ingestion is currently triggered manually through an administration endpoint.

### Current Space Weather

AstroCast reads the newest stored Planetary K-index measurement and returns:

- Current Kp value
- NOAA G1 through G5 geomagnetic-storm classification
- Below-storm classification when Kp is below G1
- Observation timestamp
- Ingestion timestamp
- Current, delayed, or stale freshness status
- Running a-index value
- Contributing station count
- Plain-English explanation

The Dashboard, the Space Weather page, and Observe Tonight show this with its observation time and age. Old data is labelled stale and its explanation says so, rather than being presented as current.

### Search History

Every forecast is saved as a snapshot, at most one per place, forecast hour, and hour of checking. Observe Tonight lists recent searches and earlier checks of the same night, and has a Clear history option that asks for confirmation first. There are no user accounts, so the history is shared by everyone using the backend. A failed save never blocks the forecast.

### Observation Journal

The Journal page records how the sky actually looked, so AstroCast can measure its own accuracy. An entry gives the city, the local time of the observation (up to 30 days back), and either a score from 0 to 100 or one of AstroCast's five ratings. It can also say what limited the view: clouds, the Moon, haze, light pollution, wind, or dew or fog.

Each entry is compared with two AstroCast numbers for the nearest hour:

- **The forecast made before you observed.** The newest saved search of that place, made before the observation, that covers the hour. This measures AstroCast as people use it.
- **Rescored afterwards.** Open-Meteo's latest data for that hour, scored when the entry is saved. This measures the scoring rules on their own, without forecast error.

Both are frozen on the entry, together with the scoring rules' version, so later searches or Clear history never change them. The page summarises how often AstroCast matched observers' ratings, how far off its scores were and in which direction, and what observers blamed when it was too optimistic. There are no notes and no editing: a mistake is fixed by deleting the entry and adding it again.

### Astronomy Content

The backend also includes an endpoint for NASA Astronomy Picture of the Day data.

### Multi-Page Frontend

The React frontend has a Dashboard, Observe Tonight, the observation Journal, Space Weather, Alerts with an alert detail view, Trends, Learn, and About, sharing one design system and a responsive layout with desktop and mobile navigation.

Every page reads the live backend through typed API clients in `frontend/src/api/`; no page uses sample data. Each data source loads, fails, and retries on its own, so one failed source never blanks a page. A newer search cancels an older one still running, and failures that might succeed on a second attempt offer a Try again button. Routes and structure are in [docs/week-4-ui-structure.md](docs/week-4-ui-structure.md); the Week 5 state is in [docs/week-5-report.md](docs/week-5-report.md).

NASA APOD may return an upstream error when using NASA's shared `DEMO_KEY`. This does not block the local forecast or NOAA space-weather features.

### Database Persistence

AstroCast uses PostgreSQL, SQLAlchemy, and Alembic.

The current database schema contains:

- `locations`
- `forecast_snapshots`
- `journal_entries`
- `space_weather_alerts`
- `space_weather_measurements`
- `api_fetch_logs`

The schema includes:

- Primary keys
- Unique constraints
- Check constraints
- Database indexes
- UTC-aware timestamps
- PostgreSQL JSONB payload storage
- Duplicate protection for NOAA measurements

### Automated Testing

The backend test suite covers:

- NOAA client success and failure behavior
- Invalid HTTP and JSON responses
- NOAA source validation
- UTC timestamp normalization
- Deterministic deduplication
- Kp classification boundaries
- Freshness calculations
- Current-space-weather response construction
- FastAPI route behavior
- Upstream error mapping, and an unreachable database reported as 503 without internal detail
- The forecast response: score factors, hourly readings, and the best window
- Forecast snapshots and search history
- The observation journal: local times across daylight-saving changes, the 30-day and future limits, matching the forecast made before an observation, rescoring past hours, and the accuracy figures
- Alert paging and hourly solar-wind averages

The frontend test suite covers:

- Routing, navigation, and the small-screen menu, including Escape and focus handling after navigation
- The typed API clients: error parsing, request cancellation, and which errors can be retried
- Per-source loading, error, and Try again states on every page
- Superseded searches and repeated submissions on Observe Tonight
- Recent searches, earlier checks, and clearing the history
- The observation journal: the entry form's two ways to rate the sky, the accuracy table, comparison wording, and deleting an entry after confirmation
- City forecast interaction, and preservation of space-weather data after a failed city search
- Space-weather loading, error, and success states
- Shared components, severity tone mapping, and UTC timestamp formatting
- Alert filters and pages sent to the backend as query parameters, including values the backend would reject
- Chart summaries, missing readings, and chart data tables
- The sections and key content of every page

## System Architecture

```text
                           +----------------------+
                           |    React Frontend    |
                           | TypeScript and Vite  |
                           +----------+-----------+
                                      |
                                      | HTTP
                                      v
                           +----------------------+
                           |   FastAPI Backend    |
                           |  Python and Pydantic |
                           +----+------------+----+
                                |            |
                    Forecast    |            | Stored space weather
                                |            |
                                v            v
                    +----------------+   +----------------+
                    |   Open-Meteo   |   |   PostgreSQL   |
                    | Geocoding and  |   | Measurements,  |
                    | Forecast APIs  |   | history, logs  |
                    +----------------+   +--------+-------+
                                                 ^
                                                 |
                                    Normalized NOAA records
                                                 |
                                      +----------+----------+
                                      | NOAA ingestion flow |
                                      +----------+----------+
                                                 |
                                                 v
                                      +---------------------+
                                      |     NOAA SWPC       |
                                      | Kp, alerts, wind    |
                                      +---------------------+
```

## Data Flows

### Local Forecast Flow

```text
City search
    |
    v
Open-Meteo geocoding
    |
    v
Open-Meteo weather forecast
    |
    v
Weather normalization
    |
    v
Stargazing score
    |
    v
Plain-English explanation
    |
    v
Forecast snapshot saved to PostgreSQL (a failed save never blocks the forecast)
    |
    v
React forecast cards
```

### NOAA Ingestion Flow

```text
POST /api/admin/ingestion/noaa
    |
    v
Create fetch log with status "started"
    |
    v
Call NOAA SWPC
    |
    v
Validate source records
    |
    v
Normalize measurements
    |
    v
Generate deduplication keys
    |
    v
Batch insert into PostgreSQL
    |
    +----> New record: insert
    |
    `----> Existing record: skip
    |
    v
Update fetch log with final result
```

### Current Space-Weather Flow

```text
Dashboard, Space Weather, or Observe Tonight loads
    |
    v
GET /api/space-weather/current
    |
    v
Query newest stored Kp measurement
    |
    v
Calculate freshness
    |
    v
Classify geomagnetic activity
    |
    v
Return normalized response
    |
    v
Display the reading with its age and freshness
```

## Technology Stack

### Frontend

- React
- React Router
- TypeScript
- Vite
- Recharts
- Vitest
- React Testing Library
- jsdom

### Backend

- Python
- FastAPI
- Pydantic
- Pydantic Settings
- Requests
- Pytest
- HTTPX

### Data Layer

- PostgreSQL
- SQLAlchemy
- Alembic
- Psycopg
- PostgreSQL JSONB

### External Data Sources

- Open-Meteo Geocoding API
- Open-Meteo Forecast API
- NASA Astronomy Picture of the Day API
- NOAA Space Weather Prediction Center

### Development and Tooling

- Docker Desktop
- Docker Compose
- Git
- GitHub
- VS Code

## Project Structure

```text
astrocast/
|-- backend/
|   |-- alembic/
|   |   |-- versions/
|   |   `-- env.py
|   |-- api/
|   |   |-- errors.py
|   |   `-- routes/
|   |       |-- admin_ingestion.py
|   |       |-- astronomy.py
|   |       |-- journal.py
|   |       |-- locations.py
|   |       |-- observe.py
|   |       |-- space_weather.py
|   |       `-- system.py
|   |-- clients/
|   |   `-- noaa_swpc_client.py
|   |-- models/
|   |   |-- api_fetch_log.py
|   |   |-- base.py
|   |   |-- forecast_snapshot.py
|   |   |-- journal_entry.py
|   |   |-- location.py
|   |   |-- space_weather_alert.py
|   |   `-- space_weather_measurement.py
|   |-- parsers/
|   |   |-- noaa_alert_parser.py
|   |   |-- noaa_kp_parser.py
|   |   `-- noaa_solar_wind_parser.py
|   |-- schemas/
|   |   |-- errors.py
|   |   |-- ingestion.py
|   |   |-- journal.py
|   |   |-- noaa_alert.py
|   |   |-- noaa_kp.py
|   |   |-- noaa_solar_wind.py
|   |   |-- normalized_alert.py
|   |   |-- normalized_measurement.py
|   |   |-- observe.py
|   |   `-- space_weather.py
|   |-- repositories/
|   |   |-- fetch_log_repository.py
|   |   |-- forecast_snapshot_repository.py
|   |   |-- journal_repository.py
|   |   |-- location_repository.py
|   |   |-- space_weather_alert_repository.py
|   |   `-- space_weather_repository.py
|   |-- services/
|   |   |-- astronomy_service.py
|   |   |-- explanation_service.py
|   |   |-- forecast_history_service.py
|   |   |-- journal_service.py
|   |   |-- noaa_ingestion_service.py
|   |   |-- scoring_service.py
|   |   |-- space_weather_risk_service.py
|   |   |-- space_weather_service.py
|   |   `-- weather_service.py
|   |-- tests/
|   |   |-- conftest.py
|   |   |-- test_alert_paging.py
|   |   |-- test_api_routes.py
|   |   |-- test_error_handling.py
|   |   |-- test_explanation_service.py
|   |   |-- test_forecast.py
|   |   |-- test_forecast_history.py
|   |   |-- test_journal.py
|   |   |-- test_noaa_alert_parser.py
|   |   |-- test_noaa_client.py
|   |   |-- test_noaa_ingestion_counters.py
|   |   |-- test_noaa_kp_parser.py
|   |   |-- test_noaa_solar_wind_parser.py
|   |   |-- test_scoring_service.py
|   |   |-- test_space_weather_risk_service.py
|   |   |-- test_space_weather_service.py
|   |   `-- test_trend_averages.py
|   |-- alembic.ini
|   |-- config.py
|   |-- database.py
|   |-- main.py
|   |-- pytest.ini
|   |-- requirements.txt
|   `-- requirements-dev.txt
|-- docs/
|   |-- api-collection/
|   |-- API_PLAN.md
|   |-- ARCHITECTURE.md
|   |-- api.md
|   |-- backlog.md
|   |-- current-space-weather.md
|   |-- database.md
|   |-- mvp.md
|   |-- noaa-ingestion.md
|   |-- noaa-kp-source.md
|   |-- project-brief.md
|   |-- screenshots/
|   |   |-- week-4/
|   |   `-- week-5/
|   |-- testing.md
|   |-- ui-components.md
|   |-- week-1-baseline.md
|   |-- week-2-report.md
|   |-- week-3-api-architecture.md
|   |-- week-3-handoff.md
|   |-- week-3-report.md
|   |-- week-4-ui-structure.md
|   `-- week-5-report.md
|-- frontend/
|   |-- src/
|   |   |-- api/
|   |   |   |-- types/
|   |   |   |-- client.ts
|   |   |   |-- historyApi.ts
|   |   |   |-- journalApi.ts
|   |   |   |-- observeApi.ts
|   |   |   `-- spaceWeatherApi.ts
|   |   |-- components/
|   |   |   |-- ui/
|   |   |   |-- alerts/
|   |   |   |-- dashboard/
|   |   |   |-- journal/
|   |   |   |-- learn/
|   |   |   |-- observe/
|   |   |   |-- spaceWeather/
|   |   |   |-- trends/
|   |   |   |-- PageState.tsx
|   |   |   |-- SourceState.tsx
|   |   |   `-- SpaceWeatherCard.tsx
|   |   |-- data/
|   |   |   `-- concepts.ts
|   |   |-- hooks/
|   |   |   `-- useApiResource.ts
|   |   |-- layout/
|   |   |-- pages/
|   |   |-- test/
|   |   |   |-- setup.ts
|   |   |   `-- fixtures and matchers
|   |   |-- utils/
|   |   |-- App.css
|   |   |-- App.test.tsx
|   |   |-- App.tsx
|   |   |-- index.css
|   |   |-- main.tsx
|   |   `-- vite-env.d.ts
|   |-- .env.example
|   |-- package.json
|   |-- package-lock.json
|   |-- vite.config.ts
|   `-- vitest.config.ts
|-- .env.example
|-- .gitignore
|-- compose.yaml
`-- README.md
```

## Local Development Setup

### Prerequisites

Install:

- Python
- Node.js and npm
- Docker Desktop
- Git

### 1. Clone the Repository

```cmd
git clone <repository-url>
cd astrocast
```

### 2. Create the Environment File

Copy the example environment file:

```cmd
copy .env.example .env
```

Update `.env` with local values.

Example:

```env
POSTGRES_USER=astrocast
POSTGRES_PASSWORD=astrocast_dev_password
POSTGRES_DB=astrocast
POSTGRES_PORT=5432

DATABASE_URL=postgresql+psycopg://astrocast:astrocast_dev_password@localhost:5432/astrocast

NASA_API_KEY=DEMO_KEY

OPEN_METEO_GEOCODING_URL=https://geocoding-api.open-meteo.com/v1/search
OPEN_METEO_FORECAST_URL=https://api.open-meteo.com/v1/forecast

NOAA_PLANETARY_K_INDEX_URL=https://services.swpc.noaa.gov/products/noaa-planetary-k-index.json
NOAA_REQUEST_TIMEOUT_SECONDS=15
```

Do not commit `.env`.

If another PostgreSQL already uses port 5432, set `POSTGRES_PORT` to a free port and use the same port in `DATABASE_URL`.

### 3. Start PostgreSQL

Open Docker Desktop and wait for the Docker engine to start.

For the first startup:

```cmd
docker compose up -d postgres
```

For later startups:

```cmd
docker compose start postgres
```

Check the container:

```cmd
docker compose ps
```

PostgreSQL should report a healthy status.

### 4. Install Backend Dependencies

```cmd
cd backend
python -m venv venv
venv\Scripts\activate
python -m pip install -r requirements.txt
```

`requirements.txt` is currently a full environment freeze, so this step installs about 1 GB and took about five minutes on a fresh clone. On Windows, keep the clone's folder path under about 110 characters, such as `C:\Users\you\astrocast`, or enable long-path support: one pinned package unpacks folders deep enough to pass the 260-character path limit, and the install stops with `No such file or directory`.

For testing dependencies:

```cmd
python -m pip install -r requirements-dev.txt
```

### 5. Apply Database Migrations

From the `backend` directory:

```cmd
python -m alembic upgrade head
```

Check the active revision:

```cmd
python -m alembic current
```

Check for schema drift:

```cmd
python -m alembic check
```

After the upgrade, `alembic current` reports the latest revision:

```text
3b8555bec648 (head)
```

This is an Alembic migration identifier, not a Git commit ID. Run `python -m alembic upgrade head` again after pulling changes that add a migration. The full list is in `docs/database.md`.

### 6. Start the Backend

From the `backend` directory:

```cmd
venv\Scripts\activate
python -m uvicorn main:app --reload
```

Backend:

```text
http://127.0.0.1:8000
```

Swagger UI:

```text
http://127.0.0.1:8000/docs
```

### 7. Start the Frontend

Open another terminal:

```cmd
cd frontend
npm install
npm run dev
```

The frontend will normally run at:

```text
http://localhost:5173
```

If port `5173` is already in use, Vite may use another port such as:

```text
http://localhost:5174
```

Pages that show NOAA data say that nothing is stored yet until ingestion has run once. See [NOAA Ingestion](#noaa-ingestion) below.

The frontend sends API requests to `http://localhost:8000` by default. To use a different backend, copy `frontend/.env.example` to `frontend/.env` and set `VITE_API_BASE_URL`. Vite reads it at startup, so restart `npm run dev` after changing it.

## NOAA Ingestion

The frontend reads NOAA data from PostgreSQL. It does not call NOAA directly.

Run all three products manually after starting the backend:

```cmd
curl -X POST http://127.0.0.1:8000/api/admin/ingestion/noaa
curl -X POST http://127.0.0.1:8000/api/admin/ingestion/noaa/alerts
curl -X POST http://127.0.0.1:8000/api/admin/ingestion/noaa/solar-wind
```

Each feeds different pages. The Planetary K-index feeds current conditions, the risk assessment, and the Kp trend; alerts feed the Alerts pages and the Dashboard's latest alert; solar wind feeds the risk assessment and the solar-wind trends. NOAA's per-minute solar-wind product covers about the last day, so a new installation shows one day of solar wind, and the week fills in as ingestion is repeated.

Example successful response:

```json
{
  "source": "NOAA_SWPC",
  "status": "success",
  "fetch_log_id": 34,
  "fetched": 75,
  "normalized": 73,
  "inserted": 0,
  "skipped": 73,
  "failed": 0
}
```

### Reading the counters

`fetched` counts raw records NOAA returned. `normalized` counts the logical records produced after validation, filtering, and supersede resolution. Insert and skip counts apply to normalized records, so the invariant is:

```text
normalized = inserted + skipped
```

`fetched` is deliberately outside that equation, because normalization is not one to one. The difference between the two is signed and describes what normalization did:

- **Alerts collapse.** NOAA reissues a corrected notification under the same serial number, and only the newest version survives parsing. A run fetching 75 rows may normalize to 73. Those two were superseded, not rejected as duplicates.
- **Solar wind expands.** One reading yields separate speed, density, and temperature measurements, so a first run legitimately stores more rows than it fetched.
- **Kp is one to one.**

A repeated ingestion inserts 0 and skips everything, with `normalized` unchanged.

The administration endpoint is intended for local development and is not currently authenticated. Do not expose it publicly in its present form.

## Current API Routes

| Method | Route | Purpose |
|---|---|---|
| GET | `/` | Confirms that the backend is running |
| GET | `/health` | Returns backend and database health |
| GET | `/geocode?city=...` | Converts a city name into location data |
| GET | `/forecast?city=...` | Returns a local stargazing forecast |
| GET | `/apod` | Returns NASA Astronomy Picture of the Day data |
| GET | `/api/space-weather/current` | Returns the newest stored space-weather measurement |
| GET | `/api/space-weather/risk` | Returns the deterministic risk assessment |
| GET | `/api/space-weather/alerts` | Returns a filterable alert list |
| GET | `/api/space-weather/alerts/{id}` | Returns one alert with an explanation |
| GET | `/api/space-weather/trends/kp` | Returns the Kp time series |
| GET | `/api/space-weather/trends/solar-wind` | Returns the solar-wind time series, raw or as hourly averages |
| GET | `/api/locations/recent` | Lists recently searched places |
| GET | `/api/locations/{id}/forecasts` | Lists saved forecasts for one place |
| DELETE | `/api/locations` | Clears the search history |
| POST | `/api/journal/entries` | Saves an observation and compares it with AstroCast |
| GET | `/api/journal/entries` | Lists journal entries, latest observation first |
| GET | `/api/journal/accuracy` | Summarises AstroCast's accuracy against observers |
| DELETE | `/api/journal/entries/{id}` | Deletes one journal entry |
| POST | `/api/admin/ingestion/noaa` | Runs NOAA Planetary K-index ingestion |
| POST | `/api/admin/ingestion/noaa/alerts` | Runs NOAA alert ingestion |
| POST | `/api/admin/ingestion/noaa/solar-wind` | Runs NOAA solar-wind ingestion |

Space-weather reads are served from PostgreSQL and never call NOAA, so they remain available during an upstream outage. Full reference in `docs/api.md`, with a Bruno request collection in `docs/api-collection/`.

### Error Format

Every non-success response uses one envelope:

```json
{
  "error": {
    "code": "not_found",
    "message": "Space-weather alert was not found.",
    "details": null
  }
}
```

Clients should branch on `code`, not on the message. Validation errors put per-field information in `details`. Internal failures are logged server-side with their traceback and reported generically, so exception text, SQL, and connection details never reach a response. An unreachable database returns 503 `service_unavailable`, which the frontend shows with a Try again button.

## Example Current Space-Weather Response

Abridged; the full response also carries `explanation_detail` with structured caveats. See `docs/api.md`.

```json
{
  "source": "NOAA_SWPC",
  "metric_name": "planetary_k_index",
  "observed_at": "2026-08-03T15:00:00Z",
  "ingested_at": "2026-08-03T18:30:16Z",
  "freshness": {
    "status": "current",
    "age_minutes": 180
  },
  "geomagnetic_activity": {
    "level": "below_storm",
    "label": "Below geomagnetic storm level",
    "noaa_scale": null,
    "is_storm": false
  },
  "facts": {
    "kp": 1.67,
    "a_running": 6,
    "station_count": 8
  },
  "explanation": "The latest observed planetary K-index is 1.67. This is below NOAA geomagnetic storm level."
}
```

Values depend on the latest stored NOAA observation.

## Database Migrations

Alembic manages database-schema changes.

### Apply All Migrations

```cmd
cd backend
python -m alembic upgrade head
```

### Show Current Migration

```cmd
python -m alembic current
```

### Check for Model and Schema Drift

```cmd
python -m alembic check
```

### Downgrade the Latest Migration

```cmd
python -m alembic downgrade -1
```

Do not downgrade a database containing important data without understanding the migration’s `downgrade()` behavior.

## Testing

### Backend Tests

From the backend directory:

```cmd
cd backend
venv\Scripts\activate
python -m pytest
```

Verbose output:

```cmd
python -m pytest -v
```

Coverage:

```cmd
python -m pytest --cov=clients --cov=parsers --cov=services --cov-report=term-missing
```

The backend unit tests use fake external responses and FastAPI dependency overrides. They should not call the real NOAA endpoint or modify PostgreSQL.

### Frontend Tests

From the frontend directory:

```cmd
cd frontend
npm test
```

Watch mode:

```cmd
npm run test:watch
```

### Frontend Lint and Production Build

```cmd
npm run lint
npm run build
```

## Useful Database Commands

### Show Tables

```cmd
docker compose exec postgres psql -U astrocast -d astrocast -c "\dt"
```

### Count NOAA Measurements

```cmd
docker compose exec postgres psql -U astrocast -d astrocast -c "SELECT COUNT(*) FROM space_weather_measurements;"
```

### Show the Latest Measurement

```cmd
docker compose exec postgres psql -U astrocast -d astrocast -c "SELECT id, observed_at, numeric_value, created_at, raw_payload FROM space_weather_measurements ORDER BY observed_at DESC LIMIT 1;"
```

### Show Recent Fetch Logs

```cmd
docker compose exec postgres psql -U astrocast -d astrocast -c "SELECT id, status, fetched_count, inserted_count, skipped_count, failed_count, http_status_code FROM api_fetch_logs ORDER BY id DESC LIMIT 10;"
```

### Check for Duplicate Measurements

```cmd
docker compose exec postgres psql -U astrocast -d astrocast -c "SELECT source, deduplication_key, COUNT(*) FROM space_weather_measurements GROUP BY source, deduplication_key HAVING COUNT(*) > 1;"
```

The duplicate query should return zero rows.

## Stopping the Application

Stop the backend or frontend terminal with:

```text
Ctrl + C
```

Stop PostgreSQL while preserving its data:

```cmd
docker compose stop postgres
```

To stop all Compose services:

```cmd
docker compose down
```

Do not use the following command unless you intentionally want to delete PostgreSQL’s stored volume:

```cmd
docker compose down -v
```

## Current Status

AstroCast is a working end-to-end application: every page reads live data from the backend, which combines Open-Meteo forecasts with stored NOAA space-weather data and keeps a search history.

Completed functionality includes:

- Open-Meteo city geocoding
- Local weather retrieval
- Stargazing score calculation
- Plain-English forecast explanation
- PostgreSQL database integration
- SQLAlchemy models
- Alembic migrations
- NOAA Planetary K-index client
- Pydantic source validation
- NOAA data normalization
- Duplicate-safe PostgreSQL ingestion
- API fetch logging
- Current-space-weather API
- Geomagnetic risk classification
- Freshness calculation
- React Space Weather card
- NOAA alert ingestion with supersede resolution
- Solar-wind ingestion
- Historical Kp and solar-wind trend endpoints
- Filterable alert list and detail endpoints
- Deterministic explanation engine with mandatory caveats
- Standardized API error envelope with global exception handlers
- Bounded retries with exponential backoff for transient NOAA failures
- Backend automated tests
- Frontend component and workflow tests
- Multi-page React frontend with client-side routing
- Shared design system: tokens, reusable components, and layout classes
- Dashboard, Observe Tonight, Space Weather, Alerts, and Trends connected to the live backend through typed API clients
- Alert filters and paging handled by backend queries
- Trend charts of stored NOAA data on a real time axis, with gaps shown as gaps, text summaries, and data tables
- Hourly conditions, score breakdown, and best observing window from the backend
- Forecast snapshots, recent searches, earlier checks, and clearing the history
- Observation journal comparing what observers saw with AstroCast's forecast and with a rescore of the same hour, plus an accuracy summary
- Independent loading, error, and Try again states per data source
- Request cancellation for superseded searches and protection against repeated submissions
- Learn page with concept cards and data-source limitations
- Responsive layout and keyboard-accessible navigation

## Known Limitations

- City searches currently select the first matching geocoding result.
- Cities with the same name are not yet disambiguated.
- The local forecast evaluates a fixed evening observation time.
- NOAA ingestion is triggered manually rather than on a schedule.
- The ingestion administration endpoints are unauthenticated and must not be exposed publicly.
- Corrected NOAA measurements are skipped rather than updated. Corrected *alerts* are handled: a reissued notification supersedes the earlier version during parsing.
- Space-weather output describes global geomagnetic activity, not a location-specific aurora forecast. Every explanation states this rather than implying otherwise.
- Search history has no user accounts: it is shared by everyone using the backend, and the Clear history route is unauthenticated.
- The observation journal is shared the same way, and deleting an entry is unauthenticated. Its accuracy figures are only as good as the entries people add.
- The journal's "rescored afterwards" comparison uses Open-Meteo's model data for past hours, not weather-station measurements.
- NASA APOD may fail when using the shared `DEMO_KEY`.
- The frontend API base URL is currently configured for local development.
- Tonight's hours and the best window are anchored to the first forecast day, so a search made late in the evening can include hours that have already passed.
- Moon phase, illumination, and object recommendations are not built yet and are labelled as Week 6 features rather than shown with invented values.
- The production JavaScript bundle is over 500 kB, mostly the charting library. Scheduled for the Week 7 performance work.
- The About page is a placeholder.
- `backend/requirements.txt` is a full environment freeze rather than a runtime dependency list. It installs about 1 GB, including Jupyter, Streamlit, and scikit-learn, which AstroCast does not use. Scheduled for Week 8.
- Historical alert rows backfilled by migration `0dc8d08221c3` inherit the earlier counter overstatement and can read slightly high.
- Deployment and continuous integration are not yet configured.

## Roadmap

Major project milestones include:

1. Local stargazing forecast
2. PostgreSQL persistence
3. NOAA ingestion and deduplication
4. Current space-weather risk output
5. Historical space-weather trends and charts
6. Scheduled data ingestion
7. Location persistence and disambiguation
8. Local aurora-potential scoring
9. Improved astronomy intelligence
10. Authentication and administration security
11. Continuous integration
12. Cloud deployment and monitoring

Detailed planning, architecture notes, source documentation, and progress reports are maintained in the `docs` directory.

## Project Goal

AstroCast is designed as both a useful astronomy application and a full-stack software engineering project demonstrating:

- External API integration
- Backend service architecture
- Scientific-data normalization
- Relational database design
- PostgreSQL persistence
- Database migrations
- Transactions
- Deduplication
- Fetch logging
- Error handling
- REST API design
- Automated testing
- React frontend integration
- Scientific-data interpretation
- Documentation
- Deployment preparation