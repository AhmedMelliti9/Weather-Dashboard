from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import os
from typing import Any

from dotenv import load_dotenv
import psycopg
from psycopg.types.json import Jsonb

load_dotenv()

CACHE_TTL_MINUTES = 30


@dataclass(frozen=True)
class CacheEntry:
    """Represents a cached weather record and its computed age."""

    city_name: str
    latitude: float
    longitude: float
    data: dict[str, Any]
    fetched_at: datetime
    age_seconds: int


def _normalize_city(city_name: str) -> str:
    """Normalize city names for consistent primary-key lookup."""
    return city_name.strip().lower()


def _utc_now_naive() -> datetime:
    """Return current UTC timestamp without tzinfo to match PostgreSQL TIMESTAMP."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


class WeatherCache:
    """PostgreSQL-backed cache for weather data with 30-minute freshness and stale fallback."""

    def __init__(
        self,
        database_url: str | None = None,
        ttl_minutes: int = CACHE_TTL_MINUTES,
    ) -> None:
        self.database_url = database_url or os.getenv("DATABASE_URL", "")
        if not self.database_url:
            raise ValueError("DATABASE_URL environment variable is not set")
        self.ttl = timedelta(minutes=ttl_minutes)

    def _connect(self) -> psycopg.Connection[Any]:
        """Open a PostgreSQL connection."""
        return psycopg.connect(self.database_url)

    def _fetch_row(self, city_name: str) -> CacheEntry | None:
        """Fetch a cache row for city_name regardless of age."""
        key = _normalize_city(city_name)
        if not key:
            return None

        query = """
            SELECT city_name, latitude, longitude, weather_data, fetched_at
            FROM weather_cache
            WHERE city_name = %s
        """
        with self._connect() as conn:
            row = conn.execute(query, (key,)).fetchone()

        if row is None:
            return None

        stored_city, lat, lon, weather_data, fetched_at = row
        age_seconds = max(0, int((_utc_now_naive() - fetched_at).total_seconds()))
        return CacheEntry(
            city_name=stored_city,
            latitude=float(lat),
            longitude=float(lon),
            data=weather_data,
            fetched_at=fetched_at,
            age_seconds=age_seconds,
        )

    def get(self, city_name: str) -> CacheEntry | None:
        """Return cached weather entry if it is less than 30 minutes old, else None."""
        entry = self._fetch_row(city_name)
        if entry is None:
            return None
        if entry.age_seconds >= self.ttl.total_seconds():
            return None
        return entry

    def set(
        self,
        city_name: str,
        lat: float,
        lon: float,
        weather_data: dict[str, Any],
    ) -> None:
        """Upsert weather data for a city with the current UTC timestamp."""
        key = _normalize_city(city_name)
        if not key:
            raise ValueError("city_name cannot be empty")

        now = _utc_now_naive()
        query = """
            INSERT INTO weather_cache (city_name, latitude, longitude, weather_data, fetched_at)
            VALUES (%s, %s, %s, %s, %s)
            ON CONFLICT (city_name) DO UPDATE SET
                latitude = EXCLUDED.latitude,
                longitude = EXCLUDED.longitude,
                weather_data = EXCLUDED.weather_data,
                fetched_at = EXCLUDED.fetched_at
        """
        with self._connect() as conn:
            conn.execute(query, (key, lat, lon, Jsonb(weather_data), now))
            conn.commit()

    def get_stale(self, city_name: str) -> CacheEntry | None:
        """Return cached weather entry regardless of age for fallback when API fails."""
        return self._fetch_row(city_name)


def _get_default_cache() -> WeatherCache:
    """Create a default WeatherCache instance from environment configuration."""
    return WeatherCache()


def get(city_name: str) -> CacheEntry | None:
    """Module-level helper returning fresh cached weather entry (< 30 min old) or None."""
    return _get_default_cache().get(city_name)


def set(
    city_name: str,
    lat: float,
    lon: float,
    weather_data: dict[str, Any],
) -> None:
    """Module-level helper upserting cached weather entry."""
    _get_default_cache().set(city_name, lat, lon, weather_data)


def get_stale(city_name: str) -> CacheEntry | None:
    """Module-level helper returning cached weather entry regardless of age."""
    return _get_default_cache().get_stale(city_name)
