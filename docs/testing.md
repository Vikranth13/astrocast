# AstroCast Testing

## Overview

AstroCast has separate backend and frontend suites. The backend uses pytest; the frontend uses Vitest with jsdom and React Testing Library.

Current state:

| Suite | Tests |
| --- | --- |
| Backend | 323 passing |
| Frontend | 239 passing |

## Backend Tests

Located under `backend/tests/`.

| File | Covers |
| --- | --- |
| `test_noaa_client.py` | HTTP client behaviour, invalid HTTP and JSON responses, retry and backoff policy |
| `test_noaa_kp_parser.py` | Kp source validation, UTC normalization, deterministic deduplication keys |
| `test_noaa_alert_parser.py` | Alert parsing, severity and type extraction, supersede resolution |
| `test_noaa_solar_wind_parser.py` | Solar-wind parsing and per-metric expansion |
| `test_noaa_ingestion_counters.py` | Counter reconciliation across all three sources, first and repeat runs, superseded alerts, failure paths |
| `test_space_weather_risk_service.py` | Kp classification and risk threshold boundaries |
| `test_space_weather_service.py` | Freshness thresholds, response construction, alert status, trends |
| `test_explanation_service.py` | Explanation templates, determinism, mandatory caveats |
| `test_error_handling.py` | Error envelope shape, internal-detail suppression (SQL, hosts, exception text), 503 for an unreachable database, outage resilience |
| `test_api_routes.py` | FastAPI route behaviour and error mapping |
| `test_forecast.py` | Tonight's hours across midnight, scoring every hour, the best window, the `/forecast` response schema, and forecasting while the database is down |
| `test_forecast_history.py` | Snapshot saving and its one-hour refresh, recent searches, earlier checks, clearing the history, 503 without a database, and a failed save costing nothing but the history |
| `test_journal.py` | Local observing times to UTC across daylight-saving changes, the nearest hour, the 30-day and 15-minute limits, exactly one of a score or a rating, matching the newest forecast saved before the observation, rescoring past hours with `past_days`, the signs of each difference, the accuracy figures, nothing saved when Open-Meteo fails, and every route's status codes |
| `test_alert_paging.py` | Newest-first alert pages with an ID tie-break, and a `total` that applies the same filters as the page |
| `test_trend_averages.py` | Hourly solar-wind averages cut in UTC with every hour present, the required start and window limit, and trend thresholds taken from the risk rules |

`conftest.py` gives every route a database session that fails like a lost connection unless a test installs its own, so no test can reach the real database by accident.

### Running

From `backend/`:

```cmd
venv\Scripts\activate
python -m pytest
```

Verbose, and with coverage:

```cmd
python -m pytest -v
python -m pytest --cov=clients --cov=parsers --cov=services --cov-report=term-missing
```

Unused-import and undefined-name checks:

```cmd
python -m flake8 --select=F --exclude=venv,alembic .
```

Backend tests use fake HTTP responses and FastAPI dependency overrides. They do not call NOAA and do not modify PostgreSQL.

## Frontend Tests

Located under `frontend/src/`, beside the code they test. They cover the typed API clients (error parsing, cancellation, which errors can be retried), `useApiResource` (per-source states, caching, cancellation, retry), every page's loading, empty, error, and Try again states, alert filters and paging sent as backend query parameters, chart data and summaries, superseded and repeated searches, the search history, the observation journal (the entry form, comparison wording, the accuracy table, and deleting after confirmation), routing, and keyboard navigation.

`src/test/setup.ts` fails any test that calls `fetch` without stubbing it, so no frontend test can reach a real server.

From `frontend/`:

```cmd
npm install
npm test
npm run test:watch
npm run lint
npm run build
```

## Testing Principles

**Tests must be deterministic.** A unit test should never fail because NOAA, Open-Meteo, Docker, or the internet is temporarily unavailable. Real integrations are verified separately through the manual checks below.

**A test that cannot fail is not a test.** The outage tests run the real services against a fake database with outbound HTTP disabled, so an endpoint that secretly called NOAA would fail loudly. They are paired with a control test asserting the network really is unreachable — without it, a broken fixture would let them pass for the wrong reason.

**Time and sleep are injected, never real.** Explanation and freshness functions take `now` as an argument, and the NOAA client takes its sleep function, so retry tests finish instantly. Adding retries without this slowed the suite by 80 percent.

## Manual Integration Checks

Automated tests do not replace end-to-end verification. Before closing a milestone:

```cmd
docker compose start postgres
cd backend
python -m alembic upgrade head
python -m alembic check
python -m uvicorn main:app --reload
```

Then confirm:

- `GET /health` reports both backend and database as ok.
- `GET /forecast?city=...` returns a score.
- Ingestion run twice per source. Every run satisfies `normalized = inserted + skipped`, and the second inserts 0.
- `GET /api/space-weather/current` returns populated `explanation_detail.caveats`.
- `GET /api/space-weather/alerts?severity=NOPE` returns 422 in the error envelope.
- `GET /api/space-weather/alerts/999999` returns 404 in the error envelope.
- The frontend loads real NOAA data, and an invalid city search does not remove the space-weather card.
- The browser console has no unexpected errors.

