"""
The observation journal.

Observers record how the sky actually looked at a place and time. Each
entry is saved beside two numbers AstroCast gave for the same hour, so
the journal measures AstroCast's accuracy:

- forecast: the latest forecast saved to the search history before the
  observation that covered the observed hour. This is what someone
  could have read in advance, so it tests the product as people use it.
- rescored: the same scoring rules applied to the latest Open-Meteo
  data for that hour, fetched when the entry is saved. This leaves the
  weather forecast's own error out, so it tests the rules alone.

Both are frozen on the entry when it is saved. There are no user
accounts: the journal is shared by everyone using this backend.
"""

import logging
from collections import Counter
from datetime import datetime, timedelta, timezone
from statistics import fmean
from typing import Any, get_args
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import HTTPException
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from models.journal_entry import JournalEntry as JournalEntryRecord
from repositories.forecast_snapshot_repository import (
    list_snapshots_retrieved_before,
)
from repositories.journal_repository import (
    add_entry,
    count_entries,
    delete_entry,
    get_entry,
    list_entries,
    list_entries_for_version,
)
from repositories.location_repository import (
    get_location_id_by_coordinates,
    to_coordinate,
)
from schemas.journal import (
    ComparisonSource,
    JournalAccuracyResponse,
    JournalComparison,
    JournalComparisonAccuracy,
    JournalDeleteResponse,
    JournalEntry,
    JournalEntryCreate,
    JournalEntryListResponse,
    LimitCount,
    LimitTag,
)
from schemas.observe import (
    ForecastConditions,
    ForecastLocation,
    StargazingRating,
)
from services.scoring_service import (
    SCORING_VERSION,
    calculate_stargazing_score,
    get_rating,
)
from services.weather_service import (
    extract_conditions,
    geocode_city,
    get_weather_for_location,
)


logger = logging.getLogger(__name__)


LOCAL_TIME_FORMAT = "%Y-%m-%dT%H:%M"

HOUR_FORMAT = "%Y-%m-%dT%H:00"

# A clock a few minutes fast, or an entry saved right as the session
# starts, should not be refused.
FUTURE_TOLERANCE = timedelta(minutes=15)

# Older observations are refused: Open-Meteo's past data is only
# fetched this far back, and a typo in the year would otherwise go
# unnoticed.
MAX_OBSERVATION_AGE_DAYS = 30

MAX_OBSERVATION_AGE = timedelta(
    days=MAX_OBSERVATION_AGE_DAYS,
)

# How many earlier forecasts of the place are searched for one that
# covered the observed hour.
SNAPSHOT_SEARCH_LIMIT = 50

# Worst to best, so a difference in position is a difference in bands.
RATING_ORDER: tuple[StargazingRating, ...] = (
    "Bad",
    "Poor",
    "Okay",
    "Good",
    "Excellent",
)

LIMIT_ORDER: tuple[LimitTag, ...] = get_args(
    LimitTag
)

CONDITION_KEYS = tuple(
    ForecastConditions.model_fields
)

JOURNAL_UNAVAILABLE_MESSAGE = (
    "The observation journal is unavailable because "
    "the database could not be reached."
)

ENTRY_NOT_FOUND_MESSAGE = (
    "No journal entry has this id."
)

SCORE_AND_RATING_MESSAGE = (
    "Give either a score from 0 to 100 or a rating, "
    "not both."
)

SCORE_OR_RATING_MISSING_MESSAGE = (
    "Give a score from 0 to 100 or a rating."
)

INVALID_TIME_MESSAGE = (
    "Observed at must be a local date and time, "
    "such as 2026-12-11T22:30."
)

FUTURE_TIME_MESSAGE = (
    "That time has not happened yet in {place}. "
    "Enter the local time where you observed."
)

TOO_OLD_MESSAGE = (
    "Entries can be at most "
    f"{MAX_OBSERVATION_AGE_DAYS} days old."
)


# ---------------------------------------------------------------
# Time handling
# ---------------------------------------------------------------

