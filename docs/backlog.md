# AstroCast Backlog

Categories follow the roadmap: **Must** is required for the current week's definition of done, **Should** improves quality without blocking it, **Later** is deliberately out of scope.

## Week 3 — Complete

- [x] Separate clients, repositories, services, schemas, and routes.
- [x] Remove database operations from route functions.
- [x] Response DTOs that do not expose ORM objects.
- [x] Source timestamps and data-freshness fields.
- [x] `GET /api/space-weather/alerts` with severity, type, source, issued-date, and status filters.
- [x] `GET /api/space-weather/alerts/{id}` returning 404 for missing records.
- [x] Validate filter values.
- [x] Store a time-series metric and expose `GET /api/space-weather/trends/kp`.
- [x] Support start, end, and limit parameters; return ordered chart-friendly points.
- [x] `GET /api/space-weather/trends/solar-wind`.
- [x] Risk engine with Low, Moderate, High, and Severe thresholds.
- [x] Keep raw scientific values separate from interpreted risk.
- [x] Return contributing factors and rule identifiers.
- [x] Threshold boundary tests.
- [x] Deterministic explanation templates for Kp, solar wind, alerts, aurora implications, and technology impacts.
- [x] Caveats where the data cannot support a local conclusion.
- [x] Explanations available in current and detail responses.
- [x] Global exception handlers and a standard error envelope.
- [x] Timeouts and bounded retries for transient source errors.
- [x] Serve stored data during an external outage, verified against a live database.
- [x] Bruno request collection covering every route plus failure cases.
- [x] Update OpenAPI descriptions and `docs/api.md`.
- [x] Week 3 progress report.

Fixed during Week 3 verification, outside the listed tasks:

- [x] Ingestion counter semantics. `normalized_count` now reconciles every source; superseded alerts are no longer reported as skipped duplicates.
- [x] Ingestion 502 responses no longer echo upstream exception text.
- [x] Removed superseded commented-out code from `main.py` and `noaa_alert_parser.py`.

## Week 4 — Must

Multi-page frontend built against mock data first, so layout work does not wait on backend endpoints.

- [x] Add React Router with Dashboard, Observe Tonight, Space Weather, Alerts, Trends, Learn, and About routes.
- [x] Desktop and mobile navigation.
- [x] Page-level loading, empty, and error patterns.
- [x] Shared `Card`, `MetricCard`, `SeverityBadge`, `SectionHeader`, `LoadingState`, `ErrorState`, `EmptyState`, and `DataFreshness` components.
- [x] Night-friendly colour and typography system.
- [x] Dashboard built on mock data.
- [x] Move and improve the Week 1 forecast into the Observe Tonight page.
- [x] Space Weather and Alerts pages with severity badges and filters.
- [x] Recharts line charts on mock time series.
- [x] Learn page concept cards.
- [x] Responsive and keyboard-navigation review.
- [ ] Week 4 screenshots and report.

## Week 5 — Must

Replace mock data with typed real API calls, keeping UI behaviour stable.

- [x] Shared TypeScript response types matching the backend schemas.
- [x] API client modules by feature.
- [x] Centralized base URL and error parsing.
- [x] No direct fetch calls in UI components.
- [x] Dashboard connected to the local observing and current space-weather endpoints. The Dashboard's latest-alert and mini-trend cards were connected on Day 2 as well; the Alerts and Trends pages remain Days 3 and 4.
- [x] Independent loading and error states, so one failed source does not blank the dashboard.
- [x] Data timestamps and freshness shown.
- [x] Alert list and detail pages connected.
- [x] Filter controls connected to backend query parameters. The TypeScript copy of the filtering was removed.
- [x] Pagination or result limits if needed. Needed: 222 alerts were stored on Day 3. The list endpoint gained `offset` and `total`, and the page shows 25 at a time.
- [x] No-results and expired-alert states.
- [x] Kp and solar-wind trends connected. Solar wind is charted as hourly averages from a new `interval=hour` mode, the chart's threshold lines now come from the backend, and the Space Weather page is live as well. No page reads mock data any more; the fixtures moved under `src/test/`.
- [x] Units and timestamps formatted consistently. One measurement table in `utils/measurements.ts`; NOAA times always in UTC, forecast times always marked local.
- [x] Accessible chart labels and text summaries. Charts sit on a real time axis over the stated window, break the line across missing data, and say in text how many hours are empty.
- [x] Forecast snapshots saved when appropriate. At most one per place, forecast hour, and hour of checking; a save never blocks the forecast.
- [x] Recent searches or location history endpoint, without user accounts. `GET /api/locations/recent` and `GET /api/locations/{id}/forecasts`; the history is shared by everyone using the backend.
- [x] Recent forecast comparisons or a small history list. Observe Tonight lists recent searches and earlier checks, and compares only checks of the same night.
- [x] Request cancellation for superseded searches. Every client call takes an `AbortSignal`. A newer search on Observe Tonight cancels the older one, and `useApiResource` cancels a request when its inputs change or the page is left.
- [x] Duplicate button submissions prevented. Searching for the city already being checked, in any letter case, does nothing; the search button and that city's recent-search entry are disabled while it runs.
- [x] Friendly retry controls. A **Try again** button on every page and card that can fail for a reason worth retrying, reloading only that source. Not offered for a missing record or a rejected request.
- [x] Backend errors never expose internal traces. The ingestion handlers no longer echo SQL, and an unreachable database is a 503 with a fixed message instead of a generic 500. See the table in `docs/api.md`.
- [x] Full application run from a clean setup. A fresh clone with its own Compose project, following the README: install, migrations from empty, ingestion of all three products, both test suites, and every page. The README only showed the Kp ingestion command, and now shows all three.
- [x] Expected and invalid cities tested. Fourteen searches, recorded in `docs/testing.md` and the Week 5 report. Two defects found and fixed, listed below.
- [x] Backend-unavailable and NOAA-unavailable scenarios tested, plus Open-Meteo and the database. Each failed source is contained to its own card or section, and Try again recovers without a reload.
- [x] Documentation and Week 5 report. `docs/week-5-report.md`, with screenshots in `docs/screenshots/week-5/`. README and `docs/testing.md` brought up to date.

