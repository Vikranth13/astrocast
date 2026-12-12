# AstroCast API Reference

## Base URL

Local development:

```text
http://127.0.0.1:8000
```

Interactive documentation:

```text
http://127.0.0.1:8000/docs
```

A Bruno request collection covering every route, including deliberate failure cases, is in `docs/api-collection/`.

## Design Notes

Three properties are worth knowing before reading the route list.

**Space-weather reads are served from storage.** `/api/space-weather/*` queries PostgreSQL and never calls NOAA. Ingestion is a separate, explicit action. This keeps the frontend fast, avoids hammering NOAA, and means these endpoints keep working during an upstream outage.

**Interpretation is deterministic.** Risk levels, geomagnetic classifications, and explanations come from rule engines with documented thresholds. No language model is involved, and no explanation ever contains a value absent from the structured response.

**Errors share one envelope.** Every non-success response has the same shape, whatever raised it.

## Error Format

```json
{
  "error": {
    "code": "not_found",
    "message": "Space-weather alert was not found.",
    "details": null
  }
}
```

| Field | Meaning |
|---|---|
| `code` | Stable machine-readable identifier. Branch on this, not on the message. |
| `message` | Human-readable summary. Wording may change between releases. |
| `details` | Extra structure where useful, otherwise `null`. Validation errors put per-field information here. |

Codes currently in use:

| Code | Status | Raised when |
|---|---|---|
| `bad_request` | 400 | The request is well-formed but semantically invalid, such as a reversed date range. |
| `not_found` | 404 | The route or the requested record does not exist. |
| `validation_error` | 422 | A query parameter or request body failed validation. The message names each rejected field and the rule it broke, such as "City must be at least 2 characters long.", without repeating the rejected value. A rejected list item is named by its field, not its position. `details` keeps FastAPI's per-field list. The journal also uses this code for its own rules, such as a time in the future. |
| `internal_error` | 500 | An unexpected failure. Deliberately generic. |
| `database_error` | 500 | Ingestion reached NOAA but could not save the result. Previously stored data is unchanged. |
| `upstream_unavailable` | 502 | NOAA, Open-Meteo, or the geocoding service could not be reached. |
| `service_unavailable` | 503 | PostgreSQL could not be reached. Any route that reads or writes stored data can return this. |

Internal failures are logged with their traceback on the server and reported generically to the client. Exception text, connection details, SQL, and tracebacks are never returned in a response.

### What the client sees and what the log keeps

| Failure | Response | Message | Server log |
|---|---|---|---|
| Database unreachable | 503 `service_unavailable` | "The AstroCast database could not be reached, so stored data is unavailable right now. Try again shortly." | Traceback with the host, port, and statement |
| Ingestion could not save its results | 500 `database_error` | "The ingestion run could not save its results to the database. Previously stored data is unchanged." | Traceback with the failed SQL and its parameters |
| Ingestion failed for another reason | 500 `internal_error` | "The ingestion run failed unexpectedly. The details were written to the server log." | Traceback |
| NOAA unreachable | 502 `upstream_unavailable` | Fixed message | The client library's error text |
| Open-Meteo or geocoding unreachable | 502 `upstream_unavailable` | Fixed message | The client library's error text |
| Anything else | 500 `internal_error` | Fixed message | Traceback with the method and path |

Tests in `backend/tests/test_error_handling.py` raise each of these with recognisable SQL and connection text, and assert that none of it reaches the response body.

### How the frontend treats each code

The frontend offers **Try again** only where asking again could get a different answer: `internal_error`, `service_unavailable`, `upstream_unavailable`, `upstream_timeout`, and its own `network_error`, `unexpected_response`, and `invalid_response`. A `not_found`, `validation_error`, or `bad_request` would come back the same, so those show the message with no retry.

A request the page no longer wants, such as a search replaced by a newer one or a page the user has left, is cancelled with an `AbortSignal`. The client reports it as `cancelled`, and the page ignores it rather than showing an error.

## Route Summary