def parse_local_time(
    value: str,
) -> datetime:
    """
    Read "YYYY-MM-DDTHH:MM" as a naive local time.
    """

    try:
        return datetime.strptime(
            value.strip(),
            LOCAL_TIME_FORMAT,
        )

    except ValueError as error:
        raise HTTPException(
            status_code=422,
            detail=INVALID_TIME_MESSAGE,
        ) from error


def resolve_zone(
    timezone_name: str | None,
) -> ZoneInfo:
    """
    The place's time zone, or UTC if geocoding gave none or one this
    system does not know.
    """

    if not timezone_name:
        return ZoneInfo("UTC")

    try:
        return ZoneInfo(timezone_name)

    except ZoneInfoNotFoundError:
        logger.warning(
            "Unknown time zone %s, treating it as UTC",
            timezone_name,
        )

        return ZoneInfo("UTC")


def to_utc(
    local_time: datetime,
    zone: ZoneInfo,
) -> datetime:
    """
    Convert a local time at a place to UTC.

    A time that a daylight-saving change skips or repeats is read as
    its first occurrence, which is what fold=0 means.
    """

    return local_time.replace(
        tzinfo=zone,
        fold=0,
    ).astimezone(
        timezone.utc
    )


def nearest_hour(
    local_time: datetime,
) -> str:
    """
    The nearest whole hour, as forecast hours are written.

    22:29 becomes 22:00 and 22:30 becomes 23:00, crossing midnight
    when it has to.
    """

    rounded = local_time.replace(
        minute=0,
        second=0,
        microsecond=0,
    )

    if local_time.minute >= 30:
        rounded += timedelta(hours=1)

    return rounded.strftime(
        HOUR_FORMAT
    )


def check_observation_time(
    observed_at: datetime,
    now: datetime,
    place_name: str,
) -> None:
    """
    Refuse a time in the future or more than 30 days ago.
    """

    if observed_at > now + FUTURE_TOLERANCE:
        raise HTTPException(
            status_code=422,
            detail=FUTURE_TIME_MESSAGE.format(
                place=place_name,
            ),
        )

    if observed_at < now - MAX_OBSERVATION_AGE:
        raise HTTPException(
            status_code=422,
            detail=TOO_OLD_MESSAGE,
        )


def days_since(
    local_time: datetime,
    now: datetime,
    zone: ZoneInfo,
) -> int:
    """
    Whole local days between the observation and today at the place.

    This is how many past days Open-Meteo must return for the observed
    hour to be in its data.
    """

    today = now.astimezone(
        zone
    ).date()

    days = (
        today
        - local_time.date()
    ).days

    return max(
        0,
        min(
            days,
            MAX_OBSERVATION_AGE_DAYS,
        ),
    )


# ---------------------------------------------------------------
# Finding AstroCast's two numbers
# ---------------------------------------------------------------

def pick_conditions(
    values: dict[str, Any],
) -> dict[str, Any]:
    """
    The weather readings from one scored hour, without its time, score,
    or rating.
    """

    return {
        key: values.get(key)
        for key in CONDITION_KEYS
    }


def find_hour(
    response: dict[str, Any],
    hour: str,
) -> dict[str, Any] | None:
    """
    The scored hour with this time in a saved forecast, if it has one.
    """

    for item in response.get("hourly") or []:
        if item.get("time") == hour:
            return item

    return None


def find_forecast_comparison(
    db: Session,
    place: dict[str, Any],
    observed_at: datetime,
    hour: str,
) -> dict[str, Any]:
    """
    The latest forecast saved before the observation that covered the
    observed hour, as the entry's forecast_* columns.

    Every column is None when the place was never searched or no saved
    forecast reached that hour.
    """

    empty = {
        "forecast_score": None,
        "forecast_rating": None,
        "forecast_retrieved_at": None,
        "forecast_conditions": None,
    }

    location_id = get_location_id_by_coordinates(
        db=db,
        latitude=place["latitude"],
        longitude=place["longitude"],
    )

    if location_id is None:
        return empty

    snapshots = list_snapshots_retrieved_before(
        db=db,
        location_id=location_id,
        before=observed_at,
        limit=SNAPSHOT_SEARCH_LIMIT,
    )

    for snapshot in snapshots:
        item = find_hour(
            snapshot.response,
            hour,
        )

        if item is None:
            continue

        return {
            "forecast_score": item["score"],
            "forecast_rating": item["rating"],
            "forecast_retrieved_at": snapshot.retrieved_at,
            "forecast_conditions": pick_conditions(
                item
            ),
        }

    return empty


