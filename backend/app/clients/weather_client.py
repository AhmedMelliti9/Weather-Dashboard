from __future__ import annotations

from datetime import datetime, timezone
import json
import logging
import os
import random
import time
from typing import Any, Callable
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

from dotenv import load_dotenv
import httpx

load_dotenv()

logger = logging.getLogger(__name__)

GEOCODING_API_URL = "https://geocoding-api.open-meteo.com/v1/search"
WEATHER_API_URL = "https://api.open-meteo.com/v1/forecast"

TRANSIENT_STATUS_CODES = {500, 502, 503, 504}
PERMANENT_STATUS_CODES = {400, 401, 403, 404}
SENSITIVE_QUERY_KEYS = {"api_key", "apikey", "key", "token", "secret", "password"}
MAX_LOG_BODY_LENGTH = 500


class PermanentAPIError(Exception):
    """Raised for non-retriable API errors (4xx, city not found, malformed response)."""

    def __init__(self, message: str, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


class TransientAPIError(Exception):
    """Raised for retriable API errors (5xx, timeouts, connection failures, 429 exhaustion)."""


def _sanitize_url(url: str) -> str:
    """Strip sensitive query parameters from a URL before logging."""
    parsed = urlparse(url)
    if not parsed.query:
        return url
    filtered_params = [
        (k, "***" if k.lower() in SENSITIVE_QUERY_KEYS else v)
        for k, v in parse_qsl(parsed.query, keep_blank_values=True)
    ]
    return urlunparse(parsed._replace(query=urlencode(filtered_params)))


def _parse_retry_after(header_value: str | None, default_seconds: float = 60.0) -> float:
    """Parse numeric Retry-After header value, falling back to default_seconds."""
    if not header_value:
        return default_seconds
    try:
        parsed = float(header_value.strip())
        return parsed if parsed >= 0 else default_seconds
    except ValueError:
        return default_seconds


def _log_api_attempt(
    url: str,
    attempt: int,
    status_code: int | None,
    duration_ms: int,
    success: bool,
    error: str | None = None,
) -> None:
    """Emit a structured JSON log entry for a single external API attempt."""
    payload: dict[str, Any] = {
        "timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "event": "external_api_call",
        "url": _sanitize_url(url),
        "attempt": attempt,
        "status_code": status_code,
        "duration_ms": duration_ms,
        "success": success,
    }
    if error is not None:
        payload["error"] = error
    logger.info(json.dumps(payload))


def _log_api_outcome(url: str, attempts: int, success: bool) -> None:
    """Emit an informational structured JSON log for the final API call outcome."""
    logger.info(
        json.dumps(
            {
                "timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "event": "external_api_outcome",
                "url": _sanitize_url(url),
                "attempts": attempts,
                "source": "api",
                "success": success,
            }
        )
    )


class WeatherClient:
    """HTTP client for Open-Meteo APIs with timeout, retry, backoff, and defensive parsing."""

    def __init__(
        self,
        timeout_seconds: float | None = None,
        base_delay: float = 1.0,
        max_attempts: int = 3,
        http_client: httpx.Client | None = None,
        sleep_fn: Callable[[float], None] = time.sleep,
    ) -> None:
        env_timeout = os.getenv("HTTP_TIMEOUT_SECONDS", "5.0")
        self.timeout_seconds = timeout_seconds if timeout_seconds is not None else float(env_timeout)
        self.base_delay = base_delay
        self.max_attempts = max_attempts
        self._http_client = http_client
        self._sleep = sleep_fn

    def _backoff_with_jitter(self, attempt: int) -> float:
        """Compute exponential backoff delay with random jitter."""
        return self.base_delay * (2 ** (attempt - 1)) + random.uniform(0.0, 0.5)

    def _execute_get(self, url: str, params: dict[str, Any]) -> dict[str, Any]:
        """Execute an idempotent GET request with timeout, classification, and retries."""
        owns_client = self._http_client is None
        client = self._http_client or httpx.Client(timeout=self.timeout_seconds)

        try:
            for attempt in range(1, self.max_attempts + 1):
                start = time.monotonic()
                status_code: int | None = None
                try:
                    response = client.get(url, params=params, timeout=self.timeout_seconds)
                    status_code = response.status_code
                    duration_ms = int((time.monotonic() - start) * 1000)
                    logged_url = str(response.request.url) if response.request else url

                    if status_code == 200:
                        data = self._parse_json_response(response, logged_url, attempt, duration_ms)
                        _log_api_attempt(logged_url, attempt, status_code, duration_ms, success=True)
                        _log_api_outcome(logged_url, attempts=attempt, success=True)
                        return data

                    if status_code == 429:
                        _log_api_attempt(
                            logged_url,
                            attempt,
                            status_code,
                            duration_ms,
                            success=False,
                            error="rate_limited",
                        )
                        if attempt >= self.max_attempts:
                            _log_api_outcome(logged_url, attempts=attempt, success=False)
                            raise TransientAPIError("Rate limit exceeded after max retries")
                        retry_after = _parse_retry_after(response.headers.get("Retry-After"))
                        self._sleep(retry_after)
                        continue

                    if status_code in PERMANENT_STATUS_CODES or (400 <= status_code < 500):
                        _log_api_attempt(
                            logged_url,
                            attempt,
                            status_code,
                            duration_ms,
                            success=False,
                            error="permanent_error",
                        )
                        _log_api_outcome(logged_url, attempts=attempt, success=False)
                        raise PermanentAPIError(
                            f"External API returned permanent status {status_code}",
                            status_code=status_code,
                        )

                    if status_code in TRANSIENT_STATUS_CODES or status_code >= 500:
                        _log_api_attempt(
                            logged_url,
                            attempt,
                            status_code,
                            duration_ms,
                            success=False,
                            error="transient_error",
                        )
                        if attempt >= self.max_attempts:
                            _log_api_outcome(logged_url, attempts=attempt, success=False)
                            raise TransientAPIError("Max retries exceeded")
                        self._sleep(self._backoff_with_jitter(attempt))
                        continue

                    _log_api_attempt(
                        logged_url,
                        attempt,
                        status_code,
                        duration_ms,
                        success=False,
                        error="unexpected_status",
                    )
                    _log_api_outcome(logged_url, attempts=attempt, success=False)
                    raise PermanentAPIError(
                        f"Unexpected HTTP status {status_code}",
                        status_code=status_code,
                    )

                except (httpx.TimeoutException, httpx.ConnectError, httpx.NetworkError) as exc:
                    duration_ms = int((time.monotonic() - start) * 1000)
                    _log_api_attempt(
                        url,
                        attempt,
                        status_code,
                        duration_ms,
                        success=False,
                        error="transient_error",
                    )
                    if attempt >= self.max_attempts:
                        _log_api_outcome(url, attempts=attempt, success=False)
                        raise TransientAPIError("Max retries exceeded") from exc
                    self._sleep(self._backoff_with_jitter(attempt))
                except httpx.HTTPError as exc:
                    duration_ms = int((time.monotonic() - start) * 1000)
                    _log_api_attempt(
                        url,
                        attempt,
                        status_code,
                        duration_ms,
                        success=False,
                        error="http_error",
                    )
                    raise PermanentAPIError(f"HTTP client error: {exc}") from exc

            raise TransientAPIError("Max retries exceeded")
        finally:
            if owns_client:
                client.close()

    def _parse_json_response(
        self,
        response: httpx.Response,
        logged_url: str,
        attempt: int,
        duration_ms: int,
    ) -> dict[str, Any]:
        """Parse JSON response defensively, raising PermanentAPIError on malformed payloads."""
        try:
            payload = response.json()
        except ValueError as exc:
            truncated_body = (response.text or "")[:MAX_LOG_BODY_LENGTH]
            _log_api_attempt(
                logged_url,
                attempt,
                response.status_code,
                duration_ms,
                success=False,
                error="parse_error",
            )
            logger.warning("Malformed JSON response body (truncated): %s", truncated_body)
            raise PermanentAPIError("Malformed JSON response from weather API") from exc

        if not isinstance(payload, dict):
            truncated_body = (response.text or "")[:MAX_LOG_BODY_LENGTH]
            _log_api_attempt(
                logged_url,
                attempt,
                response.status_code,
                duration_ms,
                success=False,
                error="parse_error",
            )
            logger.warning("Unexpected JSON root type (truncated): %s", truncated_body)
            raise PermanentAPIError("Unexpected response shape from weather API")

        return payload

    def geocode_city(self, city_name: str) -> tuple[float, float]:
        """Resolve a city name to (latitude, longitude) using Open-Meteo Geocoding API."""
        cleaned_city = city_name.strip()
        if not cleaned_city:
            raise PermanentAPIError("City name cannot be empty", status_code=400)

        data = self._execute_get(
            GEOCODING_API_URL,
            params={
                "name": cleaned_city,
                "count": 10,
                "language": "en",
                "format": "json",
            },
        )

        results = data.get("results")
        if not isinstance(results, list) or len(results) == 0:
            raise PermanentAPIError(f"City '{cleaned_city}' not found", status_code=404)

        first = results[0]
        if not isinstance(first, dict):
            raise PermanentAPIError("Malformed geocoding result entry")

        lat = first.get("latitude")
        lon = first.get("longitude")
        if not isinstance(lat, (int, float)) or not isinstance(lon, (int, float)):
            raise PermanentAPIError("Malformed geocoding coordinates")

        return float(lat), float(lon)

    def fetch_weather(self, lat: float, lon: float) -> dict[str, Any]:
        """Fetch and defensively parse current weather and 5-day forecast from Open-Meteo."""
        data = self._execute_get(
            WEATHER_API_URL,
            params={
                "latitude": lat,
                "longitude": lon,
                "current": "temperature_2m,wind_speed_10m,weather_code",
                "daily": "weather_code,temperature_2m_max,temperature_2m_min",
                "forecast_days": 5,
                "timezone": "auto",
            },
        )

        current = data.get("current")
        if not isinstance(current, dict):
            raise PermanentAPIError("Malformed weather response: missing current section")

        temperature = current.get("temperature_2m")
        wind_speed = current.get("wind_speed_10m")
        weather_code = current.get("weather_code")

        if temperature is None or wind_speed is None or weather_code is None:
            raise PermanentAPIError("Malformed weather response: missing current fields")
        if (
            not isinstance(temperature, (int, float))
            or not isinstance(wind_speed, (int, float))
            or not isinstance(weather_code, int)
        ):
            raise PermanentAPIError("Malformed weather response: invalid current field types")

        daily = data.get("daily")
        if not isinstance(daily, dict):
            raise PermanentAPIError("Malformed weather response: missing daily section")

        dates = daily.get("time")
        daily_codes = daily.get("weather_code")
        temp_max_list = daily.get("temperature_2m_max")
        temp_min_list = daily.get("temperature_2m_min")

        if not all(isinstance(lst, list) for lst in (dates, daily_codes, temp_max_list, temp_min_list)):
            raise PermanentAPIError("Malformed weather response: invalid daily forecast arrays")

        forecast: list[dict[str, Any]] = []
        for date_val, code_val, max_val, min_val in zip(dates, daily_codes, temp_max_list, temp_min_list):
            if (
                not isinstance(date_val, str)
                or not isinstance(code_val, int)
                or not isinstance(max_val, (int, float))
                or not isinstance(min_val, (int, float))
            ):
                raise PermanentAPIError("Malformed weather response: invalid forecast entry")
            forecast.append(
                {
                    "date": date_val,
                    "weather_code": code_val,
                    "temp_max": float(max_val),
                    "temp_min": float(min_val),
                }
            )
            if len(forecast) == 5:
                break

        return {
            "current": {
                "temperature": float(temperature),
                "wind_speed": float(wind_speed),
                "weather_code": weather_code,
            },
            "forecast": forecast,
        }


_default_client = WeatherClient()


def geocode_city(city_name: str) -> tuple[float, float]:
    """Module-level helper calling the default WeatherClient.geocode_city."""
    return _default_client.geocode_city(city_name)


def fetch_weather(lat: float, lon: float) -> dict[str, Any]:
    """Module-level helper calling the default WeatherClient.fetch_weather."""
    return _default_client.fetch_weather(lat, lon)
