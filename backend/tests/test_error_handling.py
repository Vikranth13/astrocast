"""
Tests for the global error contract and for outage
resilience.

Two guarantees matter here:

1. Every failure, wherever it is raised, reaches the
   client in the same envelope, and internal detail
   never leaks.
2. Endpoints that read stored data keep working while
   NOAA is unreachable.
"""

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace

import pytest
import requests
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

import main
from api import errors
from api.routes import observe, space_weather
from clients.noaa_swpc_client import (
    NoaaSwpcClient,
    NoaaSwpcClientError,
)
from database import get_db
from services.noaa_ingestion_service import (
    NoaaIngestionDatabaseError,
    NoaaIngestionError,
    NoaaIngestionExternalError,
)
from services import (
    astronomy_service,
    weather_service,
)
from api.routes import admin_ingestion


def override_get_db():
    yield object()


@pytest.fixture(autouse=True)
def install_database_override():
    main.app.dependency_overrides[
        get_db
    ] = override_get_db

    yield

    main.app.dependency_overrides.clear()


client = TestClient(main.app)

# Lets the unhandled-exception path be observed
# instead of being re-raised into the test.
unsafe_client = TestClient(
    main.app,
    raise_server_exceptions=False,
)


def assert_error_envelope(
    body: dict,
    expected_code: str,
) -> None:
    assert set(body) == {"error"}

    error = body["error"]

    assert set(error) == {
        "code",
        "message",
        "details",
    }

    assert error["code"] == expected_code
    assert isinstance(error["message"], str)
    assert len(error["message"]) > 0


# -------------------------------------------------
# Envelope shape
# -------------------------------------------------

def test_not_found_uses_the_standard_envelope(
    monkeypatch,
) -> None:
    def raise_not_found(db, alert_id):
        raise HTTPException(
            status_code=404,
            detail=(
                "Space-weather alert was not found."
            ),
        )

    monkeypatch.setattr(
        space_weather,
        "get_space_weather_alert",
        raise_not_found,
    )

    response = client.get(
        "/api/space-weather/alerts/999999"
    )

    assert response.status_code == 404

    assert_error_envelope(
        response.json(),
        "not_found",
    )


def test_unknown_route_uses_the_envelope(
) -> None:
    response = client.get(
        "/api/space-weather/does-not-exist"
    )

    assert response.status_code == 404

    assert_error_envelope(
        response.json(),
        "not_found",
    )


def test_validation_error_reports_the_field(
) -> None:
    response = client.get(
        "/api/space-weather/alerts"
        "?severity=NOT_A_SEVERITY"
    )

    assert response.status_code == 422

    body = response.json()

    assert_error_envelope(
        body,
        "validation_error",
    )

    details = body["error"]["details"]

    assert isinstance(details, list)
    assert len(details) > 0

    assert any(
        "severity" in str(item.get("loc", ""))
        for item in details
    )


def test_a_short_city_is_told_the_rule(
) -> None:
    # The frontend shows this message to the person who
    # typed the city, so it must say what to change.
    response = client.get(
        "/forecast?city=a"
    )

    assert response.status_code == 422

    assert response.json()["error"]["message"] == (
        "City must be at least 2 characters long."
    )


def test_a_long_city_is_refused_before_any_lookup(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def must_not_run(*args, **kwargs):
        raise AssertionError(
            "The forecast service was called."
        )

    monkeypatch.setattr(
        observe,
        "get_forecast_with_history",
        must_not_run,
    )

    response = client.get(
        "/forecast",
        params={
            "city": "x" * 101,
        },
    )

    assert response.status_code == 422

    assert response.json()["error"]["message"] == (
        "City must be at most 100 characters long."
    )


def test_a_validation_message_never_repeats_the_value(
) -> None:
    response = client.get(
        "/api/space-weather/alerts",
        params={
            "severity": "<b>NOPE</b>",
        },
    )

    message = response.json()["error"]["message"]

    assert message.startswith("Severity: ")
    assert "NOPE" not in message


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (
            {
                "type": "missing",
                "loc": ("query", "city"),
                "msg": "Field required",
            },
            "City is required.",
        ),
        (
            {
                "type": "string_too_short",
                "loc": ("query", "issued_start"),
                "msg": "String should have at least 1 character",
                "ctx": {"min_length": 1},
            },
            "Issued start must be at least 1 character long.",
        ),
        (
            {
                "type": "greater_than_equal",
                "loc": ("query", "limit"),
                "msg": "Input should be greater than or equal to 1",
                "ctx": {"ge": 1},
            },
            "Limit: Input should be greater than or equal to 1.",
        ),
    ],
)
def test_each_rejected_field_reads_as_one_sentence(
    error: dict,
    expected: str,
) -> None:
    assert errors.describe_validation_error(
        error
    ) == expected


