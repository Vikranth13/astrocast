"""
Tests for the observation journal.

Four guarantees matter here:

1. An observation is placed at the right moment: a local time at the
   place becomes the right UTC instant and the right forecast hour, and
   impossible or out-of-range times are refused before anything is
   saved.
2. AstroCast's forecast is only ever one made before the observation,
   and its rescore uses the same rules as every other score.
3. The comparison numbers have the right signs: negative means
   AstroCast was too optimistic.
4. The routes report an unknown city as 404, Open-Meteo as 502, and an
   unreachable database as 503, and save nothing when any step fails.

Repository and upstream calls are replaced with fakes, so no test needs
a database or the network. The SQL tests compile the statements instead
of running them.
"""

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy.dialects import postgresql
from sqlalchemy.exc import OperationalError

import main
from database import get_db
from repositories.forecast_snapshot_repository import (
    list_snapshots_retrieved_before,
)
from repositories.journal_repository import (
    list_entries,
    list_entries_for_version,
)
from repositories.location_repository import (
    get_location_id_by_coordinates,
)
from schemas.journal import JournalEntryCreate
from services import journal_service, weather_service
from services.journal_service import (
    FUTURE_TIME_MESSAGE,
    INVALID_TIME_MESSAGE,
    JOURNAL_UNAVAILABLE_MESSAGE,
    SCORE_AND_RATING_MESSAGE,
    SCORE_OR_RATING_MISSING_MESSAGE,
    TOO_OLD_MESSAGE,
    build_comparison,
    check_observation_time,
    count_optimistic_limits,
    create_journal_entry,
    days_since,
    find_forecast_comparison,
    find_rescored_comparison,
    nearest_hour,
    parse_local_time,
    rating_steps,
    resolve_observed_rating,
    summarize_accuracy,
    summarize_comparisons,
    to_journal_entry,
    to_utc,
    unique_limits,
)
from services.scoring_service import (
    SCORING_VERSION,
    calculate_stargazing_score,
    get_rating,
)


client = TestClient(main.app)


# Saturday 12 December 2026, 06:00 UTC: 23:00 on the 11th in Denver.
NOW = datetime(
    2026,
    12,
    12,
    6,
    0,
    tzinfo=timezone.utc,
)

DENVER = ZoneInfo("America/Denver")

PLACE = {
    "name": "Denver",
    "region": "Colorado",
    "country": "United States",
    "latitude": 39.739236,
    "longitude": -104.984862,
    "timezone": "America/Denver",
}

CONDITIONS = {
    "cloud_cover_percent": 10,
    "precipitation_probability_percent": 0,
    "temperature_f": 30,
    "wind_speed_mph": 5,
    "visibility_miles": 15,
}


def compile_sql(statement) -> str:
    return str(
        statement.compile(
            dialect=postgresql.dialect(),
        )
    )


def database_down(*args, **kwargs):
    raise OperationalError(
        "statement",
        None,
        ConnectionError("database is down"),
    )


class FakeSession:
    """
    Counts commits and rollbacks, and sets created_at on refresh as the
    database would.
    """

    def __init__(self):
        self.commits = 0
        self.rollbacks = 0

    def commit(self):
        self.commits += 1

    def rollback(self):
        self.rollbacks += 1

    def refresh(self, entry):
        if entry.created_at is None:
            entry.created_at = NOW


def make_record(
    **overrides,
) -> SimpleNamespace:
    """
    A stored entry, as the repository would return it.
    """

    values = {
        "id": 1,
        "place_name": "Denver",
        "region": "Colorado",
        "country": "United States",
        "latitude": Decimal("39.739236"),
        "longitude": Decimal("-104.984862"),
        "timezone": "America/Denver",
        "observed_at": datetime(
            2026,
            12,
            12,
            5,
            30,
            tzinfo=timezone.utc,
        ),
        "observed_local_time": "2026-12-11T22:30",
        "observed_hour": "2026-12-11T23:00",
        "observed_score": 40,
        "observed_rating": "Okay",
        "limits": ["moon"],
        "forecast_score": 90,
        "forecast_rating": "Excellent",
        "forecast_retrieved_at": datetime(
            2026,
            12,
            11,
            20,
            0,
            tzinfo=timezone.utc,
        ),
        "forecast_conditions": CONDITIONS,
        "weather_score": 45,
        "weather_rating": "Okay",
        "weather_conditions": CONDITIONS,
        "scoring_version": SCORING_VERSION,
        "created_at": NOW,
    }

    values.update(overrides)

    return SimpleNamespace(**values)


