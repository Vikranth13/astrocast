# AstroCast Database

## Overview

AstroCast uses PostgreSQL as its persistent relational database.

SQLAlchemy defines the database models in Python, while Alembic creates and versions the physical PostgreSQL schema.

The database currently contains six application tables:

* `locations`
* `forecast_snapshots`
* `journal_entries`
* `space_weather_alerts`
* `space_weather_measurements`
* `api_fetch_logs`

Alembic also maintains an `alembic_version` table to track the currently applied migration revision.

## Schema Management

Database tables must be created and changed through Alembic migrations.

Do not use manually created tables or `Base.metadata.create_all()` as the primary schema-management method.

Common commands:

```cmd
python -m alembic current
python -m alembic history
python -m alembic upgrade head
python -m alembic downgrade -1
python -m alembic check
```

## Tables

### locations

Stores normalized locations returned by the geocoding service.

| Column       | Type      | Required | Purpose                    |
| ------------ | --------- | -------: | -------------------------- |
| `id`         | Integer   |      Yes | Primary key                |
| `name`       | String    |      Yes | City or location name      |
| `region`     | String    |       No | State, province, or region |
| `country`    | String    |       No | Country name               |
| `latitude`   | Numeric   |      Yes | Geographic latitude        |
| `longitude`  | Numeric   |      Yes | Geographic longitude       |
| `timezone`   | String    |       No | IANA timezone              |
| `created_at` | Timestamp |      Yes | Record creation time       |

Constraint:

```text
UNIQUE(latitude, longitude)
```

This prevents the same coordinate pair from being stored repeatedly.

Every successful `/forecast` search stores its place here once, keyed on the coordinates rounded to the six decimal places the columns hold. A repeat search refreshes the name, region, country, and time zone.

### forecast_snapshots

Stores what each local observing forecast showed and when, so later checks of the same place can be compared with earlier ones. There are no user accounts, so the history is shared by everyone using the backend.

| Column | Type | Required | Purpose |
| --- | --- | ---: | --- |
| `id` | Integer | Yes | Primary key |
| `location_id` | Integer | Yes | The searched place, in `locations` |
| `retrieved_at` | Timestamp with time zone | Yes | When AstroCast fetched the forecast, in UTC |
| `forecast_time` | String | Yes | The local forecast hour, with no offset, as the forecast returns it |
| `score` | Integer | Yes | Stargazing score for that hour |
| `rating` | String | Yes | Rating for that score |
| `limiting_factor` | String | No | The costliest limiting condition, if any |
| `best_window_first_hour` | String | No | First hour of the best observing window |
| `best_window_last_hour` | String | No | Last hour of the best observing window |
| `best_window_qualifies` | Boolean | No | Whether the window reaches Good |
| `response` | JSONB | Yes | The full forecast, exactly as it was returned |
| `created_at` | Timestamp | Yes | Record creation time |

Index:

```text
(location_id, retrieved_at)
```

The index serves both history queries: the latest snapshot for each place, and one place's snapshots newest first.

**Saving rule.** At most one snapshot per place, forecast hour, and hour of checking. A repeat check within 60 minutes of the latest snapshot for the same place and forecast hour updates that snapshot instead of adding another. The rule is applied by `services/forecast_history_service.py` rather than a constraint, because "within the hour" is relative to the moment of the new check.

**Failure rule.** A failed save is rolled back and logged, and the forecast is still returned, with a null `location_id`. `/forecast` must keep working while PostgreSQL is unavailable.

**Clearing.** `DELETE /api/locations` deletes every row in `locations`, and the cascade removes every snapshot with it, in one transaction.

### journal_entries

Stores observers' records of how the sky actually looked, each beside the two numbers AstroCast gave for the same place and hour. Comparing them measures AstroCast's accuracy. There are no user accounts, so the journal is shared by everyone using the backend.