def test_several_rejected_fields_are_all_named(
) -> None:
    response = client.get(
        "/api/space-weather/trends/kp",
        params={
            "limit": 0,
            "start": "not-a-time",
        },
    )

    message = response.json()["error"]["message"]

    assert "Limit" in message
    assert "Start" in message


# -------------------------------------------------
# Internal failures must not leak
# -------------------------------------------------

def test_unexpected_error_is_opaque_to_the_client(
    monkeypatch,
) -> None:
    """
    An unexpected exception must not expose its
    message, its type, or a traceback.
    """

    secret = "SECRET_CONNECTION_STRING"

    def raise_unexpected(db):
        raise RuntimeError(secret)

    monkeypatch.setattr(
        space_weather,
        "get_current_space_weather",
        raise_unexpected,
    )

    response = unsafe_client.get(
        "/api/space-weather/current"
    )

    assert response.status_code == 500

    body = response.json()

    assert_error_envelope(
        body,
        "internal_error",
    )

    serialized = response.text

    assert secret not in serialized
    assert "RuntimeError" not in serialized
    assert "Traceback" not in serialized


def test_noaa_client_error_becomes_502(
    monkeypatch,
) -> None:
    def raise_client_error(db):
        raise NoaaSwpcClientError(
            message="NOAA refused the request.",
            http_status_code=503,
        )

    monkeypatch.setattr(
        space_weather,
        "get_current_space_weather",
        raise_client_error,
    )

    response = client.get(
        "/api/space-weather/current"
    )

    assert response.status_code == 502

    assert_error_envelope(
        response.json(),
        "upstream_unavailable",
    )


def test_ingestion_upstream_error_hides_internals(
    monkeypatch,
) -> None:
    """
    A connection failure carries the internal host,
    port, and a library object repr. None of that may
    reach an unauthenticated endpoint.
    """

    def raise_external_error(db):
        raise NoaaIngestionExternalError(
            "NOAA ingestion failed: "
            "HTTPConnectionPool(host='10.0.0.7', "
            "port=9): Max retries exceeded "
            "(Caused by NewConnectionError("
            "'<urllib3.connection.HTTPConnection "
            "object at 0x000001EEED8C7080>'))"
        )

    monkeypatch.setattr(
        admin_ingestion,
        "ingest_noaa_planetary_k_index",
        raise_external_error,
    )

    response = client.post(
        "/api/admin/ingestion/noaa"
    )

    assert response.status_code == 502

    assert_error_envelope(
        response.json(),
        "upstream_unavailable",
    )

    serialized = response.text

    assert "10.0.0.7" not in serialized
    assert "urllib3" not in serialized
    assert "0x0000" not in serialized
    assert "HTTPConnectionPool" not in serialized


# What a wrapped SQLAlchemy error really looks like: the
# failed statement, its parameters, and the server it
# tried to reach.
DATABASE_ERROR_TEXT = (
    "NOAA ingestion database operation failed: "
    "(psycopg.OperationalError) connection to server at "
    "\"db.internal\" (10.0.0.9), port 5432 failed "
    "[SQL: INSERT INTO space_weather_measurements "
    "(source, metric_name) VALUES (%(source)s, "
    "%(metric_name)s)] [parameters: {'source': "
    "'NOAA_SWPC'}]"
)


def assert_database_detail_hidden(
    serialized: str,
) -> None:
    assert "db.internal" not in serialized
    assert "10.0.0.9" not in serialized
    assert "5432" not in serialized
    assert "INSERT INTO" not in serialized
    assert "[SQL:" not in serialized
    assert "psycopg" not in serialized


def test_ingestion_database_error_hides_the_sql(
    monkeypatch,
) -> None:
    def raise_database_error(db):
        raise NoaaIngestionDatabaseError(
            DATABASE_ERROR_TEXT
        )

    monkeypatch.setattr(
        admin_ingestion,
        "ingest_noaa_planetary_k_index",
        raise_database_error,
    )

    response = client.post(
        "/api/admin/ingestion/noaa"
    )

    assert response.status_code == 500

    body = response.json()

    assert_error_envelope(
        body,
        "database_error",
    )

    assert body["error"]["message"] == (
        errors.INGESTION_DATABASE_MESSAGE
    )

    assert_database_detail_hidden(
        response.text
    )


