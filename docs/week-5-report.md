# Week 5 Progress Report

**Week goal.** Replace mock data with typed real API calls while preserving stable UI behavior. Deliver a coherent end-to-end product across local observing, current space weather, alerts, and trends.

**Branch.** `feature/week-5-backend-integration`

## Completed functionality

Every page now reads the live backend. No page imports sample data; the Week 4 mocks survive only as test fixtures under `frontend/src/test/`.

**Typed API layer (Day 1).** `frontend/src/api/` holds one client module per feature (`observeApi`, `spaceWeatherApi`, `historyApi`) over a shared `client.ts`, which owns the base URL (`VITE_API_BASE_URL`, default `http://localhost:8000`) and error parsing. Response types in `api/types/` mirror the Pydantic schemas field for field. The client turns the backend's error envelope into an `ApiRequestError` carrying the `code`. The old parser read FastAPI's `.detail` and silently dropped every message the backend had written.

**Dashboard (Day 2).** A city search kept in the address (`?city=`), the backend's score breakdown and limiting factor, the best observing window, geomagnetic activity with its risk assessment, the latest alert, and 24-hour Kp and solar-wind summaries. Each card loads, fails, and shows its age on its own. Moon and object recommendations are labelled as Week 6 features instead of showing invented values. The Dashboard also keeps its city and last results when you move to another page and back.

**Alerts (Day 3).** Filters and paging are backend query parameters, 25 alerts per page with a total. The TypeScript copy of the filtering was deleted. The detail page tells a missing alert from an unreachable server, and an expired alert says plainly that it no longer applies.

**Trends and Space Weather (Day 4).** Kp and solar wind charted from stored NOAA data on a real time axis over the stated window. Solar wind is drawn from hourly averages, a new `interval=hour` mode, and the line breaks across hours with no reading instead of sloping over them. Threshold lines come from the backend. One measurement table formats every unit; NOAA times are always UTC and forecast times always marked local.

**Forecast history (Day 5).** Every forecast is saved as a snapshot, at most one per place, forecast hour, and hour of checking. Observe Tonight lists recent searches and earlier checks, and compares only checks of the same night. A "Clear history" option followed on request.

**Reliability (Day 6).** Requests are cancelled when they are no longer wanted: a newer search cancels an older one, and a page cancels its requests when its inputs change or it closes. Repeating a search for the city already being checked does nothing. Failures that might succeed on a second attempt offer Try again, which reloads only that source. Backend errors never carry SQL, hosts, or exception text, and an unreachable database is a 503 with a fixed message.

