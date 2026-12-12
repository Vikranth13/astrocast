from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Index,
    Integer,
    Numeric,
    String,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from models.base import Base, TimestampMixin


RATING_VALUES_SQL = (
    "'Excellent', 'Good', 'Okay', 'Poor', 'Bad'"
)


class JournalEntry(TimestampMixin, Base):
    """
    One observer's record of how the sky actually looked, beside what
    AstroCast said about the same place and hour.

    The place is copied onto the entry rather than referenced in
    locations, because clearing the search history deletes every
    location, and an observation must outlive that.

    AstroCast's two numbers are frozen when the entry is saved:

    - forecast_*: the latest forecast saved before the observation
      that covered the observed hour. Null when no search covered it.
    - weather_*: the same scoring rules applied to the latest weather
      data for that hour, fetched when the entry was saved.

    scoring_version names the rules both numbers came from, so accuracy
    can be reported separately once the formula changes.
    """

    __tablename__ = "journal_entries"

    __table_args__ = (
        CheckConstraint(
            (
                "observed_score IS NULL "
                "OR observed_score BETWEEN 0 AND 100"
            ),
            name="observed_score_range",
        ),
        CheckConstraint(
            f"observed_rating IN ({RATING_VALUES_SQL})",
            name="observed_rating_value",
        ),
        CheckConstraint(
            (
                "forecast_score IS NULL "
                "OR forecast_score BETWEEN 0 AND 100"
            ),
            name="forecast_score_range",
        ),
        CheckConstraint(
            (
                "weather_score IS NULL "
                "OR weather_score BETWEEN 0 AND 100"
            ),
            name="weather_score_range",
        ),
        Index(
            "ix_journal_entries_observed_at",
            "observed_at",
        ),
    )

    id: Mapped[int] = mapped_column(
        primary_key=True,
    )

    # ---------------------------------------------------------------
    # The place, as geocoding matched it
    # ---------------------------------------------------------------

    place_name: Mapped[str] = mapped_column(
        String(120),
        nullable=False,
    )

    region: Mapped[str | None] = mapped_column(
        String(120),
        nullable=True,
    )

    country: Mapped[str | None] = mapped_column(
        String(120),
        nullable=True,
    )

    latitude: Mapped[Decimal] = mapped_column(
        Numeric(9, 6),
        nullable=False,
    )

    longitude: Mapped[Decimal] = mapped_column(
        Numeric(9, 6),
        nullable=False,
    )

    timezone: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )

    # ---------------------------------------------------------------
    # What the observer recorded
    # ---------------------------------------------------------------

    # The moment of the observation, in UTC.
    observed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )

    # The time as entered, local to the place, with no offset.
    observed_local_time: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
    )

    # The nearest whole hour, in the same form as forecast hours, for
    # example "2026-12-11T22:00".
    observed_hour: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
    )

    # Null when the observer gave a rating instead of a number.
    observed_score: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )

    observed_rating: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
    )

    limits: Mapped[list[str]] = mapped_column(
        ARRAY(String(20)),
        nullable=False,
        server_default=text("'{}'"),
    )

    # ---------------------------------------------------------------
    # AstroCast's forecast, made before the observation
    # ---------------------------------------------------------------

    forecast_score: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )

    forecast_rating: Mapped[str | None] = mapped_column(
        String(20),
        nullable=True,
    )

    forecast_retrieved_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    forecast_conditions: Mapped[dict[str, Any] | None] = mapped_column(
        JSONB,
        nullable=True,
    )

    # ---------------------------------------------------------------
    # AstroCast's score for the weather data fetched on saving
    # ---------------------------------------------------------------

    weather_score: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )

    weather_rating: Mapped[str | None] = mapped_column(
        String(20),
        nullable=True,
    )

    weather_conditions: Mapped[dict[str, Any] | None] = mapped_column(
        JSONB,
        nullable=True,
    )

    scoring_version: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
    )