def hourly_item(
    time: str,
    score: int,
) -> dict:
    return {
        "time": time,
        **CONDITIONS,
        "score": score,
        "rating": get_rating(score),
    }


def make_snapshot(
    retrieved_at: datetime,
    hours: list[dict],
) -> SimpleNamespace:
    return SimpleNamespace(
        retrieved_at=retrieved_at,
        response={
            "hourly": hours,
        },
    )


def raw_weather(
    times: list[str],
) -> dict:
    """
    Open-Meteo's hourly arrays, every hour clear and calm.
    """

    count = len(times)

    return {
        "hourly": {
            "time": times,
            "cloud_cover": [10] * count,
            "precipitation_probability": [0] * count,
            "temperature_2m": [30] * count,
            "wind_speed_10m": [5] * count,
            "visibility": [24140] * count,
        },
    }


# ---------------------------------------------------------------
# Placing the observation in time
# ---------------------------------------------------------------

def test_a_local_time_becomes_the_utc_moment_at_that_place():
    assert to_utc(
        datetime(2026, 12, 11, 22, 30),
        DENVER,
    ) == datetime(
        2026,
        12,
        12,
        5,
        30,
        tzinfo=timezone.utc,
    )


@pytest.mark.parametrize(
    "local_time, expected_utc",
    [
        # 02:30 does not exist when clocks go forward.
        (
            datetime(2026, 3, 8, 2, 30),
            datetime(2026, 3, 8, 7, 30, tzinfo=timezone.utc),
        ),
        # 01:30 happens twice when clocks go back; the first counts.
        (
            datetime(2026, 11, 1, 1, 30),
            datetime(2026, 11, 1, 5, 30, tzinfo=timezone.utc),
        ),
    ],
)
def test_a_daylight_saving_change_uses_the_first_reading(
    local_time,
    expected_utc,
):
    assert to_utc(
        local_time,
        ZoneInfo("America/New_York"),
    ) == expected_utc


@pytest.mark.parametrize(
    "local_time, expected",
    [
        (datetime(2026, 12, 11, 22, 0), "2026-12-11T22:00"),
        (datetime(2026, 12, 11, 22, 29), "2026-12-11T22:00"),
        (datetime(2026, 12, 11, 22, 30), "2026-12-11T23:00"),
        (datetime(2026, 12, 11, 23, 45), "2026-12-12T00:00"),
    ],
)
def test_the_observation_is_compared_at_the_nearest_hour(
    local_time,
    expected,
):
    assert nearest_hour(local_time) == expected


@pytest.mark.parametrize(
    "value",
    [
        "tonight",
        "2026-02-30T22:00",
        "2026-12-11 22:30",
        "2026-12-11T22:30+01:00",
    ],
)
def test_an_unreadable_time_is_refused(value):
    with pytest.raises(HTTPException) as error:
        parse_local_time(value)

    assert error.value.status_code == 422
    assert error.value.detail == INVALID_TIME_MESSAGE


def test_a_time_in_the_future_is_refused_and_names_the_place():
    with pytest.raises(HTTPException) as error:
        check_observation_time(
            NOW + timedelta(minutes=16),
            NOW,
            "Denver",
        )

    assert error.value.status_code == 422
    assert error.value.detail == FUTURE_TIME_MESSAGE.format(
        place="Denver",
    )


def test_a_clock_a_few_minutes_fast_is_tolerated():
    check_observation_time(
        NOW + timedelta(minutes=15),
        NOW,
        "Denver",
    )


def test_an_observation_over_thirty_days_old_is_refused():
    check_observation_time(
        NOW - timedelta(days=30),
        NOW,
        "Denver",
    )

    with pytest.raises(HTTPException) as error:
        check_observation_time(
            NOW - timedelta(days=30, minutes=1),
            NOW,
            "Denver",
        )

    assert error.value.status_code == 422
    assert error.value.detail == TOO_OLD_MESSAGE


