from __future__ import annotations

from typing import Literal

import httpx

from backend.app.clients.weather_client import WeatherClient

MockScenario = Literal[
    "success",
    "fail_n_500",
    "always_500",
    "400",
    "429",
    "timeout",
    "malformed_json",
]

DEFAULT_GEOCODE_PAYLOAD = {
    "results": [
        {
            "name": "London",
            "latitude": 51.5074,
            "longitude": -0.1278,
        }
    ]
}

DEFAULT_WEATHER_PAYLOAD = {
    "current": {
        "temperature_2m": 16.5,
        "wind_speed_10m": 12.0,
        "weather_code": 2,
    },
    "daily": {
        "time": [
            "2026-12-10",
            "2026-12-11",
            "2026-12-12",
            "2026-12-13",
            "2026-12-14",
        ],
        "weather_code": [2, 3, 61, 1, 0],
        "temperature_2m_max": [17.0, 15.0, 13.0, 14.0, 16.0],
        "temperature_2m_min": [9.0, 8.0, 7.0, 6.0, 8.0],
    },
}


class MockWeatherClient(WeatherClient):
    """Configurable mock WeatherClient backed by httpx.MockTransport for failure testing."""

    def __init__(
        self,
        scenario: MockScenario = "success",
        fail_attempts: int = 1,
        retry_after: str = "2",
        timeout_seconds: float = 5.0,
        base_delay: float = 1.0,
        max_attempts: int = 3,
    ) -> None:
        self.scenario = scenario
        self.fail_attempts = fail_attempts
        self.retry_after = retry_after
        self.attempts = 0
        self.sleep_calls: list[float] = []

        transport = httpx.MockTransport(self._handle_request)
        http_client = httpx.Client(transport=transport, timeout=timeout_seconds)

        super().__init__(
            timeout_seconds=timeout_seconds,
            base_delay=base_delay,
            max_attempts=max_attempts,
            http_client=http_client,
            sleep_fn=self._record_sleep,
        )

    def _record_sleep(self, seconds: float) -> None:
        """Record backoff/retry sleep durations without actually waiting."""
        self.sleep_calls.append(seconds)

    def _success_response(self, request: httpx.Request) -> httpx.Response:
        if "geocoding-api" in str(request.url):
            return httpx.Response(200, json=DEFAULT_GEOCODE_PAYLOAD, request=request)
        return httpx.Response(200, json=DEFAULT_WEATHER_PAYLOAD, request=request)

    def _handle_request(self, request: httpx.Request) -> httpx.Response:
        self.attempts += 1

        if self.scenario == "success":
            return self._success_response(request)

        if self.scenario == "fail_n_500":
            if self.attempts <= self.fail_attempts:
                return httpx.Response(500, json={"error": "Internal Server Error"}, request=request)
            return self._success_response(request)

        if self.scenario == "always_500":
            return httpx.Response(500, json={"error": "Internal Server Error"}, request=request)

        if self.scenario == "400":
            return httpx.Response(400, json={"error": "Bad Request"}, request=request)

        if self.scenario == "429":
            if self.attempts <= self.fail_attempts:
                return httpx.Response(
                    429,
                    headers={"Retry-After": self.retry_after},
                    json={"error": "Rate limit exceeded"},
                    request=request,
                )
            return self._success_response(request)

        if self.scenario == "timeout":
            raise httpx.ReadTimeout("Simulated read timeout", request=request)

        if self.scenario == "malformed_json":
            return httpx.Response(200, text="{not valid json", request=request)

        raise ValueError(f"Unsupported mock scenario: {self.scenario}")