| Method | Route | Purpose |
|---|---|---|
| GET | `/` | Confirms the backend is running |
| GET | `/health` | Backend and database health |
| GET | `/geocode?city=` | Converts a city name into location data |
| GET | `/forecast?city=` | Local stargazing forecast and score |
| GET | `/api/locations/recent` | Recently searched places with their latest check |
| GET | `/api/locations/{id}/forecasts` | One place's saved forecast checks |
| DELETE | `/api/locations` | Clear the whole search history |
| POST | `/api/journal/entries` | Record an observation and compare it with AstroCast |
| GET | `/api/journal/entries` | Journal entries, latest observation first |
| DELETE | `/api/journal/entries/{id}` | Delete one journal entry |
| GET | `/api/journal/accuracy` | AstroCast's accuracy against the journal |
| GET | `/apod` | NASA Astronomy Picture of the Day |
| GET | `/api/space-weather/current` | Newest stored Kp observation |
| GET | `/api/space-weather/risk` | Deterministic risk assessment |
| GET | `/api/space-weather/alerts` | Filterable alert list |
| GET | `/api/space-weather/alerts/{id}` | One alert with an explanation |
| GET | `/api/space-weather/trends/kp` | Kp time series |
| GET | `/api/space-weather/trends/solar-wind` | Solar-wind time series |
| POST | `/api/admin/ingestion/noaa` | Run Kp ingestion |
| POST | `/api/admin/ingestion/noaa/alerts` | Run alert ingestion |
| POST | `/api/admin/ingestion/noaa/solar-wind` | Run solar-wind ingestion |

## System

### `GET /health`

```json
{
  "status": "ok",
  "database": "ok"
}
```

`database` is `unavailable` when PostgreSQL cannot be reached. The application still starts in that state so the external-API forecast routes remain usable.

## Local Observing

### `GET /geocode`

| Parameter | Type | Required | Validation |
|---|---|---|---|
| `city` | string | Yes | 2 to 100 characters |

Returns name, region, country, latitude, longitude, and timezone. Only the first matching result is returned; cities sharing a name are not yet disambiguated.

### `GET /forecast`

| Parameter | Type | Required | Validation |
|---|---|---|---|
| `city` | string | Yes | 2 to 100 characters |

A city outside those lengths returns 422 before any lookup. The longest real place names are about 85 characters, and the cap bounds both the geocoder request and the name repeated in a 404. A name that matches nothing returns 404 `not_found`. Open-Meteo also accepts postal codes, so `12345` finds Schenectady, New York.

The response contract is `ForecastResponse` in `backend/schemas/observe.py`. It contains:

- `location`: the matched place, with its time zone.
- `forecast_time` and `conditions`: the headline hour, 22:00 on the first forecast day, and its cloud cover, precipitation probability, temperature, wind speed, and visibility.
- `stargazing`: the score and rating for that hour, the explanation, `limiting_factor` (the label of the limiting condition that costs the most points, or `null`), and `factors`. Each factor gives its label, measured value and unit, the `penalty` it subtracted, `is_limiting`, and a note that reuses the explanation's wording.
- `hourly`: every hour of the observing night, scored with the same rules. The night is a fixed window from 18:00 for twelve readings, until Week 6 adds real sunset and twilight times.
- `best_window`: the longest run of consecutive hours rated Good or better (60 and above), with the earliest run winning a tie. When no hour reaches Good, it is the single best hour with `qualifies: false`. It is `null` only when no hourly readings exist.

- `location_id`: the place's id in the search history, or `null` when the forecast could not be saved there.

All times are Open-Meteo local times for the location, such as `2026-10-19T22:00`, with no UTC offset.

This route calls Open-Meteo live, so it is the one place a network failure is visible to the user. Upstream failures return 502 with a fixed message; the upstream error detail is written to the server log only.

Each successful forecast is also saved to the search history (see below). Saving never decides whether the forecast is returned: while PostgreSQL is unavailable, the forecast still arrives, with `location_id: null`.

## Search History

There are no user accounts. The history belongs to this backend and is shared by everyone using it.

**Saving rule.** At most one snapshot per place, forecast hour, and hour of checking. A repeat search within 60 minutes for the same place and forecast hour updates that snapshot instead of adding another. Repeat clicks, the Dashboard refreshing, and development mode's doubled requests therefore don't fill the history with near-identical rows.