@pytest.mark.parametrize(
    "local_time, expected",
    [
        # Still the 11th in Denver at NOW.
        (datetime(2026, 12, 11, 22, 30), 0),
        (datetime(2026, 12, 10, 22, 30), 1),
        (datetime(2026, 11, 20, 22, 30), 21),
        # Just past midnight tomorrow, inside the future tolerance.
        (datetime(2026, 12, 12, 0, 5), 0),
    ],
)
def test_past_days_counts_local_days_at_the_place(
    local_time,
    expected,
):
    assert days_since(
        local_time,
        NOW,
        DENVER,
    ) == expected


# ---------------------------------------------------------------
# The observer's own rating
# ---------------------------------------------------------------

@pytest.mark.parametrize(
    "score",
    [0, 19, 20, 39, 40, 59, 60, 79, 80, 100],
)
def test_a_score_gets_the_same_rating_as_astrocasts_scores(score):
    assert resolve_observed_rating(
        score,
        None,
    ) == get_rating(score)


def test_a_rating_alone_is_kept():
    assert resolve_observed_rating(
        None,
        "Poor",
    ) == "Poor"


@pytest.mark.parametrize(
    "score, rating, message",
    [
        (70, "Good", SCORE_AND_RATING_MESSAGE),
        (None, None, SCORE_OR_RATING_MISSING_MESSAGE),
    ],
)
def test_exactly_one_of_score_and_rating_is_required(
    score,
    rating,
    message,
):
    with pytest.raises(HTTPException) as error:
        resolve_observed_rating(
            score,
            rating,
        )

    assert error.value.status_code == 422
    assert error.value.detail == message


def test_limits_are_kept_once_in_their_standard_order():
    assert unique_limits(
        ["wind", "moon", "wind", "clouds"]
    ) == [
        "clouds",
        "moon",
        "wind",
    ]


# ---------------------------------------------------------------
# AstroCast's forecast, made before the observation
# ---------------------------------------------------------------

def test_a_place_never_searched_has_no_forecast(monkeypatch):
    monkeypatch.setattr(
        journal_service,
        "get_location_id_by_coordinates",
        lambda **kwargs: None,
    )

    def unexpected(**kwargs):
        raise AssertionError("snapshots were read")

    monkeypatch.setattr(
        journal_service,
        "list_snapshots_retrieved_before",
        unexpected,
    )

    forecast = find_forecast_comparison(
        db=None,
        place=PLACE,
        observed_at=NOW,
        hour="2026-12-11T23:00",
    )

    assert set(forecast.values()) == {None}


def test_the_newest_earlier_forecast_covering_the_hour_is_used(
    monkeypatch,
):
    observed_at = datetime(
        2026,
        12,
        12,
        5,
        30,
        tzinfo=timezone.utc,
    )

    requested = {}

    newest_without_the_hour = make_snapshot(
        datetime(2026, 12, 12, 5, 0, tzinfo=timezone.utc),
        [hourly_item("2026-12-12T18:00", 20)],
    )

    newer_with_the_hour = make_snapshot(
        datetime(2026, 12, 12, 1, 0, tzinfo=timezone.utc),
        [hourly_item("2026-12-11T23:00", 72)],
    )

    older_with_the_hour = make_snapshot(
        datetime(2026, 12, 11, 18, 0, tzinfo=timezone.utc),
        [hourly_item("2026-12-11T23:00", 95)],
    )

    def fake_snapshots(**kwargs):
        requested.update(kwargs)

        return [
            newest_without_the_hour,
            newer_with_the_hour,
            older_with_the_hour,
        ]

    monkeypatch.setattr(
        journal_service,
        "get_location_id_by_coordinates",
        lambda **kwargs: 7,
    )

    monkeypatch.setattr(
        journal_service,
        "list_snapshots_retrieved_before",
        fake_snapshots,
    )

    forecast = find_forecast_comparison(
        db=None,
        place=PLACE,
        observed_at=observed_at,
        hour="2026-12-11T23:00",
    )

    # Only forecasts fetched before the observation are asked for.
    assert requested["location_id"] == 7
    assert requested["before"] == observed_at

    assert forecast == {
        "forecast_score": 72,
        "forecast_rating": "Good",
        "forecast_retrieved_at": newer_with_the_hour.retrieved_at,
        "forecast_conditions": CONDITIONS,
    }