def find_rescored_comparison(
    place: dict[str, Any],
    hour: str,
    past_days: int,
) -> dict[str, Any]:
    """
    AstroCast's score for the latest weather data for the observed
    hour, as the entry's weather_* columns.

    Raises the weather service's 502 if Open-Meteo cannot be reached.
    Every column is None if the data does not include the hour.
    """

    raw_weather = get_weather_for_location(
        latitude=place["latitude"],
        longitude=place["longitude"],
        timezone=place.get("timezone"),
        past_days=past_days,
    )

    hourly = raw_weather.get("hourly", {})
    times = hourly.get("time") or []

    if hour not in times:
        return {
            "weather_score": None,
            "weather_rating": None,
            "weather_conditions": None,
        }

    conditions = extract_conditions(
        hourly,
        times.index(hour),
    )

    stargazing = calculate_stargazing_score(
        conditions
    )

    return {
        "weather_score": stargazing["score"],
        "weather_rating": stargazing["rating"],
        "weather_conditions": conditions,
    }


# ---------------------------------------------------------------
# Comparing
# ---------------------------------------------------------------

def rating_steps(
    observed: StargazingRating,
    predicted: StargazingRating,
) -> int:
    """
    The observer's rating minus AstroCast's, in bands. Negative means
    AstroCast was too optimistic.
    """

    return (
        RATING_ORDER.index(observed)
        - RATING_ORDER.index(predicted)
    )


def build_comparison(
    score: int | None,
    rating: str | None,
    retrieved_at: datetime | None,
    conditions: dict[str, Any] | None,
    observed_score: int | None,
    observed_rating: StargazingRating,
) -> JournalComparison | None:
    """
    One of AstroCast's numbers beside the observation, or None when
    there was nothing to compare.
    """

    if (
        score is None
        or rating is None
        or retrieved_at is None
    ):
        return None

    return JournalComparison(
        score=score,
        rating=rating,
        retrieved_at=retrieved_at,
        conditions=(
            ForecastConditions(
                **pick_conditions(conditions)
            )
            if conditions is not None
            else None
        ),
        rating_steps=rating_steps(
            observed_rating,
            rating,
        ),
        score_difference=(
            observed_score - score
            if observed_score is not None
            else None
        ),
    )


def to_journal_entry(
    entry: JournalEntryRecord,
) -> JournalEntry:
    return JournalEntry(
        id=entry.id,
        place=ForecastLocation(
            name=entry.place_name,
            region=entry.region,
            country=entry.country,
            latitude=float(entry.latitude),
            longitude=float(entry.longitude),
            timezone=entry.timezone,
        ),
        observed_at=entry.observed_at,
        observed_local_time=entry.observed_local_time,
        observed_hour=entry.observed_hour,
        score=entry.observed_score,
        rating=entry.observed_rating,
        limits=list(entry.limits or []),
        forecast=build_comparison(
            score=entry.forecast_score,
            rating=entry.forecast_rating,
            retrieved_at=entry.forecast_retrieved_at,
            conditions=entry.forecast_conditions,
            observed_score=entry.observed_score,
            observed_rating=entry.observed_rating,
        ),
        # The weather data was fetched as the entry was saved.
        rescored=build_comparison(
            score=entry.weather_score,
            rating=entry.weather_rating,
            retrieved_at=entry.created_at,
            conditions=entry.weather_conditions,
            observed_score=entry.observed_score,
            observed_rating=entry.observed_rating,
        ),
        scoring_version=entry.scoring_version,
        created_at=entry.created_at,
    )


# ---------------------------------------------------------------
# Saving an entry
# ---------------------------------------------------------------

