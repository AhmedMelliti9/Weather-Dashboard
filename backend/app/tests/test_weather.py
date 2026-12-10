from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
import logging

import pytest

from fastapi.testclient import TestClient

from backend.app.cache.weather_cache import CacheEntry
from backend.app.clients.weather_client import (
    PermanentAPIError,
    TransientAPIError,
    WeatherClient,
    _sanitize_url,
)
from backend.app.main import app
from backend.app.models.weather import WeatherUnavailableError
from backend.app.routes.rate_limiter import RateLimiter, default_rate_limiter
from backend.app.routes.weather import get_weather_service
from backend.app.services.weather_service import WeatherService
from backend.app.tests.conftest import InMemoryWeatherCache


def test_500_on_attempt_1_is_retried_and_succeeds(make_mock_client) -> None:
    client = make_mock_client(scenario="fail_n_500", fail_attempts=1)

    lat, lon = client.geocode_city("London")

    assert (lat, lon) == (51.5074, -0.1278)
    assert client.attempts == 2
    assert len(client.sleep_calls) == 1


def test_400_is_not_retried(make_mock_client) -> None:
    client = make_mock_client(scenario="400")

    with pytest.raises(PermanentAPIError) as exc_info:
        client.geocode_city("London")

    assert exc_info.value.status_code == 400
    assert client.attempts == 1
    assert client.sleep_calls == []


def test_backoff_timing_second_wait_longer_than_first(make_mock_client) -> None:
    client = make_mock_client(scenario="fail_n_500", fail_attempts=2)

    client.geocode_city("London")

    assert client.attempts == 3
    assert len(client.sleep_calls) == 2
    assert 1.0 <= client.sleep_calls[0] <= 1.5
    assert 2.0 <= client.sleep_calls[1] <= 2.5
    assert client.sleep_calls[1] > client.sleep_calls[0]


def test_max_retries_exhausted_raises_transient_error(make_mock_client) -> None:
    client = make_mock_client(scenario="always_500")

    with pytest.raises(TransientAPIError, match="Max retries exceeded"):
        client.geocode_city("London")

    assert client.attempts == 3
    assert len(client.sleep_calls) == 2


def test_timeout_is_retried_until_max_attempts(make_mock_client) -> None:
    client = make_mock_client(scenario="timeout")

    with pytest.raises(TransientAPIError, match="Max retries exceeded"):
        client.fetch_weather(51.5074, -0.1278)

    assert client.attempts == 3
    assert len(client.sleep_calls) == 2


def test_429_waits_for_retry_after_and_retries(make_mock_client) -> None:
    client = make_mock_client(scenario="429", fail_attempts=1, retry_after="5")

    lat, lon = client.geocode_city("London")

    assert (lat, lon) == (51.5074, -0.1278)
    assert client.attempts == 2
    assert client.sleep_calls == [5.0]


def test_malformed_json_raises_permanent_error_without_retry(make_mock_client) -> None:
    client = make_mock_client(scenario="malformed_json")

    with pytest.raises(PermanentAPIError, match="Malformed JSON"):
        client.fetch_weather(51.5074, -0.1278)

    assert client.attempts == 1
    assert client.sleep_calls == []


def test_stale_cache_returned_when_api_is_down(
    make_mock_client,
    sample_weather_data,
) -> None:
    stale_entry = CacheEntry(
        city_name="london",
        latitude=51.5074,
        longitude=-0.1278,
        data=sample_weather_data,
        fetched_at=datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(hours=2),
        age_seconds=7200,
    )
    cache = InMemoryWeatherCache(fresh_entry=None, stale_entry=stale_entry)
    client = make_mock_client(scenario="always_500")
    service = WeatherService(client=client, cache=cache)

    result = service.get_weather("London")

    assert result.source == "stale_cache"
    assert result.age_seconds == 7200
    assert result.data.current.temperature == 16.5


def test_weather_unavailable_raised_when_api_and_cache_fail(
    make_mock_client,
    in_memory_cache,
) -> None:
    client = make_mock_client(scenario="always_500")
    service = WeatherService(client=client, cache=in_memory_cache)

    with pytest.raises(WeatherUnavailableError):
        service.get_weather("London")