def test_unexpected_ingestion_error_hides_its_text(
    monkeypatch,
) -> None:
    secret = "SECRET_INTERNAL_STATE"

    def raise_ingestion_error(db):
        raise NoaaIngestionError(
            "NOAA ingestion encountered an unexpected "
            f"error: KeyError({secret!r})"
        )

    monkeypatch.setattr(
        admin_ingestion,
        "ingest_noaa_planetary_k_index",
        raise_ingestion_error,
    )

    response = client.post(
        "/api/admin/ingestion/noaa"
    )

    assert response.status_code == 500

    body = response.json()

    assert_error_envelope(
        body,
        "internal_error",
    )

    assert body["error"]["message"] == (
        errors.INGESTION_FAILURE_MESSAGE
    )

    assert secret not in response.text
    assert "KeyError" not in response.text


def test_unreachable_database_is_503_without_details(
    monkeypatch,
) -> None:
    """
    A read route whose database is down reports a
    retryable 503 with a fixed message, not the
    connection error's host, port, and SQL.
    """

    def raise_operational_error(db):
        raise OperationalError(
            "SELECT * FROM space_weather_measurements",
            {},
            ConnectionError(
                "connection to server at \"db.internal\" "
                "(10.0.0.9), port 5432 failed"
            ),
        )

    monkeypatch.setattr(
        space_weather,
        "get_current_space_weather",
        raise_operational_error,
    )

    response = unsafe_client.get(
        "/api/space-weather/current"
    )

    assert response.status_code == 503

    body = response.json()

    assert_error_envelope(
        body,
        "service_unavailable",
    )

    assert body["error"]["message"] == (
        errors.DATABASE_UNAVAILABLE_MESSAGE
    )

    assert_database_detail_hidden(
        response.text
    )

    assert "SELECT" not in response.text


UPSTREAM_SECRET = "SECRET_UPSTREAM_HOST"


def refuse_upstream_connection(*args, **kwargs):
    """
    Stand-in for requests.get when an upstream host
    cannot be reached.
    """

    raise requests.ConnectionError(
        "HTTPSConnectionPool(host="
        f"'{UPSTREAM_SECRET}', port=443): Max "
        "retries exceeded (Caused by "
        "NewConnectionError('<urllib3.connection."
        "HTTPSConnection object at 0x000001EE>'))"
    )


def assert_upstream_detail_hidden(
    serialized: str,
) -> None:
    assert UPSTREAM_SECRET not in serialized
    assert "HTTPSConnectionPool" not in serialized
    assert "urllib3" not in serialized
    assert "0x0000" not in serialized


def test_geocoding_failure_hides_upstream_detail(
    monkeypatch,
) -> None:
    monkeypatch.setattr(
        weather_service.requests,
        "get",
        refuse_upstream_connection,
    )

    response = client.get(
        "/geocode?city=Paris"
    )

    assert response.status_code == 502

    body = response.json()

    assert_error_envelope(
        body,
        "upstream_unavailable",
    )

    assert body["error"]["message"] == (
        weather_service.GEOCODING_UNAVAILABLE_MESSAGE
    )

    assert_upstream_detail_hidden(
        response.text
    )


def test_forecast_failure_hides_upstream_detail(
    monkeypatch,
) -> None:
    """
    Geocoding succeeds and the weather request is the
    one that fails.
    """

    def locate(city):
        return {
            "name": "Paris",
            "region": "Ile-de-France",
            "country": "France",
            "latitude": 48.85,
            "longitude": 2.35,
            "timezone": "Europe/Paris",
        }

    monkeypatch.setattr(
        weather_service,
        "geocode_city",
        locate,
    )

    monkeypatch.setattr(
        weather_service.requests,
        "get",
        refuse_upstream_connection,
    )

    response = client.get(
        "/forecast?city=Paris"
    )

    assert response.status_code == 502

    body = response.json()

    assert_error_envelope(
        body,
        "upstream_unavailable",
    )

    assert body["error"]["message"] == (
        weather_service.WEATHER_UNAVAILABLE_MESSAGE
    )

    assert_upstream_detail_hidden(
        response.text
    )