def resolve_observed_rating(
    score: int | None,
    rating: StargazingRating | None,
) -> StargazingRating:
    """
    The observer's rating: the one they chose, or the band their score
    falls in. Exactly one of the two must be given.
    """

    if score is not None and rating is not None:
        raise HTTPException(
            status_code=422,
            detail=SCORE_AND_RATING_MESSAGE,
        )

    if score is not None:
        return get_rating(score)

    if rating is not None:
        return rating

    raise HTTPException(
        status_code=422,
        detail=SCORE_OR_RATING_MISSING_MESSAGE,
    )


def unique_limits(
    limits: list[LimitTag],
) -> list[LimitTag]:
    """
    The limits in their standard order, each once.
    """

    return [
        limit
        for limit in LIMIT_ORDER
        if limit in limits
    ]


def rollback_quietly(
    db: Session,
) -> None:
    try:
        db.rollback()

    except SQLAlchemyError:
        logger.warning(
            "Rolling back the journal session also failed",
        )


def create_journal_entry(
    db: Session,
    request: JournalEntryCreate,
    now: datetime | None = None,
) -> JournalEntry:
    """
    Save an observation with AstroCast's two numbers for its hour.

    Checks that need no network run first. Open-Meteo is called before
    the database is touched, so no transaction waits on it. Nothing is
    saved if any step fails.
    """

    current_time = now or datetime.now(timezone.utc)

    # -----------------------------------------------------------
    # The observation itself
    # -----------------------------------------------------------

    observed_rating = resolve_observed_rating(
        request.score,
        request.rating,
    )

    local_time = parse_local_time(
        request.observed_at
    )

    place = geocode_city(
        request.city
    )

    zone = resolve_zone(
        place.get("timezone")
    )

    observed_at = to_utc(
        local_time,
        zone,
    )

    check_observation_time(
        observed_at,
        current_time,
        place["name"],
    )

    hour = nearest_hour(
        local_time
    )

    # -----------------------------------------------------------
    # AstroCast's score for the latest weather data
    # -----------------------------------------------------------

    rescored = find_rescored_comparison(
        place,
        hour,
        past_days=days_since(
            local_time,
            current_time,
            zone,
        ),
    )

    # -----------------------------------------------------------
    # AstroCast's earlier forecast, then the save
    # -----------------------------------------------------------

    try:
        forecast = find_forecast_comparison(
            db,
            place,
            observed_at,
            hour,
        )

        entry = add_entry(
            db=db,
            values={
                "place_name": place["name"],
                "region": place.get("region"),
                "country": place.get("country"),
                "latitude": to_coordinate(
                    place["latitude"]
                ),
                "longitude": to_coordinate(
                    place["longitude"]
                ),
                "timezone": place.get("timezone"),
                "observed_at": observed_at,
                "observed_local_time": local_time.strftime(
                    LOCAL_TIME_FORMAT
                ),
                "observed_hour": hour,
                "observed_score": request.score,
                "observed_rating": observed_rating,
                "limits": unique_limits(
                    request.limits
                ),
                **forecast,
                **rescored,
                "scoring_version": SCORING_VERSION,
            },
        )

        db.commit()

        # Loads created_at, which the database sets.
        db.refresh(entry)

    except SQLAlchemyError as error:
        logger.warning(
            "Could not save a journal entry",
            exc_info=True,
        )

        rollback_quietly(db)

        raise HTTPException(
            status_code=503,
            detail=JOURNAL_UNAVAILABLE_MESSAGE,
        ) from error

    return to_journal_entry(entry)


# ---------------------------------------------------------------
# Reading and deleting
# ---------------------------------------------------------------

def list_journal_entries(
    db: Session,
    limit: int,
    offset: int,
) -> JournalEntryListResponse:
    """
    One page of entries, latest observation first, with the total.
    """

    try:
        total = count_entries(db)

        entries = list_entries(
            db=db,
            limit=limit,
            offset=offset,
        )

    except SQLAlchemyError as error:
        logger.warning(
            "Could not read the journal",
            exc_info=True,
        )

        raise HTTPException(
            status_code=503,
            detail=JOURNAL_UNAVAILABLE_MESSAGE,
        ) from error

    return JournalEntryListResponse(
        total=total,
        count=len(entries),
        entries=[
            to_journal_entry(entry)
            for entry in entries
        ],
    )