def test_structured_logging_records_attempts_and_outcome(
    make_mock_client,
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.INFO)
    client = make_mock_client(scenario="fail_n_500", fail_attempts=1)

    client.geocode_city("London")

    json_events = []
    for record in caplog.records:
        if record.message.startswith("{"):
            assert record.levelname == "INFO"
            json_events.append(json.loads(record.message))

    api_calls = [e for e in json_events if e.get("event") == "external_api_call"]
    assert len(api_calls) == 2
    assert api_calls[0]["attempt"] == 1
    assert api_calls[0]["status_code"] == 500
    assert api_calls[0]["success"] is False
    assert api_calls[0]["error"] == "transient_error"
    assert isinstance(api_calls[0]["duration_ms"], int)
    assert api_calls[1]["attempt"] == 2
    assert api_calls[1]["status_code"] == 200
    assert api_calls[1]["success"] is True

    outcomes = [e for e in json_events if e.get("event") == "external_api_outcome"]
    assert len(outcomes) == 1
    assert outcomes[0]["attempts"] == 2
    assert outcomes[0]["source"] == "api"
    assert outcomes[0]["success"] is True


def test_structured_logging_strips_secrets_from_url() -> None:
    sanitized = _sanitize_url("https://api.example.com/weather?city=London&api_key=supersecret&token=abc")
    assert "supersecret" not in sanitized
    assert "abc" not in sanitized
    assert "city=London" in sanitized


def test_service_logs_cache_source_on_cache_hit(
    make_mock_client,
    sample_weather_data,
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.INFO)
    fresh_entry = CacheEntry(
        city_name="london",
        latitude=51.5074,
        longitude=-0.1278,
        data=sample_weather_data,
        fetched_at=datetime.now(timezone.utc).replace(tzinfo=None),
        age_seconds=10,
    )
    cache = InMemoryWeatherCache(fresh_entry=fresh_entry)
    service = WeatherService(client=make_mock_client(), cache=cache)

    service.get_weather("London")

    outcomes = [
        json.loads(r.message)
        for r in caplog.records
        if r.message.startswith("{") and json.loads(r.message).get("event") == "weather_lookup_outcome"
    ]
    assert len(outcomes) == 1
    assert outcomes[0]["source"] == "cache"


def test_force_refresh_bypasses_valid_cache(
    make_mock_client,
    sample_weather_data,
) -> None:
    fresh_entry = CacheEntry(
        city_name="london",
        latitude=51.5074,
        longitude=-0.1278,
        data=sample_weather_data,
        fetched_at=datetime.now(timezone.utc).replace(tzinfo=None),
        age_seconds=120,
    )
    cache = InMemoryWeatherCache(fresh_entry=fresh_entry)
    client = make_mock_client(scenario="success")
    service = WeatherService(client=client, cache=cache)

    result = service.get_weather("London", force_refresh=True)

    assert result.source == "api"
    assert result.age_seconds == 0
    assert client.attempts == 2


def test_rate_limiter_blocks_excess_requests() -> None:
    limiter = RateLimiter(max_requests=2, window_seconds=60)
    limiter.check("127.0.0.1")
    limiter.check("127.0.0.1")

    with pytest.raises(Exception) as exc_info:
        limiter.check("127.0.0.1")
    assert getattr(exc_info.value, "status_code", None) == 429


def test_weather_route_returns_429_when_rate_limited(
    make_mock_client,
    in_memory_cache,
) -> None:
    default_rate_limiter.reset()
    service = WeatherService(client=make_mock_client(scenario="success"), cache=in_memory_cache)
    app.dependency_overrides[get_weather_service] = lambda: service
    client = TestClient(app)

    try:
        for _ in range(60):
            resp = client.get("/weather?city=London")
            assert resp.status_code == 200

        blocked = client.get("/weather?city=London")
        assert blocked.status_code == 429
        assert "Retry-After" in blocked.headers
    finally:
        default_rate_limiter.reset()
        app.dependency_overrides.clear()


@pytest.mark.slow
def test_real_geocode() -> None:
    """Optional integration test calling the live Open-Meteo Geocoding API."""
    client = WeatherClient()
    lat, lon = client.geocode_city("Berlin")
    assert 52.0 < lat < 53.0
    assert 13.0 < lon < 14.0