def test_no_forecast_when_no_saved_night_reached_the_hour(
    monkeypatch,
):
    monkeypatch.setattr(
        journal_service,
        "get_location_id_by_coordinates",
        lambda **kwargs: 7,
    )

    monkeypatch.setattr(
        journal_service,
        "list_snapshots_retrieved_before",
        lambda **kwargs: [
            make_snapshot(
                NOW - timedelta(hours=8),
                [hourly_item("2026-12-11T18:00", 80)],
            ),
        ],
    )

    forecast = find_forecast_comparison(
        db=None,
        place=PLACE,
        observed_at=NOW,
        hour="2026-12-11T05:00",
    )

    assert set(forecast.values()) == {None}


def test_earlier_forecasts_are_only_those_fetched_before_the_moment():
    sql = compile_sql(
        capture_statement(
            list_snapshots_retrieved_before,
            location_id=7,
            before=NOW,
            limit=50,
        )
    )

    assert "forecast_snapshots.retrieved_at < " in sql
    assert "ORDER BY forecast_snapshots.retrieved_at DESC" in sql
    assert "LIMIT" in sql


# ---------------------------------------------------------------
# AstroCast's rescore of the latest weather data
# ---------------------------------------------------------------

def test_the_rescore_uses_the_same_rules_and_asks_for_past_days(
    monkeypatch,
):
    requested = {}

    def fake_weather(**kwargs):
        requested.update(kwargs)

        return raw_weather(
            [
                "2026-12-10T22:00",
                "2026-12-10T23:00",
            ]
        )

    monkeypatch.setattr(
        journal_service,
        "get_weather_for_location",
        fake_weather,
    )

    rescored = find_rescored_comparison(
        PLACE,
        "2026-12-10T23:00",
        past_days=1,
    )

    expected_conditions = weather_service.extract_conditions(
        raw_weather(["2026-12-10T23:00"])["hourly"],
        0,
    )

    expected = calculate_stargazing_score(
        expected_conditions
    )

    assert requested["past_days"] == 1
    assert requested["timezone"] == "America/Denver"

    assert rescored == {
        "weather_score": expected["score"],
        "weather_rating": expected["rating"],
        "weather_conditions": expected_conditions,
    }


def test_no_rescore_when_the_data_lacks_the_hour(monkeypatch):
    monkeypatch.setattr(
        journal_service,
        "get_weather_for_location",
        lambda **kwargs: raw_weather(["2026-12-11T00:00"]),
    )

    rescored = find_rescored_comparison(
        PLACE,
        "2026-12-11T23:00",
        past_days=0,
    )

    assert set(rescored.values()) == {None}


def capture_weather_params(monkeypatch) -> dict:
    """
    Replace requests.get in the weather service, recording the query
    parameters Open-Meteo would receive.
    """

    captured = {}

    class FakeResponse:
        def raise_for_status(self):
            pass

        def json(self):
            return raw_weather([])

    def fake_get(url, params, timeout):
        captured.update(params)

        return FakeResponse()

    monkeypatch.setattr(
        weather_service.requests,
        "get",
        fake_get,
    )

    return captured


def test_the_forecast_request_does_not_ask_for_past_days(monkeypatch):
    captured = capture_weather_params(monkeypatch)

    weather_service.get_weather_for_location(
        latitude=39.74,
        longitude=-104.98,
        timezone="America/Denver",
    )

    assert "past_days" not in captured
    assert captured["forecast_days"] == 2


def test_past_days_is_sent_when_asked_for(monkeypatch):
    captured = capture_weather_params(monkeypatch)

    weather_service.get_weather_for_location(
        latitude=39.74,
        longitude=-104.98,
        timezone="America/Denver",
        past_days=3,
    )

    assert captured["past_days"] == 3


# ---------------------------------------------------------------
# Comparing
# ---------------------------------------------------------------

@pytest.mark.parametrize(
    "observed, predicted, expected",
    [
        ("Good", "Good", 0),
        ("Okay", "Excellent", -2),
        ("Excellent", "Poor", 3),
        ("Bad", "Excellent", -4),
    ],
)
def test_negative_steps_mean_astrocast_was_too_optimistic(
    observed,
    predicted,
    expected,
):
    assert rating_steps(
        observed,
        predicted,
    ) == expected


