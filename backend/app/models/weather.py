from __future__ import annotations

from typing import Literal

from pydantic import BaseModel


class CurrentWeather(BaseModel):
    """Current weather conditions returned by the backend."""

    temperature: float
    wind_speed: float
    weather_code: int


class ForecastDay(BaseModel):
    """Single day entry in the 5-day forecast."""

    date: str
    weather_code: int
    temp_max: float
    temp_min: float


class WeatherData(BaseModel):
    """Combined current weather and 5-day forecast payload."""

    current: CurrentWeather
    forecast: list[ForecastDay]


class WeatherResult(BaseModel):
    """Service-layer result including data source and cache age."""

    data: WeatherData
    source: Literal["api", "cache", "stale_cache"]
    age_seconds: int


class WeatherUnavailableError(Exception):
    """Raised when the external API fails and no cached data is available."""
