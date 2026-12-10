# Weather Dashboard

A weather dashboard for logistics dispatchers built with **FastAPI**, **PostgreSQL**, **httpx**, and **React + TypeScript + Vite + Tailwind CSS**. It fetches current weather conditions and a 5-day forecast from the Open-Meteo API while handling external API failures, timeouts, rate limits, and malformed responses gracefully.

---

## Setup & Run Instructions

### Prerequisites
- Python 3.11+
- Node.js 20+
- PostgreSQL

### 1. Database Setup
Create the `weather_dashboard` database and `weather_cache` table:

```sql
CREATE TABLE weather_cache (
    city_name TEXT PRIMARY KEY,
    latitude NUMERIC,
    longitude NUMERIC,
    weather_data JSONB,
    fetched_at TIMESTAMP NOT NULL
);
```

### 2. Environment Variables
Create a `.env` file in the project root:

```env
DATABASE_URL=postgresql://<user>:<password>@localhost:5432/weather_dashboard
HTTP_TIMEOUT_SECONDS=5.0
```

### 3. Backend Setup & Run
```bash
python -m venv .venv
# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

uvicorn backend.app.main:app --reload --port 8000
```

### 4. Frontend Setup & Run
```bash
cd frontend
npm install
npm run dev
```

Open the dashboard at `http://localhost:5173`.

### 5. Running Tests
Run unit tests (using `MockWeatherClient`, no network required):
```bash
python -m pytest -v -m "not slow" backend/app/tests/test_weather.py
```

Run optional live-API integration tests:
```bash
python -m pytest -v -m "slow" backend/app/tests/test_weather.py
```

---

## Retry Strategy

All outbound HTTP requests to Open-Meteo live in `backend/app/clients/weather_client.py` and enforce a configurable timeout (default `5.0` seconds).

- **Maximum Attempts:** `3` attempts. The client never retries indefinitely.
- **Exponential Backoff with Jitter:** Between transient failures, the client waits:
  ```python
  wait_seconds = base_delay * (2 ** (attempt - 1)) + random.uniform(0, 0.5)
  ```
  - After attempt 1: ~1s–1.5s
  - After attempt 2: ~2s–2.5s
  - Random jitter prevents synchronized retry storms when many clients recover at the same time.
- **HTTP 429 (Rate Limiting):** When a `429` response is received, the client reads the `Retry-After` header (defaulting to `60` seconds if missing or invalid), waits for that duration, counts it as one attempt, and retries.
- **Idempotency Rule:** Only operations that are safe to repeat (`GET` weather lookups) are retried. Non-idempotent operations such as `POST` resource creation can create duplicates if retried blindly.

---

## Error Classification

Every external API failure is classified before deciding how to handle it:

| Error Type | Examples | Handling |
|---|---|---|
| **Transient API error** | HTTP `500`, `502`, `503`, `504`, connection/read timeout, connection refused | Retry with exponential backoff + jitter (max 3 attempts); fall back to stale cache if available |
| **Permanent API error** | HTTP `400`, `401`, `403`, `404`, city not found | Raise `PermanentAPIError` immediately; do not retry and do not fall back to cache |
| **Rate limit** | HTTP `429` | Wait for `Retry-After` period (default 60s), then retry |
| **Parse error** | Malformed JSON or missing/unexpected fields | Log truncated response body and raise `PermanentAPIError` without retrying; never crash the server |
| **Cache miss + API failure** | External API unavailable and no cached entry exists | Raise `WeatherUnavailableError` and return HTTP `503` with a clear, safe message |

Internal exception details, external API error messages, and retry counts are logged in structured JSON logs and are never exposed to the frontend client.

---

## Circuit-Breaker Concept

A **circuit breaker** prevents an application from repeatedly calling a failing external service, allowing it to fail fast and give the upstream service time to recover.

### States
- **Closed:** Normal operation; requests pass through to the external API.
- **Open:** After repeated failures, requests fail immediately without attempting the external call.
- **Half-open:** After a cooldown period, a single test request is allowed through; if it succeeds, the circuit closes again.

### Why Stale Cache Fallback Is a Simplified Form
When the external API fails (`TransientAPIError`), the service layer falls back to `cache.get_stale(city_name)` and serves the most recent cached weather data with `source: "stale_cache"` and a warning. Fresh cache hits (< 30 minutes) also avoid calling the external API altogether. Together, caching and stale-cache fallback shield users from upstream outages.

### What a Full Circuit Breaker Would Add
- **Failure-rate / consecutive-failure tracking** across all requests in a shared state.
- **Automatic fail-fast (`Open` state):** Skipping the 3 retry attempts and 5-second timeouts completely while the upstream API is known to be down, immediately serving stale cache (or `503`) in milliseconds.
- **Timed recovery (`Half-open` state):** Periodically probing the external API with a single request to automatically restore normal traffic once Open-Meteo recovers.