Both routes return 503 with code `service_unavailable` when the database cannot be reached.

### `GET /api/locations/recent`

| Parameter | Type | Notes |
|---|---|---|
| `limit` | int | 1–20, default 5 |

Recently searched places, most recently checked first. Each entry has `location` (with its `id`) and `latest`, the most recent check:

```json
{
  "count": 1,
  "searches": [
    {
      "location": {
        "id": 7,
        "name": "Paris",
        "region": "Ile-de-France",
        "country": "France",
        "latitude": 48.85341,
        "longitude": 2.3488,
        "timezone": "Europe/Paris"
      },
      "latest": {
        "retrieved_at": "2026-10-23T20:00:00Z",
        "forecast_time": "2026-10-23T22:00",
        "score": 81,
        "rating": "Excellent",
        "limiting_factor": null,
        "best_window_first_hour": "2026-10-23T21:00",
        "best_window_last_hour": "2026-10-24T03:00",
        "best_window_qualifies": true
      }
    }
  ]
}
```

`retrieved_at` is when the forecast was fetched, in UTC. `forecast_time` is the local hour it was for, so a check of one night is never mistaken for a change in another.

### `GET /api/locations/{location_id}/forecasts`

| Parameter | Type | Notes |
|---|---|---|
| `limit` | int | 1–50, default 10 |

One place's saved checks, newest first, as `location`, `count`, and `snapshots`, each snapshot shaped like `latest` above. Returns 404 with code `not_found` for an id that has never been searched.

### `DELETE /api/locations`

Deletes every searched place and every saved check, in one transaction, and reports what it removed:

```json
{
  "deleted_locations": 2,
  "deleted_snapshots": 5
}
```

Snapshots go with their places through the foreign key's `ON DELETE CASCADE`. This cannot be undone, and because the history is shared it clears it for everyone using the backend. Like the ingestion routes, it is **not authenticated**. Observe Tonight asks for confirmation before calling it.

### `GET /apod`

NASA Astronomy Picture of the Day. Returns 502 when NASA fails, which is common with the shared `DEMO_KEY`.

## Observation Journal

Observers record how the sky actually looked at a place and time. Each entry is saved beside two numbers AstroCast gave for the same hour, which is how AstroCast measures its own accuracy:

| Comparison | Where it comes from | What it tests |
|---|---|---|
| `forecast` | The latest forecast saved to the search history **before** the observation whose night included the observed hour. `null` when no search covered it. | The product as people use it: weather-forecast error and scoring rules together |
| `rescored` | The same scoring rules applied to the latest Open-Meteo data for that hour, fetched when the entry is saved | The scoring rules alone, without the forecast's own error |

Both are frozen on the entry when it is saved, with `scoring_version` naming the rules that produced them (currently `weather-1`). A later search never changes what an entry is compared with.

The journal is separate from the search history: each entry keeps its own copy of the place, so clearing the history leaves the journal intact. There are no user accounts. The journal is shared by everyone using the backend, and deleting an entry is **not authenticated**.

Every journal route returns 503 `service_unavailable` when the database cannot be reached.

### `POST /api/journal/entries`

```json
{
  "city": "Denver",
  "observed_at": "2026-12-11T22:30",
  "score": 40,
  "limits": ["moon", "haze"]
}
```

| Field | Type | Required | Validation |
|---|---|---|---|
| `city` | string | Yes | 2 to 100 characters. The first geocoding match is used, as for `/forecast`. |
| `observed_at` | string | Yes | Local date and time at the place, `YYYY-MM-DDTHH:MM`, with no offset. No more than 15 minutes in the future and at most 30 days ago. |
| `score` | int | One of `score` or `rating` | 0 to 100 |
| `rating` | string | One of `score` or `rating` | `Excellent`, `Good`, `Okay`, `Poor`, or `Bad` |
| `limits` | list | No | Any of `clouds`, `moon`, `haze`, `light_pollution`, `wind`, `dew_or_fog`. Repeats are dropped. |

