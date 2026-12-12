"""
Request and response contracts for the observation journal.

An entry records how the sky actually looked to an observer, as a score
from 0 to 100 or as one of AstroCast's own five ratings, so the two can
be compared band for band.

Local times are plain strings with no offset, in the same form as
forecast hours, for example "2026-12-11T22:30". observed_at is the same
moment in UTC.
"""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from schemas.observe import (
    CITY_MAX_LENGTH,
    CITY_MIN_LENGTH,
    ForecastConditions,
    ForecastLocation,
    StargazingRating,
)


LimitTag = Literal[
    "clouds",
    "moon",
    "haze",
    "light_pollution",
    "wind",
    "dew_or_fog",
]

ComparisonSource = Literal[
    "forecast",
    "rescored",
]


class JournalEntryCreate(BaseModel):
    """
    A new observation.

    Give either score or rating, not both. A score is turned into a
    rating with the same bands AstroCast uses.
    """

    city: str = Field(
        min_length=CITY_MIN_LENGTH,
        max_length=CITY_MAX_LENGTH,
        description=(
            "Where you observed. The first geocoding "
            "match is used, as for /forecast."
        ),
    )

    observed_at: str = Field(
        max_length=32,
        description=(
            "When you observed, as a local date and time "
            "at that place with no offset, for example "
            "2026-12-11T22:30."
        ),
    )

    score: int | None = Field(
        default=None,
        ge=0,
        le=100,
        description=(
            "How good the sky was, from 0 to 100."
        ),
    )

    rating: StargazingRating | None = Field(
        default=None,
        description=(
            "How good the sky was, as a rating, when "
            "no score is given."
        ),
    )

    limits: list[LimitTag] = Field(
        default_factory=list,
        max_length=6,
        description=(
            "What limited the view, if anything."
        ),
    )


class JournalComparison(BaseModel):
    """
    What AstroCast said about the observed hour, and how far it was
    from what the observer saw.

    rating_steps is the observer's rating minus AstroCast's, counted in
    rating bands, so a negative number means AstroCast was too
    optimistic. score_difference is the observer's score minus
    AstroCast's, and is null when the observer gave a rating instead of
    a number.
    """

    score: int = Field(
        ge=0,
        le=100,
    )

    rating: StargazingRating

    retrieved_at: datetime

    conditions: ForecastConditions | None

    rating_steps: int

    score_difference: int | None


class JournalEntry(BaseModel):
    """
    One observation beside AstroCast's two numbers for it.

    forecast is the latest forecast saved before the observation that
    covered the observed hour, or null when no search covered it.
    rescored is the same rules applied to the weather data fetched when
    the entry was saved, which tests the rules without the forecast's
    own error.
    """

    id: int

    place: ForecastLocation

    observed_at: datetime

    observed_local_time: str

    observed_hour: str

    score: int | None = Field(
        ge=0,
        le=100,
    )

    rating: StargazingRating

    limits: list[LimitTag]

    forecast: JournalComparison | None

    rescored: JournalComparison | None

    scoring_version: str

    created_at: datetime


class JournalEntryListResponse(BaseModel):
    """
    One page of entries, latest observation first.

    There are no user accounts, so the journal is shared by everyone
    using this backend.
    """

    total: int = Field(
        ge=0,
    )

    count: int = Field(
        ge=0,
    )

    entries: list[JournalEntry]


class LimitCount(BaseModel):
    """
    How often observers named one limit.
    """

    limit: LimitTag

    count: int = Field(
        ge=1,
    )


class JournalComparisonAccuracy(BaseModel):
    """
    How one of AstroCast's two numbers compared with observers.

    within_one_rating includes the exact matches. The averages use only
    the entries where the observer gave a score, and are null when none
    did. A positive mean_difference means observers saw a better sky
    than AstroCast said.
    """

    source: ComparisonSource

    compared: int = Field(
        ge=0,
    )

    same_rating: int = Field(
        ge=0,
    )

    within_one_rating: int = Field(
        ge=0,
    )

    too_optimistic: int = Field(
        ge=0,
    )

    too_pessimistic: int = Field(
        ge=0,
    )

    scored: int = Field(
        ge=0,
    )

    mean_difference: float | None

    mean_absolute_difference: float | None

    optimistic_limits: list[LimitCount]


class JournalAccuracyResponse(BaseModel):
    """
    AstroCast's accuracy against the journal, for the current scoring
    rules only. Entries scored under earlier rules are left out.
    """

    scoring_version: str

    entries: int = Field(
        ge=0,
    )

    comparisons: list[JournalComparisonAccuracy]


class JournalDeleteResponse(BaseModel):
    """
    The entry that was deleted.
    """

    deleted_id: int