def test_a_comparison_needs_a_score_and_a_moment():
    assert build_comparison(
        score=None,
        rating=None,
        retrieved_at=None,
        conditions=None,
        observed_score=50,
        observed_rating="Okay",
    ) is None


def test_the_score_difference_is_the_observer_minus_astrocast():
    comparison = build_comparison(
        score=90,
        rating="Excellent",
        retrieved_at=NOW,
        conditions=CONDITIONS,
        observed_score=40,
        observed_rating="Okay",
    )

    assert comparison.score_difference == -50
    assert comparison.rating_steps == -2
    assert comparison.conditions.cloud_cover_percent == 10


def test_a_rating_alone_has_no_score_difference():
    comparison = build_comparison(
        score=90,
        rating="Excellent",
        retrieved_at=NOW,
        conditions=None,
        observed_score=None,
        observed_rating="Excellent",
    )

    assert comparison.score_difference is None
    assert comparison.rating_steps == 0
    assert comparison.conditions is None


def test_a_stored_entry_reads_back_with_both_comparisons():
    entry = to_journal_entry(
        make_record()
    )

    assert entry.place.name == "Denver"
    assert entry.place.latitude == 39.739236
    assert entry.score == 40
    assert entry.rating == "Okay"
    assert entry.limits == ["moon"]

    assert entry.forecast.score == 90
    assert entry.forecast.rating_steps == -2

    # The rescore was fetched as the entry was saved.
    assert entry.rescored.retrieved_at == NOW
    assert entry.rescored.score_difference == -5


def test_an_entry_without_a_forecast_reads_back_as_null():
    entry = to_journal_entry(
        make_record(
            forecast_score=None,
            forecast_rating=None,
            forecast_retrieved_at=None,
            forecast_conditions=None,
        )
    )

    assert entry.forecast is None
    assert entry.rescored is not None


# ---------------------------------------------------------------
# Accuracy
# ---------------------------------------------------------------

def comparison_pair(
    observed_score: int | None,
    observed_rating: str,
    predicted_score: int,
    limits: list[str],
):
    return (
        build_comparison(
            score=predicted_score,
            rating=get_rating(predicted_score),
            retrieved_at=NOW,
            conditions=None,
            observed_score=observed_score,
            observed_rating=observed_rating,
        ),
        limits,
    )


def test_accuracy_counts_matches_misses_and_their_direction():
    summary = summarize_comparisons(
        "rescored",
        [
            # Exact match, AstroCast 5 points low.
            comparison_pair(85, "Excellent", 80, []),
            # One band too optimistic, 22 points high.
            comparison_pair(48, "Okay", 70, ["moon"]),
            # Two bands too optimistic, rating only.
            comparison_pair(None, "Poor", 90, ["moon", "haze"]),
            # One band too pessimistic, 15 points low.
            comparison_pair(65, "Good", 50, ["clouds"]),
        ],
    )

    assert summary.compared == 4
    assert summary.same_rating == 1
    assert summary.within_one_rating == 3
    assert summary.too_optimistic == 2
    assert summary.too_pessimistic == 1

    # Only the three entries with a number are averaged.
    assert summary.scored == 3
    assert summary.mean_difference == round((5 - 22 + 15) / 3, 1)
    assert summary.mean_absolute_difference == round(42 / 3, 1)

    # Clouds were named on a pessimistic miss, so they are left out.
    assert [
        (item.limit, item.count)
        for item in summary.optimistic_limits
    ] == [
        ("moon", 2),
        ("haze", 1),
    ]


def test_optimistic_limits_tie_in_their_standard_order():
    pairs = [
        comparison_pair(None, "Bad", 90, ["wind", "clouds"]),
    ]

    assert [
        item.limit
        for item in count_optimistic_limits(pairs)
    ] == [
        "clouds",
        "wind",
    ]


def test_an_empty_journal_has_no_averages():
    summary = summarize_accuracy([])

    assert summary.entries == 0
    assert summary.scoring_version == SCORING_VERSION

    assert [
        comparison.source
        for comparison in summary.comparisons
    ] == [
        "forecast",
        "rescored",
    ]

    for comparison in summary.comparisons:
        assert comparison.compared == 0
        assert comparison.mean_difference is None
        assert comparison.mean_absolute_difference is None