A score is given its rating with the same bands AstroCast uses (Excellent 80 and up, Good 60, Okay 40, Poor 20), so both sides of the comparison use one scale.

**Matching rules.**

- The local time is converted to UTC in the place's time zone. A time that a daylight-saving change skips or repeats is read as its first occurrence.
- The observation is compared at the nearest whole hour: 22:29 becomes 22:00, and 22:30 becomes 23:00.
- `forecast` searches up to 50 saved forecasts of that place fetched before the observation, newest first, and uses the first one whose hourly night includes that hour.
- `rescored` asks Open-Meteo for as many past days as the observation needs, and scores that hour with the rules in `backend/services/scoring_service.py`.

Returns 201 with the saved entry:

```json
{
  "id": 12,
  "place": {
    "name": "Denver",
    "region": "Colorado",
    "country": "United States",
    "latitude": 39.739236,
    "longitude": -104.984862,
    "timezone": "America/Denver"
  },
  "observed_at": "2026-12-12T05:30:00Z",
  "observed_local_time": "2026-12-11T22:30",
  "observed_hour": "2026-12-11T23:00",
  "score": 40,
  "rating": "Okay",
  "limits": ["moon", "haze"],
  "forecast": {
    "score": 90,
    "rating": "Excellent",
    "retrieved_at": "2026-12-11T20:00:00Z",
    "conditions": {
      "cloud_cover_percent": 10,
      "precipitation_probability_percent": 0,
      "temperature_f": 30,
      "wind_speed_mph": 5,
      "visibility_miles": 15
    },
    "rating_steps": -2,
    "score_difference": -50
  },
  "rescored": { "...": "the same shape, retrieved when the entry was saved" },
  "scoring_version": "weather-1",
  "created_at": "2026-12-12T06:00:00Z"
}
```

`rating_steps` is the observer's rating minus AstroCast's, counted in rating bands, so **a negative number means AstroCast was too optimistic**. `score_difference` is the observer's score minus AstroCast's, and is `null` when the observer gave a rating instead of a number.

| Failure | Response |
|---|---|
| A field breaks its rule, both or neither of `score` and `rating`, an unreadable time, a time in the future, or more than 30 days ago | 422 `validation_error` |
| The city matches nothing | 404 `not_found` |
| Open-Meteo cannot be reached | 502 `upstream_unavailable` |
| The database cannot be reached | 503 `service_unavailable` |

Nothing is saved when any step fails. Checks that need no network run first, and Open-Meteo is called before the database is touched.

### `GET /api/journal/entries`

| Parameter | Type | Notes |
|---|---|---|
| `limit` | int | 1–100, default 20 |
| `offset` | int | 0 or more, default 0 |

One page of entries, latest observation first, as `total` (every entry), `count` (this page), and `entries`, each shaped like the response above.

### `DELETE /api/journal/entries/{entry_id}`

Deletes one entry and returns `{"deleted_id": 12}`. Returns 404 `not_found` for an id that does not exist. This cannot be undone.

### `GET /api/journal/accuracy`

AstroCast's accuracy for entries scored under the current rules. Entries saved under an earlier `scoring_version` are left out, so a change to the formula starts a fresh measurement.

```json
{
  "scoring_version": "weather-1",
  "entries": 14,
  "comparisons": [
    {
      "source": "forecast",
      "compared": 9,
      "same_rating": 4,
      "within_one_rating": 7,
      "too_optimistic": 4,
      "too_pessimistic": 1,
      "scored": 6,
      "mean_difference": -8.5,
      "mean_absolute_difference": 14.2,
      "optimistic_limits": [
        { "limit": "clouds", "count": 3 },
        { "limit": "moon", "count": 2 }
      ]
    },
    { "source": "rescored", "...": "the same fields" }
  ]
}
```

| Field | Meaning |
|---|---|
| `compared` | Entries that have this comparison |
| `same_rating` | Entries where the observer's rating matched AstroCast's |
| `within_one_rating` | Entries no more than one rating apart, including exact matches |
| `too_optimistic`, `too_pessimistic` | Entries where AstroCast rated the sky better, or worse, than the observer |
| `scored` | Entries where the observer gave a number; only these are averaged |
| `mean_difference` | Average of observer minus AstroCast. Negative means AstroCast runs optimistic. `null` when `scored` is 0. |
| `mean_absolute_difference` | Average size of the miss, in points |
| `optimistic_limits` | What observers named when AstroCast was too optimistic, most often first |