The Bruno collection in `docs/api-collection/` covers all of these, including the failure cases.

### Outage drill

The Week 3 definition of done requires stored data to remain available when NOAA fails. Point the NOAA URL at a local port with nothing listening, so the connection is refused immediately rather than waiting through timeouts. The environment variable takes precedence over `.env`, so no file needs editing:

```cmd
set NOAA_PLANETARY_K_INDEX_URL=http://127.0.0.1:9/nothing-listening
python -m uvicorn main:app --port 8099
```

Expected:

- `POST /api/admin/ingestion/noaa` returns 502 with code `upstream_unavailable`, and the message contains no connection internals.
- A row appears in `api_fetch_logs` with status `failed`.
- `GET /api/space-weather/current`, `/risk`, and both trend routes still return 200.

Stop the process and confirm normal ingestion succeeds again.

Week 5 extended the drill to all three NOAA products, which need their own variables:

```cmd
set NOAA_PLANETARY_K_INDEX_URL=http://127.0.0.1:9/nothing-listening
set NOAA_ALERTS_URL=http://127.0.0.1:9/nothing-listening
set NOAA_SOLAR_WIND_URL=http://127.0.0.1:9/nothing-listening
```

Each ingestion route should return the same fixed 502, and each attempt takes about eight seconds on Windows because the client retries twice.

## Week 5 Integration Checks

These run the whole application in a browser, so they are manual. The Week 5 report records the results.

### Clean setup

Clone the branch into a new folder and follow the README exactly, with a separate Compose project so an existing database is untouched (`docker compose -p astrocast_clean`, plus an override giving the container another name and port). Before ingestion, current conditions and risk return 404 "Run NOAA ingestion first" and the other NOAA routes return empty lists, and the Dashboard's NOAA cards say so with no Try again. After running all three ingestion routes twice, the second run of each should insert nothing. Remove the project afterwards with `docker compose -p astrocast_clean down -v`.

### Cities

| Search | Expected |
| --- | --- |
| New Brunswick, Tokyo, São Paulo, Reykjavík, Saint-Étienne | A forecast, with accented names matched |
| `paris`, `  Denver  ` | Case and surrounding spaces ignored |
| `New York, NY` | New York, New York |
| `12345` | Schenectady, New York, because Open-Meteo accepts postal codes |
| `Xyzzyqq`, `!!!`, `<script>alert(1)</script>` | "No location found for city: …", shown as plain text |
| `a` | "City must be at least 2 characters long." with no Try again |
| 101 characters | "City must be at most 100 characters long." |
| 100 characters with no spaces | The 404 message wraps inside its box at desktop and 375 px widths |

### Outages

Run each against a working frontend and watch every page:

- **Backend stopped.** Every source shows "The AstroCast server could not be reached" with its own Try again; navigation and page headings stay. After restarting the backend, Try again loads each source without reloading the page.
- **NOAA unreachable** (the variables above). Ingestion fails as described; every page keeps serving stored data with its age shown.
- **Open-Meteo unreachable** (`OPEN_METEO_GEOCODING_URL` and `OPEN_METEO_FORECAST_URL` set to the same dead address). Only the forecast cards fail, with Try again; the space-weather cards on the same page still load.
- **Database unreachable** (`DATABASE_URL` pointing at port 9). Stored-data sections show a 503 message with Try again, a city search still returns its forecast, and Earlier checks says the forecast could not be saved.

### Phone width

At 375 px, no page should scroll sideways. Check `document.documentElement.scrollWidth` against `clientWidth` on every page with real data loaded, because sample data is shorter than what NOAA and Open-Meteo return.

## Observation Journal Checks

Run against a backend on another port with its own throwaway database, so test entries never reach a real journal. Create it with `create database astrocast_journal_check`, run `alembic upgrade head` against it, and drop it afterwards.

| Check | Expected |
| --- | --- |
| Search a city on Observe Tonight, then journal it a few minutes later | Both comparisons, the forecast showing when it was checked |
| Journal the same city in the same minute as the search | No forecast comparison: the search finished after the stated time, so it was not made before the observation |
| Journal last night, as a rating | Only the rescored comparison, unless a search covered that hour |
| A time in the future for that city, or more than 30 days ago | The backend's message, no Try again |
| An unknown city | "No location found for city: …", no Try again |
| Open-Meteo unreachable (`OPEN_METEO_FORECAST_URL` at a dead port) | 502 with Try again; the form keeps its values, nothing is saved, and Try again saves the same entry once the service is back |
| Database unreachable | Both the list and the accuracy summary show the journal's 503 message with Try again |
| Delete | Asks first with focus on Cancel; the list and the summary reload |
| Clear history on Observe Tonight | Every journal entry and its frozen forecast remain |
| 375 px | No sideways scrolling; the accuracy table scrolls inside its own box |