def test_entries_without_a_forecast_count_only_for_the_rescore():
    summary = summarize_accuracy(
        [
            to_journal_entry(make_record()),
            to_journal_entry(
                make_record(
                    id=2,
                    forecast_score=None,
                    forecast_rating=None,
                    forecast_retrieved_at=None,
                    forecast_conditions=None,
                )
            ),
        ]
    )

    forecast, rescored = summary.comparisons

    assert summary.entries == 2
    assert forecast.compared == 1
    assert rescored.compared == 2


# ---------------------------------------------------------------
# Saving an entry
# ---------------------------------------------------------------

def install_upstream(
    monkeypatch,
    calls: dict,
) -> None:
    """
    Geocoding finds Denver, and the weather data covers the 11th and
    12th in Denver.
    """

    def fake_geocode(city):
        calls["geocoded"] = city

        return dict(PLACE)

    def fake_weather(**kwargs):
        calls["weather"] = kwargs

        return raw_weather(
            [
                f"2026-12-{day}T{hour:02d}:00"
                for day in (11, 12)
                for hour in range(24)
            ]
        )

    monkeypatch.setattr(
        journal_service,
        "geocode_city",
        fake_geocode,
    )

    monkeypatch.setattr(
        journal_service,
        "get_weather_for_location",
        fake_weather,
    )


def install_repositories(
    monkeypatch,
    calls: dict,
) -> None:
    """
    The place was searched once, at 20:00 UTC on the 11th, and that
    forecast covered 23:00 Denver time.
    """

    monkeypatch.setattr(
        journal_service,
        "get_location_id_by_coordinates",
        lambda **kwargs: 7,
    )

    monkeypatch.setattr(
        journal_service,
        "list_snapshots_retrieved_before",
        lambda **kwargs: [
            make_snapshot(
                datetime(2026, 12, 11, 20, 0, tzinfo=timezone.utc),
                [hourly_item("2026-12-11T23:00", 90)],
            ),
        ],
    )

    def fake_add_entry(db, values):
        calls["added"] = values

        return SimpleNamespace(
            id=12,
            created_at=None,
            **values,
        )

    monkeypatch.setattr(
        journal_service,
        "add_entry",
        fake_add_entry,
    )


def entry_request(
    **overrides,
) -> JournalEntryCreate:
    values = {
        "city": "Denver",
        "observed_at": "2026-12-11T22:30",
        "score": 40,
        "limits": ["moon", "haze", "moon"],
    }

    values.update(overrides)

    return JournalEntryCreate(**values)


def test_an_entry_is_saved_with_both_of_astrocasts_numbers(
    monkeypatch,
):
    calls = {}

    install_upstream(monkeypatch, calls)
    install_repositories(monkeypatch, calls)

    session = FakeSession()

    entry = create_journal_entry(
        db=session,
        request=entry_request(),
        now=NOW,
    )

    added = calls["added"]

    assert added["observed_at"] == datetime(
        2026,
        12,
        12,
        5,
        30,
        tzinfo=timezone.utc,
    )

    assert added["observed_local_time"] == "2026-12-11T22:30"
    assert added["observed_hour"] == "2026-12-11T23:00"
    assert added["observed_score"] == 40
    assert added["observed_rating"] == "Okay"
    assert added["limits"] == ["moon", "haze"]
    assert added["latitude"] == Decimal("39.739236")
    assert added["scoring_version"] == SCORING_VERSION

    # Still the 11th in Denver, so no past days are needed.
    assert calls["weather"]["past_days"] == 0

    assert session.commits == 1

    assert entry.id == 12
    assert entry.created_at == NOW

    assert entry.forecast.score == 90
    assert entry.forecast.rating_steps == -2
    assert entry.forecast.score_difference == -50

    assert entry.rescored is not None
    assert entry.rescored.retrieved_at == NOW


def test_a_score_and_a_rating_together_are_refused_before_any_lookup(
    monkeypatch,
):
    def unexpected(city):
        raise AssertionError("geocoding was called")

    monkeypatch.setattr(
        journal_service,
        "geocode_city",
        unexpected,
    )

    with pytest.raises(HTTPException) as error:
        create_journal_entry(
            db=FakeSession(),
            request=entry_request(
                rating="Good",
            ),
            now=NOW,
        )

    assert error.value.status_code == 422