A miss blamed on clouds in `forecast` but not in `rescored` points at the weather forecast. A miss blamed on the Moon in both points at the scoring rules, which do not yet include the Moon.

## Space Weather

### `GET /api/space-weather/current`

The newest stored planetary K-index observation.

```json
{
  "source": "NOAA_SWPC",
  "metric_name": "planetary_k_index",
  "observed_at": "2026-09-01T00:00:00Z",
  "ingested_at": "2026-09-01T03:04:35.859269Z",
  "freshness": {
    "status": "current",
    "age_minutes": 191
  },
  "geomagnetic_activity": {
    "level": "below_storm",
    "label": "Below geomagnetic storm level",
    "noaa_scale": null,
    "is_storm": false
  },
  "facts": {
    "kp": 1.0,
    "a_running": 4,
    "station_count": 8
  },
  "explanation": "The planetary K-index is 1.00, which is below the NOAA G1 geomagnetic storm threshold. The observation is approximately 3 hours old and AstroCast classifies the source data as current.",
  "explanation_detail": {
    "summary": "The planetary K-index is 1.00, which is below the NOAA G1 geomagnetic storm threshold.",
    "details": [
      "Activity is below storm level, so aurora is unlikely to extend beyond the usual high-latitude auroral zone. Geomagnetic activity alone does not establish whether aurora will be visible from a specific place. Local visibility also depends on geomagnetic latitude, hours of darkness, and cloud cover, none of which are included in this assessment.",
      "The observation is approximately 3 hours old and AstroCast classifies the source data as current."
    ],
    "caveats": [
      "AstroCast output is informational and depends on the accuracy and timeliness of the NOAA source data."
    ]
  }
}
```

`explanation` is a flat string kept for the existing frontend card. `explanation_detail` carries the structured version and is the field new clients should use.

Freshness thresholds: `current` up to 4 hours, `delayed` up to 12 hours, `stale` beyond that.

Returns 404 with code `not_found` before the first ingestion run.

### `GET /api/space-weather/risk`

Deterministic risk assessment. Returns `raw_values` (the measurements and their observation times), `risk` (level, contributing factors, rule ids), and `explanation`.

Levels are `low`, `moderate`, `high`, and `severe`. Kp is the primary signal. Solar-wind speed and density are supporting conditions that can raise the level conservatively but cannot on their own produce `severe`.

Each contributing factor carries the `rule_id` that produced it, so an assessment can be traced back to the rule that caused it.

Returns 404 when no Kp measurement is stored.

### `GET /api/space-weather/alerts`

Stored NOAA notifications, newest first. Filters combine with AND.

| Parameter | Type | Notes |
|---|---|---|
| `severity` | enum | `G1`–`G5` geomagnetic, `R1`–`R5` radio blackout, `S1`–`S5` solar radiation |
| `type` | enum | `alert`, `warning`, `watch`, `summary`, `cancellation`, `other` |
| `source` | enum | `NOAA_SWPC` |
| `issued_start` | datetime | ISO 8601, inclusive |
| `issued_end` | datetime | ISO 8601, inclusive |
| `status` | enum | `active`, `expired`, `unknown` |
| `limit` | int | 1–500, default 100 |
| `offset` | int | 0 or more, default 0. Matching alerts to skip before this page |

The response carries `count` (alerts on this page), `total` (alerts matching the filters across every page), `offset`, and `alerts`. The page and the total come from the same filters and the same moment, so they always describe the same set. Alerts sharing an issue time are ordered by id, so consecutive pages never overlap or skip one.

`status` is derived from the stored expiry time. NOAA does not always supply one; those alerts are `unknown` rather than being guessed at.

An invalid enum value returns 422 with the field named in `details`. An `issued_start` later than `issued_end` returns 400 rather than an empty list.

### `GET /api/space-weather/alerts/{alert_id}`