| Column | Type | Required | Purpose |
| --- | --- | ---: | --- |
| `id` | Integer | Yes | Primary key |
| `place_name` | String | Yes | The place geocoding matched |
| `region` | String | No | State, province, or region |
| `country` | String | No | Country name |
| `latitude` | Numeric | Yes | Latitude, rounded like `locations` |
| `longitude` | Numeric | Yes | Longitude, rounded like `locations` |
| `timezone` | String | No | IANA time zone used to read the local time |
| `observed_at` | Timestamp with time zone | Yes | The observation, in UTC |
| `observed_local_time` | String | Yes | The local time as entered, with no offset |
| `observed_hour` | String | Yes | The nearest whole local hour, as forecast hours are written |
| `observed_score` | Integer | No | The observer's score, 0 to 100, when they gave one |
| `observed_rating` | String | Yes | The observer's rating, chosen or derived from the score |
| `limits` | Array of String | Yes | What limited the view; empty by default |
| `forecast_score` | Integer | No | AstroCast's forecast for that hour, saved before the observation |
| `forecast_rating` | String | No | Its rating |
| `forecast_retrieved_at` | Timestamp with time zone | No | When that forecast was fetched |
| `forecast_conditions` | JSONB | No | The weather readings it was scored from |
| `weather_score` | Integer | No | AstroCast's score for the latest weather data, fetched on saving |
| `weather_rating` | String | No | Its rating |
| `weather_conditions` | JSONB | No | The weather readings it was scored from |
| `scoring_version` | String | Yes | The scoring rules both numbers came from |
| `created_at` | Timestamp | Yes | Record creation time, which is also when the weather data was fetched |

Constraints: `observed_score`, `forecast_score`, and `weather_score` are between 0 and 100 when present, and `observed_rating` is one of `Excellent`, `Good`, `Okay`, `Poor`, or `Bad`.

Index:

```text
(observed_at)
```

The index serves the list, which is latest observation first.

**No foreign key.** The place is copied onto each entry instead of referencing `locations`, because clearing the search history deletes every location, and an observation must outlive that. The earlier forecast is found through `locations` and `forecast_snapshots` when the entry is saved, then copied onto it.

**Frozen comparisons.** Both AstroCast numbers are fixed when the entry is saved. A later search never changes what an entry is compared with, and `scoring_version` lets accuracy be reported separately once the scoring rules change.

### space_weather_alerts

Stores normalized alerts, warnings, and notices from space-weather sources.

| Column              | Type      | Required | Purpose                      |
| ------------------- | --------- | -------: | ---------------------------- |
| `id`                | Integer   |      Yes | Primary key                  |
| `source`            | String    |      Yes | Source system                |
| `external_id`       | String    |       No | Source-provided identifier   |
| `deduplication_key` | String    |      Yes | Stable normalized record key |
| `alert_type`        | String    |      Yes | Alert category               |
| `severity`          | String    |       No | Severity or risk category    |
| `issued_at`         | Timestamp |      Yes | Source issue time            |
| `expires_at`        | Timestamp |       No | Source expiration time       |
| `summary`           | Text      |      Yes | Normalized alert summary     |
| `raw_payload`       | JSONB     |      Yes | Original source record       |
| `created_at`        | Timestamp |      Yes | Database creation time       |

Deduplication constraint:

```text
UNIQUE(source, deduplication_key)
```

### space_weather_measurements

Stores normalized numeric or textual space-weather measurements.

| Column              | Type      | Required | Purpose                      |
| ------------------- | --------- | -------: | ---------------------------- |
| `id`                | Integer   |      Yes | Primary key                  |
| `source`            | String    |      Yes | Source system                |
| `deduplication_key` | String    |      Yes | Stable normalized record key |
| `metric_name`       | String    |      Yes | Internal metric name         |
| `observed_at`       | Timestamp |      Yes | Measurement observation time |
| `numeric_value`     | Numeric   |       No | Numeric measurement          |
| `text_value`        | Text      |       No | Textual measurement          |
| `unit`              | String    |       No | Measurement unit             |
| `station`           | String    |       No | Source station or instrument |
| `raw_payload`       | JSONB     |      Yes | Original source record       |
| `created_at`        | Timestamp |      Yes | Database creation time       |

At least one of `numeric_value` or `text_value` must be present.

Deduplication constraint:

```text
UNIQUE(source, deduplication_key)
```

The table has a composite index on:

```text
metric_name, observed_at
```

This supports queries for recent values of a particular metric.