Fixed during Week 5, outside the listed tasks:

- [x] `/geocode`, `/forecast`, and `/apod` 502 responses no longer echo upstream exception text. The APOD message had included the request URL, and with it the NASA API key. Found on Day 1, because correct error parsing would have shown that text in the UI.
- [x] A "Clear history" option on Observe Tonight, added on request after Day 5. `DELETE /api/locations` removes every searched place and its checks; the page asks for confirmation first, with focus on Cancel.
- [x] A one-letter city showed "Request validation failed." Every 422 message now names the field and the rule it broke, without repeating the value. Found on Day 7.
- [x] A long city name with no spaces made the page scroll sideways, because the 404 message repeats the name. Loading, empty, and error messages now wrap anywhere, and `city` is capped at 100 characters. Found on Day 7.
- [x] Recent searches made Observe Tonight scroll sideways on a phone. The entries are buttons, and buttons are set to one line in `App.css`. Found on Day 7, because the Day 5 checks used short sample data.
- [x] The Dashboard keeps its city and last results when you move to another page and back. The navigation links return to the Dashboard's last address, and its cards show their cached responses at once while fresh ones load. A failed refresh shows the error instead of the cached data.

## Brought Forward

- [x] Observation journal, listed under Later until it was requested after Week 5. People record how the sky looked, as a score or a rating, and AstroCast compares it with the forecast it made beforehand and with a rescore of the same hour. A Journal page shows each comparison and an accuracy summary. This gives the scoring rules their first ground truth, so Week 6's changes can be measured against real observations, per scoring version.

## Should

Quality improvements that must not delay required work.

- [ ] Switch the frontend space-weather card to `explanation_detail` and render caveats distinctly.
- [x] Expose the hourly weather series and the per-factor score penalties from the backend. Done on Week 5 Day 2, together with a best observing window and a Pydantic response model for `/forecast`.
- [ ] Structured backend logging.
- [ ] Authenticate the ingestion administration routes.
- [ ] Scheduled ingestion instead of manual runs.
- [ ] Location disambiguation for cities sharing a name; show region and country before selection.
- [x] Persist searched locations to the `locations` table. Done on Week 5 Day 5, as part of the forecast history.
- [ ] Replace the fixed 10:00 PM forecast hour with the next appropriate local observing time. Since Week 5 Day 2 the hourly night (18:00 for twelve readings) and the best window are anchored to the same first forecast day, so a search made late in the evening can report hours that have already passed.
- [ ] Improve failed-search UI so stale cards cannot be mistaken for valid output.
- [ ] Update corrected NOAA measurements rather than skipping them.
- [ ] Frontend TypeScript interfaces regenerated from the OpenAPI schema.

## Week 8 — Must

- [ ] Replace `backend/requirements.txt` with a trimmed runtime dependency list. It is currently a full `pip freeze` pinning jupyter, streamlit, scikit-learn, matplotlib, seaborn, folium, and pyarrow, none of which AstroCast imports. The Week 5 clean setup measured the cost: about 1 GB and five minutes, and on Windows the pinned `setuptools` fails to install under a folder path longer than about 110 characters. Left alone during Week 3 because changing it mid-week risks breaking the working virtual environment for no Week 3 benefit, but it would produce a needlessly large Docker image and slow CI.

## Later

Outside the current milestone.

- NASA DONKI event enrichment
- User accounts, saved locations, notifications
- AI summary layer over validated facts
- Interactive sky maps
- Mobile application
- Partial-record ingestion, populating `failed_count`