def test_nothing_is_saved_when_open_meteo_fails(monkeypatch):
    calls = {}

    install_upstream(monkeypatch, calls)
    install_repositories(monkeypatch, calls)

    def weather_down(**kwargs):
        raise HTTPException(
            status_code=502,
            detail=weather_service.WEATHER_UNAVAILABLE_MESSAGE,
        )

    monkeypatch.setattr(
        journal_service,
        "get_weather_for_location",
        weather_down,
    )

    session = FakeSession()

    with pytest.raises(HTTPException) as error:
        create_journal_entry(
            db=session,
            request=entry_request(),
            now=NOW,
        )

    assert error.value.status_code == 502
    assert "added" not in calls
    assert session.commits == 0


def test_a_failed_save_is_rolled_back_and_reported_as_503(
    monkeypatch,
):
    calls = {}

    install_upstream(monkeypatch, calls)
    install_repositories(monkeypatch, calls)

    monkeypatch.setattr(
        journal_service,
        "add_entry",
        database_down,
    )

    session = FakeSession()

    with pytest.raises(HTTPException) as error:
        create_journal_entry(
            db=session,
            request=entry_request(),
            now=NOW,
        )

    assert error.value.status_code == 503
    assert error.value.detail == JOURNAL_UNAVAILABLE_MESSAGE
    assert session.commits == 0
    assert session.rollbacks == 1


# ---------------------------------------------------------------
# Routes
# ---------------------------------------------------------------

def use_session(session) -> None:
    """
    Give routes a working fake session. The shared fixture removes the
    override after the test.
    """

    main.app.dependency_overrides[
        get_db
    ] = lambda: session


ENTRY_BODY = {
    "city": "Denver",
    "observed_at": "2026-12-11T22:30",
    "score": 40,
    "limits": ["moon"],
}


def test_post_saves_an_entry_and_returns_201(monkeypatch):
    calls = {}

    install_upstream(monkeypatch, calls)
    install_repositories(monkeypatch, calls)

    use_session(FakeSession())

    response = client.post(
        "/api/journal/entries",
        json={
            **ENTRY_BODY,
            # Today's real date, so the entry is never too old.
            "observed_at": datetime.now(
                DENVER
            ).strftime("%Y-%m-%dT%H:%M"),
        },
    )

    assert response.status_code == 201

    body = response.json()

    assert body["id"] == 12
    assert body["place"]["name"] == "Denver"
    assert body["rating"] == "Okay"
    assert body["scoring_version"] == SCORING_VERSION


@pytest.mark.parametrize(
    "body, message",
    [
        (
            {**ENTRY_BODY, "score": 101},
            "Score: Input should be less than or equal to 100.",
        ),
        (
            {**ENTRY_BODY, "city": "a"},
            "City must be at least 2 characters long.",
        ),
    ],
)
def test_a_rejected_field_is_named_in_the_message(body, message):
    response = client.post(
        "/api/journal/entries",
        json=body,
    )

    assert response.status_code == 422
    assert response.json()["error"]["message"] == message


def test_an_unknown_limit_names_the_field_not_its_position():
    response = client.post(
        "/api/journal/entries",
        json={
            **ENTRY_BODY,
            "limits": ["dragons"],
        },
    )

    assert response.status_code == 422

    message = response.json()["error"]["message"]

    assert message.startswith("Limits: ")
    assert "dragons" not in message


def test_an_unknown_city_is_404(monkeypatch):
    def not_found(city):
        raise HTTPException(
            status_code=404,
            detail="No location found for city: Xyzzyqq",
        )

    monkeypatch.setattr(
        journal_service,
        "geocode_city",
        not_found,
    )

    response = client.post(
        "/api/journal/entries",
        json={
            **ENTRY_BODY,
            "city": "Xyzzyqq",
        },
    )

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


def test_saving_while_the_database_is_down_is_503(monkeypatch):
    calls = {}

    install_upstream(monkeypatch, calls)

    response = client.post(
        "/api/journal/entries",
        json={
            **ENTRY_BODY,
            "observed_at": datetime.now(
                DENVER
            ).strftime("%Y-%m-%dT%H:%M"),
        },
    )

    assert response.status_code == 503

    body = response.json()

    assert body["error"]["code"] == "service_unavailable"
    assert body["error"]["message"] == JOURNAL_UNAVAILABLE_MESSAGE