def test_apod_failure_hides_the_api_key(
    monkeypatch,
    caplog,
) -> None:
    """
    A rejected NASA request names the full URL, and the
    URL carries the API key. The key must reach neither
    the client nor the server log.
    """

    secret_key = "SECRET_NASA_KEY"

    def reject_api_key(*args, **kwargs):
        rejected = requests.Response()
        rejected.status_code = 403

        raise requests.HTTPError(
            "403 Client Error: Forbidden for url: "
            "https://api.nasa.gov/planetary/apod"
            f"?api_key={secret_key}",
            response=rejected,
        )

    monkeypatch.setattr(
        astronomy_service.requests,
        "get",
        reject_api_key,
    )

    response = client.get("/apod")

    assert response.status_code == 502

    body = response.json()

    assert_error_envelope(
        body,
        "upstream_unavailable",
    )

    assert body["error"]["message"] == (
        astronomy_service.APOD_UNAVAILABLE_MESSAGE
    )

    assert secret_key not in response.text

    assert "NASA APOD request failed" in caplog.text
    assert secret_key not in caplog.text


# -------------------------------------------------
# Outage resilience
#
# The Week 3 definition of done requires stored data
# to remain available when an external API fails.
#
# These tests do not stub the service layer. They run
# the real services against a fake database while the
# network itself is dead, so a read endpoint that
# secretly called NOAA would fail loudly.
# -------------------------------------------------

class FakeScalarResult:
    def __init__(self, rows):
        self.rows = rows

    def first(self):
        return (
            self.rows[0]
            if self.rows
            else None
        )

    def all(self):
        return self.rows


class StoredDataSession:
    """
    A database that already holds ingested NOAA data.
    """

    def __init__(self, rows):
        self.rows = rows

    def scalars(self, statement):
        return FakeScalarResult(self.rows)


def stored_kp_measurement():
    now = datetime.now(timezone.utc)

    return SimpleNamespace(
        source="NOAA_SWPC",
        metric_name="planetary_k_index",
        observed_at=now - timedelta(minutes=30),
        numeric_value=Decimal("1.67"),
        unit="index",
        station=None,
        created_at=now - timedelta(minutes=20),
        raw_payload={
            "Kp": 1.67,
            "a_running": 6,
            "station_count": 8,
        },
    )


@pytest.fixture
def noaa_is_unreachable(monkeypatch):
    """
    Break outbound HTTP entirely.
    """

    def refuse(*args, **kwargs):
        raise requests.ConnectionError(
            "NOAA is unreachable"
        )

    monkeypatch.setattr(
        requests.Session,
        "get",
        refuse,
    )


@pytest.fixture
def stored_data_client(noaa_is_unreachable):
    """
    A client whose database holds stored NOAA data and
    whose network is down.
    """

    rows = [stored_kp_measurement()]

    def override():
        yield StoredDataSession(rows)

    main.app.dependency_overrides[
        get_db
    ] = override

    yield TestClient(main.app)

    main.app.dependency_overrides.clear()


def test_current_still_served_during_outage(
    stored_data_client,
) -> None:
    response = stored_data_client.get(
        "/api/space-weather/current"
    )

    assert response.status_code == 200

    body = response.json()

    assert body["facts"]["kp"] == 1.67

    assert (
        body["explanation_detail"]["summary"]
    )


def test_kp_trend_still_served_during_outage(
    stored_data_client,
) -> None:
    response = stored_data_client.get(
        "/api/space-weather/trends/kp"
    )

    assert response.status_code == 200

    body = response.json()

    assert body["count"] == 1
    assert body["points"][0]["value"] == 1.67


def test_risk_still_served_during_outage(
    stored_data_client,
) -> None:
    response = stored_data_client.get(
        "/api/space-weather/risk"
    )

    assert response.status_code == 200

    body = response.json()

    assert body["risk"]["level"] == "low"

    assert (
        body["explanation"]["summary"]
    )


def test_outage_fixture_really_breaks_the_network(
    noaa_is_unreachable,
) -> None:
    """
    Control for the tests above.

    If this ever stops raising, the outage fixture has
    stopped working and the resilience tests would
    pass for the wrong reason.
    """

    noaa = NoaaSwpcClient(
        planetary_k_index_url=(
            "https://services.swpc.noaa.gov/test"
        ),
        max_retries=0,
        sleep=lambda seconds: None,
    )

    with pytest.raises(
        NoaaSwpcClientError
    ):
        noaa.fetch_planetary_k_index()