One alert, with a deterministic `explanation` object the list endpoint omits. The explanation names the event family implied by the severity prefix and states plainly when the status cannot be determined from stored data.

Returns 404 with code `not_found` for an unknown id.

### `GET /api/space-weather/trends/kp`

Chart-ready points ordered by observation time.

| Parameter | Type | Notes |
|---|---|---|
| `start` | datetime | ISO 8601, inclusive |
| `end` | datetime | ISO 8601, inclusive |
| `limit` | int | 1–2000, default 500 |

```json
{
  "source": "NOAA_SWPC",
  "metric_name": "planetary_k_index",
  "unit": "index",
  "count": 2,
  "points": [
    { "observed_at": "2026-08-31T21:00:00Z", "value": 1.33 },
    { "observed_at": "2026-09-01T00:00:00Z", "value": 1.0 }
  ],
  "thresholds": [
    {
      "rule_id": "KP_G1_G2",
      "factor": "planetary_k_index",
      "value": 4.67,
      "unit": "index",
      "label": "G1 storm"
    }
  ]
}
```

`thresholds` are the reference values the risk engine applies, taken from the same constants as the rules, so a chart can draw them without keeping its own copy.

### `GET /api/space-weather/trends/solar-wind`

The same parameters, plus `interval`.

| Parameter | Type | Notes |
|---|---|---|
| `interval` | enum | `reading` (default) or `hour` |

- **With `reading`:** each point groups the speed, density, and temperature measurements recorded for one observation time, with the reporting station where NOAA supplies it.
- **With `hour`:**
  - Each point is the average of one UTC hour.
  - Every hour from `start` to `end` is present, in order. An hour that holds no stored reading has `null` values, so a chart shows the gap instead of joining the readings on either side.
  - `station` is `null`, because an hour can mix stations.
  - `start` is required. `limit` caps the number of hours, and a longer window returns 400.

The response carries `interval` and `thresholds`: `SW_SPEED_ELEVATED` at 500 km/s and `SW_DENSITY_ELEVATED` at 10 per cm³.

## Administration

Three routes trigger ingestion manually. They are development tools, they are **not authenticated**, and they must not be exposed publicly in their current form.

| Route | Source |
|---|---|
| `POST /api/admin/ingestion/noaa` | Planetary K-index |
| `POST /api/admin/ingestion/noaa/alerts` | Alert notifications |
| `POST /api/admin/ingestion/noaa/solar-wind` | Real-time solar wind |

All three return the same summary:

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

| Field | Meaning |
|---|---|
| `fetched` | Raw records NOAA returned |
| `normalized` | Logical records after validation, filtering, and supersede resolution |
| `inserted` | Normalized rows newly stored |
| `skipped` | Normalized rows already stored |
| `failed` | Normalized rows that could not be processed |

The invariant, for every source:

```text
normalized = inserted + skipped
```

`fetched` is deliberately not part of that equation. The difference between `fetched` and `normalized` shows what normalization did, and it is signed:

- **Alerts collapse.** NOAA reissues a notification under the same serial number when it is corrected, and only the newest version survives parsing. A run fetching 75 rows may normalize to 73. Those two rows were superseded, not rejected as duplicates.
- **Solar wind expands.** One reading yields separate speed, density, and temperature measurements, so 3521 source rows can normalize to 4092. A successful first run legitimately stores more rows than it fetched.
- **Kp is one to one**, so the two values match.

A repeat run should insert 0 and skip everything, with `normalized` unchanged.

### Failure behaviour

An unreachable NOAA returns 502 with code `upstream_unavailable`, and the attempt is still recorded in `api_fetch_logs` with status `failed`. The response message is fixed; the underlying exception is logged server-side only.

Every attempt writes a fetch log, successful or not. `normalized_count` on that log is zero when the run failed before parsing, and the real count when parsing had finished and a later step failed.

Crucially, a failed ingestion does not affect reads. `/current`, `/risk`, and both trend routes continue to serve stored data throughout, which is why none of them document a 502.

A failure while saving returns a fixed message, never the SQL. The stored data from earlier runs is unchanged, because the run's writes are rolled back.