@pytest.mark.parametrize(
    "method, path",
    [
        ("get", "/api/journal/entries"),
        ("get", "/api/journal/accuracy"),
        ("delete", "/api/journal/entries/1"),
    ],
)
def test_reads_and_deletes_while_the_database_is_down_are_503(
    method,
    path,
):
    response = getattr(client, method)(path)

    assert response.status_code == 503
    assert response.json()["error"]["message"] == (
        JOURNAL_UNAVAILABLE_MESSAGE
    )


def test_the_list_returns_a_page_with_the_total(monkeypatch):
    requested = {}

    def fake_list(**kwargs):
        requested.update(kwargs)

        return [
            make_record(id=3),
            make_record(id=2),
        ]

    monkeypatch.setattr(
        journal_service,
        "count_entries",
        lambda db: 5,
    )

    monkeypatch.setattr(
        journal_service,
        "list_entries",
        fake_list,
    )

    use_session(FakeSession())

    response = client.get(
        "/api/journal/entries?limit=2&offset=2"
    )

    assert response.status_code == 200

    body = response.json()

    assert requested["limit"] == 2
    assert requested["offset"] == 2

    assert body["total"] == 5
    assert body["count"] == 2

    assert [
        entry["id"]
        for entry in body["entries"]
    ] == [3, 2]


def test_accuracy_uses_only_the_current_rules(monkeypatch):
    requested = {}

    def fake_for_version(**kwargs):
        requested.update(kwargs)

        return [make_record()]

    monkeypatch.setattr(
        journal_service,
        "list_entries_for_version",
        fake_for_version,
    )

    use_session(FakeSession())

    response = client.get(
        "/api/journal/accuracy"
    )

    assert response.status_code == 200

    assert requested["scoring_version"] == SCORING_VERSION

    body = response.json()

    assert body["entries"] == 1
    assert body["comparisons"][0]["too_optimistic"] == 1


def test_deleting_a_missing_entry_is_404(monkeypatch):
    monkeypatch.setattr(
        journal_service,
        "get_entry",
        lambda **kwargs: None,
    )

    session = FakeSession()

    use_session(session)

    response = client.delete(
        "/api/journal/entries/99"
    )

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"
    assert session.commits == 0


def test_deleting_an_entry_commits_and_names_it(monkeypatch):
    deleted = []

    monkeypatch.setattr(
        journal_service,
        "get_entry",
        lambda **kwargs: make_record(id=4),
    )

    monkeypatch.setattr(
        journal_service,
        "delete_entry",
        lambda **kwargs: deleted.append(kwargs["entry"].id),
    )

    session = FakeSession()

    use_session(session)

    response = client.delete(
        "/api/journal/entries/4"
    )

    assert response.status_code == 200
    assert response.json() == {"deleted_id": 4}
    assert deleted == [4]
    assert session.commits == 1


# ---------------------------------------------------------------
# SQL
# ---------------------------------------------------------------

class StatementCapture:
    """
    A session that records the statement it is asked to run.
    """

    def __init__(self):
        self.statement = None

    def scalars(self, statement):
        self.statement = statement

        return SimpleNamespace(
            all=lambda: [],
        )

    def scalar(self, statement):
        self.statement = statement

        return None


def capture_statement(function, **kwargs):
    session = StatementCapture()

    function(
        db=session,
        **kwargs,
    )

    return session.statement


def test_the_list_is_latest_observation_first_with_paging():
    sql = compile_sql(
        capture_statement(
            list_entries,
            limit=20,
            offset=40,
        )
    )

    assert (
        "ORDER BY journal_entries.observed_at DESC, "
        "journal_entries.id DESC"
    ) in sql

    assert "LIMIT" in sql
    assert "OFFSET" in sql


def test_accuracy_reads_one_scoring_version():
    sql = compile_sql(
        capture_statement(
            list_entries_for_version,
            scoring_version=SCORING_VERSION,
        )
    )

    assert "WHERE journal_entries.scoring_version = " in sql


def test_a_place_is_found_by_its_rounded_coordinates():
    statement = capture_statement(
        get_location_id_by_coordinates,
        latitude=39.7392358,
        longitude=-104.984862,
    )

    parameters = statement.compile(
        dialect=postgresql.dialect(),
    ).params

    assert Decimal("39.739236") in parameters.values()
    assert Decimal("-104.984862") in parameters.values()
