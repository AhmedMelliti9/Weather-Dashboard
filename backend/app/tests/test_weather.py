from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from backend.app.cache.weather_cache import CacheEntry
from backend.app.clients.weather_client import (
    PermanentAPIError,
    TransientAPIError,
    WeatherClient,
)
from backend.app.models.weather import WeatherUnavailableError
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


@pytest.mark.slow
def test_real_geocode() -> None:
    """Optional integration test calling the live Open-Meteo Geocoding API."""
    client = WeatherClient()
    lat, lon = client.geocode_city("Berlin")
    assert 52.0 < lat < 53.0
    assert 13.0 < lon < 14.0