### api_fetch_logs

Stores an audit record for each external API ingestion attempt.

| Column             | Type      | Required | Purpose                   |
| ------------------ | --------- | -------: | ------------------------- |
| `id`               | Integer   |      Yes | Primary key               |
| `source`           | String    |      Yes | External source           |
| `endpoint`         | String    |      Yes | Requested endpoint        |
| `status`           | String    |      Yes | Ingestion status          |
| `started_at`       | Timestamp |      Yes | Attempt start time        |
| `completed_at`     | Timestamp |       No | Attempt completion time   |
| `duration_ms`      | Integer   |       No | Total duration            |
| `http_status_code` | Integer   |       No | External HTTP result      |
| `fetched_count`    | Integer   |      Yes | Raw source records received |
| `normalized_count` | Integer   |      Yes | Logical records after normalization |
| `inserted_count`   | Integer   |      Yes | Normalized rows newly stored |
| `skipped_count`    | Integer   |      Yes | Normalized rows already stored |
| `failed_count`     | Integer   |      Yes | Normalized rows that failed |
| `error_message`    | Text      |       No | Failure information       |
| `created_at`       | Timestamp |      Yes | Database creation time    |

Allowed status values:

```text
started
success
partial
failed
```

Every ingestion attempt should produce a separate fetch-log row. This table intentionally has no deduplication constraint.

#### Counter reconciliation

For a successful run, every source satisfies:

```text
normalized_count = inserted_count + skipped_count
```

`fetched_count` is deliberately outside that equation, because normalization is not one to one. The difference between the two is signed and describes what normalization did:

| Source | Typical relationship | Why |
| --- | --- | --- |
| Planetary K-index | `fetched = normalized` | One measurement per source record |
| Alerts | `fetched > normalized` | NOAA reissues a corrected notification under the same serial; only the newest version survives parsing |
| Solar wind | `fetched < normalized` | One reading yields separate speed, density, and temperature measurements |

A superseded alert is not a duplicate, and a solar-wind expansion is not an error. Reporting either through `skipped_count` would misdescribe what happened, which is what the earlier accounting did.

`normalized_count` is zero when a run fails before parsing. When parsing completed and a later step failed, it records the count the run had reached.

#### Historical rows

Migration `0dc8d08221c3` added `normalized_count` and backfilled existing successful rows with `inserted_count + skipped_count`.

That backfill is exact for historical planetary K-index and solar-wind rows. It is **approximate for historical alert rows**, which were written when `skipped_count` was derived as `fetched_count - inserted_count`. Those rows inherit the old overstatement and can read slightly high. Alert runs recorded after that migration are correct.

## Deduplication Strategy

External data is normalized before persistence.

The parser will generate a deterministic `deduplication_key` from source fields that identify one logical record.

The database then enforces:

```text
UNIQUE(source, deduplication_key)
```

This allows repeated ingestion runs while preventing duplicate alerts or measurements.

## Raw Payload Policy

Normalized fields are used by AstroCast services and API responses.

The original source record is also preserved in a PostgreSQL `JSONB` column for:

* Auditing
* Debugging
* Reprocessing
* Source-change investigation
* Access to fields not yet normalized

Frontend components should consume normalized API responses rather than raw source payloads.

## Current Relationships

`forecast_snapshots.location_id` references `locations.id`. Deleting a location deletes its snapshots.

`journal_entries` deliberately references nothing, so clearing the search history leaves the journal intact.

Space-weather measurements and alerts represent global scientific conditions, so they do not reference a location.

## Migrations

| Revision | Purpose |
| --- | --- |
| `e2461684f17c` | Initial AstroCast schema |
| `0dc8d08221c3` | Adds `api_fetch_logs.normalized_count` and backfills existing successful rows |
| `3b8555bec648` | Creates `forecast_snapshots` and its lookup index |
| `7c4e2a91d5b3` | Creates `journal_entries` and its `observed_at` index |

## Migration Verification

Each migration must support this sequence:

```text
Empty database
→ upgrade to head
→ downgrade to base
→ upgrade to head
```

After the final upgrade:

```cmd
python -m alembic check
```

should report:

```text
No new upgrade operations detected.
```