def delete_journal_entry(
    db: Session,
    entry_id: int,
) -> JournalDeleteResponse:
    """
    Delete one entry. It cannot be undone.
    """

    try:
        entry = get_entry(
            db=db,
            entry_id=entry_id,
        )

        if entry is not None:
            delete_entry(
                db=db,
                entry=entry,
            )

            db.commit()

    except SQLAlchemyError as error:
        logger.warning(
            "Could not delete a journal entry",
            exc_info=True,
        )

        rollback_quietly(db)

        raise HTTPException(
            status_code=503,
            detail=JOURNAL_UNAVAILABLE_MESSAGE,
        ) from error

    if entry is None:
        raise HTTPException(
            status_code=404,
            detail=ENTRY_NOT_FOUND_MESSAGE,
        )

    return JournalDeleteResponse(
        deleted_id=entry_id,
    )


# ---------------------------------------------------------------
# Accuracy
# ---------------------------------------------------------------

def count_optimistic_limits(
    pairs: list[tuple[JournalComparison, list[LimitTag]]],
) -> list[LimitCount]:
    """
    The limits observers named when AstroCast was too optimistic, most
    often named first.
    """

    counts = Counter(
        limit
        for comparison, limits in pairs
        if comparison.rating_steps < 0
        for limit in limits
    )

    ordered = sorted(
        counts.items(),
        key=lambda item: (
            -item[1],
            LIMIT_ORDER.index(item[0]),
        ),
    )

    return [
        LimitCount(
            limit=limit,
            count=count,
        )
        for limit, count in ordered
    ]


def summarize_comparisons(
    source: ComparisonSource,
    pairs: list[tuple[JournalComparison, list[LimitTag]]],
) -> JournalComparisonAccuracy:
    """
    How one of AstroCast's numbers compared with observers across every
    entry that has it.
    """

    steps = [
        comparison.rating_steps
        for comparison, _ in pairs
    ]

    differences = [
        comparison.score_difference
        for comparison, _ in pairs
        if comparison.score_difference is not None
    ]

    return JournalComparisonAccuracy(
        source=source,
        compared=len(pairs),
        same_rating=sum(
            1
            for step in steps
            if step == 0
        ),
        within_one_rating=sum(
            1
            for step in steps
            if abs(step) <= 1
        ),
        too_optimistic=sum(
            1
            for step in steps
            if step < 0
        ),
        too_pessimistic=sum(
            1
            for step in steps
            if step > 0
        ),
        scored=len(differences),
        mean_difference=(
            round(
                fmean(differences),
                1,
            )
            if differences
            else None
        ),
        mean_absolute_difference=(
            round(
                fmean(
                    abs(difference)
                    for difference in differences
                ),
                1,
            )
            if differences
            else None
        ),
        optimistic_limits=count_optimistic_limits(
            pairs
        ),
    )


def summarize_accuracy(
    entries: list[JournalEntry],
) -> JournalAccuracyResponse:
    """
    Both comparisons across a set of entries.
    """

    forecast_pairs = [
        (
            entry.forecast,
            entry.limits,
        )
        for entry in entries
        if entry.forecast is not None
    ]

    rescored_pairs = [
        (
            entry.rescored,
            entry.limits,
        )
        for entry in entries
        if entry.rescored is not None
    ]

    return JournalAccuracyResponse(
        scoring_version=SCORING_VERSION,
        entries=len(entries),
        comparisons=[
            summarize_comparisons(
                "forecast",
                forecast_pairs,
            ),
            summarize_comparisons(
                "rescored",
                rescored_pairs,
            ),
        ],
    )


def get_journal_accuracy(
    db: Session,
) -> JournalAccuracyResponse:
    """
    AstroCast's accuracy against every entry scored with the current
    rules.
    """

    try:
        records = list_entries_for_version(
            db=db,
            scoring_version=SCORING_VERSION,
        )

    except SQLAlchemyError as error:
        logger.warning(
            "Could not read the journal for accuracy",
            exc_info=True,
        )

        raise HTTPException(
            status_code=503,
            detail=JOURNAL_UNAVAILABLE_MESSAGE,
        ) from error

    return summarize_accuracy(
        [
            to_journal_entry(record)
            for record in records
        ]
    )
