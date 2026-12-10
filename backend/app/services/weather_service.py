from __future__ import annotations

import json
import logging
from typing import Protocol

from backend.app.cache.weather_cache import CacheEntry, WeatherCache
from backend.app.clients.weather_client import (
    PermanentAPIError,
    TransientAPIError,
    WeatherClient,
)
from backend.app.models.weather import WeatherData, WeatherResult, WeatherUnavailableError

logger = logging.getLogger(__name__)


class WeatherClientProtocol(Protocol):
    """Protocol for weather client implementations (real or mock)."""

    def geocode_city(self, city_name: str) -> tuple[float, float]:
        ...

    def fetch_weather(self, lat: float, lon: float) -> dict:
        ...


class WeatherCacheProtocol(Protocol):
    """Protocol for weather cache implementations."""

    def get(self, city_name: str) -> CacheEntry | None:
        ...

    def set(self, city_name: str, lat: float, lon: float, weather_data: dict) -> None:
        ...

    def get_stale(self, city_name: str) -> CacheEntry | None:
        ...


class WeatherService:
    """Orchestrates weather lookups with fresh cache, API calls, and stale-cache fallback."""

    def __init__(
        self,
        client: WeatherClientProtocol | None = None,
        cache: WeatherCacheProtocol | None = None,
    ) -> None:
        self._client = client or WeatherClient()
        self._cache = cache or WeatherCache()

    def get_weather(self, city_name: str, force_refresh: bool = False) -> WeatherResult:
        """Fetch weather for a city using cache-first (unless force_refresh) and stale fallback."""
        if not force_refresh:
            cached = self._cache.get(city_name)
            if cached is not None:
                logger.info(
                    json.dumps(
                        {
                            "event": "weather_lookup_outcome",
                            "city": city_name.strip().lower(),
                            "source": "cache",
                            "age_seconds": cached.age_seconds,
                        }
                    )
                )
                return WeatherResult(
                    data=WeatherData.model_validate(cached.data),
                    source="cache",
                    age_seconds=cached.age_seconds,
                )

        try:
            lat, lon = self._client.geocode_city(city_name)
            weather = self._client.fetch_weather(lat, lon)
            self._cache.set(city_name, lat, lon, weather)
            logger.info(
                json.dumps(
                    {
                        "event": "weather_lookup_outcome",
                        "city": city_name.strip().lower(),
                        "source": "api",
                        "age_seconds": 0,
                    }
                )
            )
            return WeatherResult(
                data=WeatherData.model_validate(weather),
                source="api",
                age_seconds=0,
            )
        except PermanentAPIError:
            raise
        except TransientAPIError as exc:
            stale = self._cache.get_stale(city_name)
            if stale is not None:
                logger.info(
                    json.dumps(
                        {
                            "event": "weather_lookup_outcome",
                            "city": city_name.strip().lower(),
                            "source": "stale_cache",
                            "age_seconds": stale.age_seconds,
                        }
                    )
                )
                return WeatherResult(
                    data=WeatherData.model_validate(stale.data),
                    source="stale_cache",
                    age_seconds=stale.age_seconds,
                )
            raise WeatherUnavailableError(
                "Weather service unavailable and no cached data exists"
            ) from exc


def get_weather(
    city_name: str,
    client: WeatherClientProtocol | None = None,
    cache: WeatherCacheProtocol | None = None,
    force_refresh: bool = False,
) -> WeatherResult:
    """Convenience function delegating to WeatherService.get_weather."""
    return WeatherService(client=client, cache=cache).get_weather(
        city_name, force_refresh=force_refresh
    )
