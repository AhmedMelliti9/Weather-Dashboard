from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

import pytest

from backend.app.cache.weather_cache import CacheEntry
from backend.app.clients.mock_weather_client import MockScenario, MockWeatherClient


def pytest_configure(config: pytest.Config) -> None:
    """Register custom pytest markers."""
    config.addinivalue_line(
        "markers",
        "slow: marks tests as slow integration tests hitting real external APIs",
    )


class InMemoryWeatherCache:
    """In-memory cache double matching WeatherCache's interface for unit tests."""

    def __init__(
        self,
        fresh_entry: CacheEntry | None = None,
        stale_entry: CacheEntry | None = None,
    ) -> None:
        self.fresh_entry = fresh_entry
        self.stale_entry = stale_entry
        self.stored: dict[str, CacheEntry] = {}

    def get(self, city_name: str) -> CacheEntry | None:
        return self.fresh_entry

    def set(
        self,
        city_name: str,
        lat: float,
        lon: float,
        weather_data: dict[str, Any],
    ) -> None:
        self.stored[city_name.strip().lower()] = CacheEntry(
            city_name=city_name.strip().lower(),
            latitude=lat,
            longitude=lon,
            data=weather_data,
            fetched_at=datetime.now(timezone.utc).replace(tzinfo=None),
            age_seconds=0,
        )

    def get_stale(self, city_name: str) -> CacheEntry | None:
        return self.stale_entry


@pytest.fixture
def in_memory_cache() -> InMemoryWeatherCache:
    """Return an empty in-memory cache."""
    return InMemoryWeatherCache()


@pytest.fixture
def sample_weather_data() -> dict[str, Any]:
    """Return a valid parsed weather payload matching WeatherData schema."""
    return {
        "current": {
            "temperature": 16.5,
            "wind_speed": 12.0,
            "weather_code": 2,
        },
        "forecast": [
            {
                "date": "2026-12-10",
                "weather_code": 2,
                "temp_max": 17.0,
                "temp_min": 9.0,
            }
        ],
    }


@pytest.fixture
def make_mock_client():
    """Factory fixture to build a configured MockWeatherClient."""

    def _factory(
        scenario: MockScenario = "success",
        fail_attempts: int = 1,
        retry_after: str = "2",
    ) -> MockWeatherClient:
        return MockWeatherClient(
            scenario=scenario,
            fail_attempts=fail_attempts,
            retry_after=retry_after,
        )

    return _factory