**Integration verification (Day 7).** A clean setup from a fresh clone, fourteen city searches, four outage scenarios, and every page at phone width, all against real NOAA and Open-Meteo data. Three defects were found and fixed; see [Problems and fixes](#problems-and-fixes).

## Backend progress

- `/forecast` gained a response model (`schemas/observe.py`) and now returns what it had been computing and discarding: per-factor score penalties, the limiting factor, twelve hourly readings from 18:00 local time, and the best window.
- `/api/space-weather/alerts` gained `offset` and returns `total`. The page and the count share one filter function, and the sort has an ID tie-break so pages never overlap.
- `/api/space-weather/trends/solar-wind?interval=hour` returns every UTC hour of the window, with `null` for empty hours. Both trend responses carry `thresholds` from the risk rules.
- New `locations` routes: `GET /api/locations/recent`, `GET /api/locations/{id}/forecasts`, and `DELETE /api/locations`, all returning 503 when the database is unreachable.
- `api/errors.py`: the `/geocode`, `/forecast`, and `/apod` 502s no longer echo upstream exception text (the APOD message had included the NASA API key), the ingestion handlers no longer echo SQL, and `OperationalError` maps to 503 `service_unavailable`.
- Day 7: every 422 message names the rejected field and the rule it broke, and `city` accepts 2 to 100 characters.

## Frontend progress

- `hooks/useApiResource.ts` loads one source with its own loading, error, and ready states, caches by key so returning to a page shows the last response at once, cancels with an `AbortSignal`, and exposes `retry` only for errors worth retrying.
- Shared `SourceState`, `ResourceCard`, and `ErrorState` components give every section the same states and Try again button.
- `utils/measurements.ts` is the single table of units and decimals; `utils/format.ts` formats every time.
- `test/setup.ts` rejects any `fetch` a test did not stub, so no test can reach a real server.
- Day 7: loading, empty, and error messages wrap long unbroken text, and recent-search entries wrap on a phone.

## Database and ingestion progress

Migration `3b8555bec648` creates `forecast_snapshots`, and the `locations` table, part of the initial schema since Week 2 but never written to, is now used. A place is stored once per coordinate pair. A snapshot is refreshed rather than added when the same place and forecast hour are checked again within the hour. A failed save is rolled back and logged, and the forecast is still returned with `location_id: null`.

Ingestion itself did not change this week. On the clean setup, a first and a repeat run of each product reconciled on `normalized = inserted + skipped`:

```text
kp          run 1  fetched=61    normalized=61    inserted=61    skipped=0
alerts      run 1  fetched=61    normalized=61    inserted=61    skipped=0
solar wind  run 1  fetched=4110  normalized=4290  inserted=4290  skipped=0
kp          run 2  fetched=61    normalized=61    inserted=0     skipped=61
alerts      run 2  fetched=61    normalized=61    inserted=0     skipped=61
solar wind  run 2  fetched=4110  normalized=4290  inserted=0     skipped=4290
```

## Clean setup

The pushed branch was cloned from GitHub into a new folder and set up by following the README step by step, with its own Compose project and volume so the working database was untouched. Only two details differed from a newcomer's run: port 5433, because 5432 was in use, and a container name override, because `compose.yaml` fixes the name.

| Step | Result |
| --- | --- |
| `npm install` | 276 packages in 59 seconds, no warnings |
| Frontend tests, lint, build | 188 passed; lint clean; build succeeds |
| `pip install -r requirements.txt` | About 5 minutes, 998 MB venv. The first attempt failed; see below |
| `alembic upgrade head`, `alembic check` | Empty to `3b8555bec648` in three migrations; no drift |
| Backend tests | 243 passed, before the Day 7 fixes |
| Before ingestion | `/current` and `/risk` return 404 "Run NOAA ingestion first"; the Dashboard says so in each NOAA card, with no Try again |
| Ingestion, all three products | Results above. 61 alerts: 20 expired, 41 without an expiry, none active |
| Every page | Live data with honest ages. Kp was 5 hours old and labelled delayed; solar wind covered one day (25 hourly averages, "144 hours have no stored reading") because NOAA's per-minute product holds about a day |

Two setup findings:

- **The README showed only the Kp ingestion command.** A newcomer would have had no alerts and no solar wind. It now lists all three and says which pages each one feeds.
- **The first `pip install` failed on Windows' 260-character path limit.** `requirements.txt` is a full freeze that pins `setuptools`, whose test data unpacks folders about 145 characters below the repository root. The clone's folder path was long, so the deepest file reached 266 characters. In the working checkout the same file is at 188. The README now warns to keep the folder path under about 110 characters or enable long paths, and the Week 8 item to trim the requirements records the cost.

## City checks

Run against the clean backend, then repeated in the browser for the failures.

| Search | Result |
| --- | --- |
| New Brunswick | New Brunswick, New Jersey |
| Tokyo | Tokyo, Japan |
| São Paulo | São Paulo, Brazil |
| `paris` | Paris, Île-de-France |
| `  Denver  ` | Denver, Colorado |
| Reykjavík | Reykjavik, Iceland |
| Saint-Étienne | Saint-Etienne, France |
| `New York, NY` | New York, New York |
| `12345` | Schenectady, New York. Open-Meteo reads it as a postal code, so this is a valid search |
| `Xyzzyqq` | 404 "No location found for city: Xyzzyqq" |
| `!!!` | 404, same message |
| `<script>alert(1)</script>` | 404, shown as plain text. Nothing was injected |
| `a` | Was 422 "Request validation failed."; now "City must be at least 2 characters long." |
| 300 × `x` | Was a 404 repeating all 300 characters, pushing the page 2146 px wide; now 422 "City must be at most 100 characters long." |

No failed search was saved: the nine successful searches took location IDs 1 to 9 in order.

## Outage checks

All four against the clean stack, with each page loaded.

| Scenario | Result |
| --- | --- |
| Backend stopped | Every source shows "The AstroCast server could not be reached" with its own Try again: 6 on the Dashboard, 4 on Space Weather, 3 on Trends, 2 on Observe Tonight, 1 on an alert's detail page. Navigation, headings, and the search box stay usable, and the detail page does not claim the alert is missing. After a restart, Try again loaded each source without reloading the page |
| NOAA unreachable | All three ingestion routes return 502 `upstream_unavailable` with the fixed message and no connection detail. Each attempt is recorded in `api_fetch_logs` as `failed` after about 7.6 seconds of retries. Every read route still returns 200 |
| Open-Meteo unreachable | Only the Dashboard's two Tonight cards fail ("The location search service could not be reached"), each with Try again. Geomagnetic activity, the latest alert, and both trends load beside them |
| Database unreachable | Checked on Day 6: stored-data sections show the 503 message with Try again, a search still returns its forecast, and Earlier checks says it could not be saved |

One timing detail: pressing Try again while a backend is still starting fails again, correctly. The second press, once it was listening, recovered.

## Screenshots

From the clean stack at 1280 px, in `docs/screenshots/week-5/`:

| File | Shows |
| --- | --- |
| `dashboard.png` | The Dashboard for New Brunswick, with the score, best window, geomagnetic activity marked delayed, the latest alert, and 24-hour trends |
| `dashboard-forecast-unavailable.png` | Open-Meteo down: the forecast cards fail with Try again while the space-weather cards load |
| `observe-tonight.png` | Recent searches, the forecast, earlier checks, hourly conditions, and the score breakdown |
| `space-weather.png` | Current conditions with their age, solar wind, the risk rule that fired, and the caveats |
| `alerts.png` | The first page of 61 stored alerts |
| `trends.png` | A week of Kp, and solar wind covering only its last day, with the empty stretch stated in text |

## Tests added

Backend went from 182 to 250 passing, and frontend from 77 to 188.

| File | Covers |
| --- | --- |
| `backend/tests/test_forecast.py` | Tonight's hours across midnight, scoring every hour, the best window, the response schema, forecasting while the database is down |
| `backend/tests/test_forecast_history.py` | Snapshot saving and its one-hour refresh, recent searches, earlier checks, clearing, 503 without a database |
| `backend/tests/test_alert_paging.py` | Newest-first pages with an ID tie-break, and a total that applies the same filters |
| `backend/tests/test_trend_averages.py` | Hourly averages cut in UTC with every hour present, window limits, thresholds from the risk rules |
| `backend/tests/test_error_handling.py` | Added: no SQL or exception text from ingestion failures, 503 for an unreachable database, 422 messages that name the rule without repeating the value, the city length limits |
| `backend/tests/conftest.py` | A database session that fails like a lost connection unless a test installs its own |
| `frontend/src/api/*.test.ts` | Error parsing, query strings, cancellation, which errors are retryable |
| `frontend/src/hooks/useApiResource.test.ts` | States, caching, ignoring replaced results, cancellation, retry |
| `frontend/src/pages/*.test.tsx` | Every page against mocked clients: per-source failures, Try again, filters and paging sent to the backend, superseded and repeated searches, the history |

Two guards are worth singling out. The frontend test setup fails any `fetch` a test did not stub, so a test that forgets a mock fails instead of quietly calling a real server. And `conftest.py` exists because, on Day 5, a `/forecast` test briefly reached the real database. Its insert was rolled back, but the guard makes that impossible now.

## Important concepts learned

- **Cancel, don't just ignore.** A stale response can be ignored when it arrives, but aborting the request also stops the network call. Both are needed: a response can arrive in the instant before the abort.
- **Retry only what can change.** A 503 or a network failure may succeed on a second attempt; a 404 or a 422 will not. Offering Try again on the second kind promises something the app cannot deliver.
- **Real data is longer than sample data.** Both Day 7 layout defects passed every earlier check, because the sample data had short names and captions. The third, the unhelpful 422 message, simply had never been tried with a one-letter city.
- **A clean setup tests the instructions, not just the code.** The code installed and ran; the README was what was incomplete.

## Problems and fixes

| Problem | Fix |
| --- | --- |
| The old API helper dropped every backend error message | Typed client parsing the error envelope, with codes |
| `/geocode`, `/forecast`, and `/apod` 502s echoed upstream text, including the NASA key | Fixed messages; detail goes to the log |
| Ingestion failures echoed SQL and parameters | Fixed messages; detail goes to the log |
| An unreachable database was a generic 500 | 503 `service_unavailable` with a message the UI can show |
| A slower, older search could overwrite a newer one | Requests are aborted when replaced, and replaced results are ignored |
| A Day 5 test briefly wrote to the real database | `conftest.py` makes every route's database fail unless a test supplies one |
| A one-letter city showed "Request validation failed." | 422 messages name the field and the rule |
| A long city name made the page scroll sideways | Messages wrap anywhere; `city` capped at 100 characters |
| Recent searches made Observe Tonight scroll sideways on a phone | Those buttons now wrap, overriding the global one-line button style |
| The README showed one of the three ingestion commands | All three, with what each one feeds |

## Definition of done

| Item | Status |
| --- | --- |
| All primary pages use real backend data | Pass. No page imports sample data; verified on the clean stack |
| Typed clients and interfaces are used | Pass. Every request goes through `src/api/`; no component calls `fetch` |
| Filters affect backend queries | Pass. Severity, type, status, and page are query parameters; the TypeScript filter was deleted |
| Charts display real historical data | Pass. Kp and hourly solar wind from PostgreSQL, gaps shown as gaps |
| The app handles partial source failures gracefully | Pass. Four outage scenarios, each contained to its own sources, with Try again recovering in place |
| A clean setup can run frontend, backend, and database | Pass, with the README corrected and the Windows path-length caveat documented |

Scope-control warnings were respected:

- **No backend business logic in TypeScript.** Scoring, risk, alert status, filters, paging, hourly averaging, and chart thresholds all come from the backend, and the one TypeScript copy, alert filtering, was deleted on Day 3.
- **Timestamps stay visible.** Every NOAA reading shows when it was observed and how old it is. Stale and delayed data are labelled, and the explanation says so.
- **One failed card never blocks the Dashboard,** as the outage checks show.

## Deferred

- Trimming `backend/requirements.txt` remains a Week 8 item, now with measured costs: about 1 GB, five minutes, and the Windows path-length failure.
- From earlier in the week and still in the backlog's Should list:
  - Tonight's hours and the best window are anchored to the first forecast day, so a late-evening search can include past hours.
  - Cities sharing a name are not disambiguated.
  - The history and ingestion routes are unauthenticated.
  - The 500 kB bundle warning belongs to Week 7.

## Next week objective

Week 6: astronomy intelligence. Add Moon and darkness information, astronomy events, object-specific scores, and combined recommendations, so AstroCast is more than weather plus a score. Day 1 sets the minimum data (sunset, astronomical twilight, moonrise and moonset, illumination and phase, time zone), audits `astronomy_service.py`, and chooses calculation libraries with attribution. The Week 6 placeholders on the Dashboard and Observe Tonight mark where the results will appear.
