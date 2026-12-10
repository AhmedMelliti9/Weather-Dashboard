# Implementation Plan — Project 07: Weather Dashboard

This plan strictly follows the rules, requirements, architecture, and task sequence defined in [project.md](project.md).

---

## 1. Scope & Strict Constraints

### Tech Stack
- **Backend:** Python 3.11+, FastAPI, `httpx` (not `requests`), PostgreSQL, `python-dotenv`
- **Frontend:** React, TypeScript, Vite, Tailwind CSS
- **External APIs:**
  - Open-Meteo Geocoding API (`https://geocoding-api.open-meteo.com/v1/search?name=Berlin&count=10&language=en&format=json`)
  - Open-Meteo Weather API (`https://open-meteo.com/en/docs`)

### Environment & Git
- **PostgreSQL URL:** `DATABASE_URL=postgresql://postgres:postgresahmed@localhost:5432/weather_dashboard`
- **GitHub Repository:** `https://github.com/AhmedMelliti9/Weather-Dashboard.git`
- Use feature branches.
- Never commit API keys or secrets; verify `.env` is listed in `.gitignore` before every push.

### Strictly Prohibited (Do NOT Use / Do NOT Implement)
- No weather API wrapper libraries (call Open-Meteo directly with `httpx`).
- No HTTP retry libraries (implement retry logic manually).
- No Docker.
- No Authentication.
- No multiple weather API providers.
- No full circuit-breaker implementation (document the concept in `README.md` only).

---

## 2. Project Structure

```text
07-external-api-reliability/
├── README.md
├── requirements.txt
├── .env.example
├── .gitignore
├── frontend/
│   ├── package.json
│   ├── vite.config.ts
│   └── src/
│       ├── App.tsx
│       ├── components/
│       │   ├── CitySearch.tsx
│       │   ├── WeatherCard.tsx
│       │   └── ForecastRow.tsx
│       └── api/
│           └── weather.ts
└── backend/
    └── app/
        ├── main.py
        ├── clients/
        │   ├── weather_client.py
        │   └── mock_weather_client.py
        ├── cache/
        │   └── weather_cache.py
        ├── models/
        │   └── weather.py
        ├── routes/
        │   └── weather.py
        ├── services/
        │   └── weather_service.py
        └── tests/
            ├── conftest.py
            └── test_weather.py
```

**Architectural Rule:** All external API call logic (retry logic, timeout configuration, and response parsing) lives in `backend/app/clients/weather_client.py`. The service layer must never call `httpx` directly.

---

## 3. Requirements Traceability

### Functional Requirements
- **FR-01:** Users can search for a city by name.
- **FR-02:** Dashboard displays current weather: temperature, wind speed, weather code.
- **FR-03:** Dashboard displays a 5-day forecast.
- **FR-04:** Weather data for a city is cached in PostgreSQL for 30 minutes.
- **FR-05:** If cached data exists and is < 30 minutes old, return it without calling the external API.
- **FR-06:** If the external API fails, return the most recent cached data (even if stale) with a warning.
- **FR-07:** If no data exists (cache miss + API failure), return a clear error.
- **FR-08:** Frontend displays data age (e.g., `"Updated 5 minutes ago"` or `"Showing cached data from 2 hours ago"`).
- **FR-09:** UI clearly communicates when fresh data could not be retrieved.

### Non-Functional Requirements
- **NFR-01:** Configurable timeout on all outbound HTTP requests (default: 5 seconds).
- **NFR-02:** Transient failures retried with exponential backoff + jitter (max 3 attempts).
- **NFR-03:** Permanent failures (`400`, `401`, `403`, `404`, malformed response) are never retried.
- **NFR-04:** Every external API call is logged with URL, attempt number, status code, and duration.
- **NFR-05:** System never crashes due to a malformed external API response.
- **NFR-06:** Rate limit responses (`HTTP 429`) wait for the `Retry-After` period (default 60s) and retry, counting as one attempt.

---

## 4. Step-by-Step Implementation Tasks

### Task 1 — Set Up the Project
1. Initialize the repository structure for `backend/` and `frontend/` according to Section 2.
2. Create `requirements.txt`, `.env.example`, and `.gitignore` (ensuring `.env` is ignored).
3. Configure local `.env` with `DATABASE_URL=postgresql://postgres:postgresahmed@localhost:5432/weather_dashboard` and configurable HTTP timeout (default `5.0`).
4. Set up the PostgreSQL `weather_cache` table:
   ```sql
   CREATE TABLE weather_cache (
       city_name TEXT PRIMARY KEY,
       latitude NUMERIC,
       longitude NUMERIC,
       weather_data JSONB,
       fetched_at TIMESTAMP NOT NULL
   );
   ```
5. Initialize the React + TypeScript + Vite + Tailwind CSS project inside `frontend/`.
- **Commit:** `"chore: initialize project and weather cache schema"`

---

### Task 2 — Build the Weather Client
In `backend/app/clients/weather_client.py`:
1. Implement `geocode_city(city_name)` calling the Open-Meteo Geocoding API and returning `(lat, lon)`.
2. Implement `fetch_weather(lat, lon)` calling the Open-Meteo Weather API and returning parsed current weather (temperature, wind speed, weather code) and 5-day forecast data.
3. Enforce a configurable timeout (default `5.0` seconds) on every `httpx` call.
4. Implement error classification and custom exceptions:
   - `PermanentAPIError`: HTTP `400`, `401`, `403`, `404`, city not found, and malformed JSON/response (raise immediately, do not retry; log truncated response body on parse error).
   - `TransientAPIError`: HTTP `500`, `502`, `503`, `504`, connection timeout, read timeout, connection refused (retry up to max 3 attempts).
   - HTTP `429`: wait for `Retry-After` header value (default `60` seconds), count as one attempt, then retry.
5. Implement manual retry loop with exponential backoff and jitter:
   - Max attempts: `3`.
   - Formula: `wait_seconds = base_delay * (2 ** (attempt - 1)) + random.uniform(0, 0.5)` (base delays: 1s after attempt 1, 2s after attempt 2; raise after attempt 3 fails).
   - Only retry idempotent `GET` calls.
6. Defensively parse all external API responses using `.get(...)` so missing or unexpected fields never crash the server.
7. Log every attempt with URL (stripped of any secrets), attempt number, status code, and duration.
- **Commit:** `"feat: implement weather client with retry and timeout"`

---

### Task 3 — Build the Cache Layer
In `backend/app/cache/weather_cache.py`:
1. Implement `get(city_name)` — returns cached entry if `fetched_at` is less than 30 minutes old, otherwise `None`.
2. Implement `set(city_name, lat, lon, weather_data)` — upserts the city row in `weather_cache` with the current timestamp.
3. Implement `get_stale(city_name)` — returns cached entry regardless of age for fallback when the external API fails.
- **Commit:** `"feat: implement weather cache with PostgreSQL"`

---

### Task 4 — Build the Service Layer
In `backend/app/models/weather.py` and `backend/app/services/weather_service.py`:
1. Define `WeatherResult` (with `data`, `source`, `age_seconds`) and `WeatherUnavailableError`.
2. Implement `get_weather(city_name: str) -> WeatherResult`:
   - Step 1: Check `cache.get(city_name)`. If present, return `WeatherResult(data=cached, source="cache", age_seconds=...)`.
   - Step 2: Call `client.geocode_city(city_name)` and `client.fetch_weather(lat, lon)`, store via `cache.set(city_name, lat, lon, weather)`, and return `WeatherResult(data=weather, source="api", age_seconds=0)`.
   - Step 3: On `PermanentAPIError`, re-raise immediately (do not fall back to cache).
   - Step 4: On `TransientAPIError`, check `cache.get_stale(city_name)`:
     - If stale cache exists, return `WeatherResult(data=stale.data, source="stale_cache", age_seconds=...)`.
     - Otherwise, raise `WeatherUnavailableError("Weather service unavailable and no cached data exists")`.
- **Commit:** `"feat: implement weather service with cache fallback"`

---

### Task 5 — Build the API Route
In `backend/app/routes/weather.py` and `backend/app/main.py`:
1. Implement `GET /weather?city=<city_name>`.
2. Map outcomes strictly to client responses:
   - `200`: weather data + `source` (`"api"`, `"cache"`, or `"stale_cache"`) + data age.
   - `404`: `"City '<XYZ>' not found"` when city is not found.
   - `503`: `"Weather service temporarily unavailable"` when weather is unavailable and no cache exists.
3. Never expose external API error messages, retry counts, or internal exception details to the client.
- **Commit:** `"feat: implement weather API route"`

---

### Task 6 — Build the Frontend
In `frontend/src/`:
1. `api/weather.ts` — fetch weather data from backend `GET /weather?city=...`.
2. `components/CitySearch.tsx` — city name input with search button.
3. `components/WeatherCard.tsx` — display current temperature, weather code/conditions, wind speed, data source (fresh from API, cached, or stale), and data age (e.g., `"Updated 5 minutes ago"` / `"Showing cached data from 2 hours ago"`), with a clear warning when fresh data could not be retrieved.
4. `components/ForecastRow.tsx` — display a single day in the 5-day forecast.
5. `App.tsx` — compose search, current weather card, 5-day forecast list, and clear error/unavailable messages (404 / 503).
- **Commit:** `"feat: implement weather dashboard frontend"`

---

### Task 7 — Test Failure Scenarios
In `backend/app/clients/mock_weather_client.py`, `backend/app/tests/conftest.py`, and `backend/app/tests/test_weather.py`:
1. Implement `mock_weather_client.py` configurable to:
   - Return success
   - Return HTTP `500` on the first N attempts, then succeed
   - Return HTTP `429` with a `Retry-After` header
   - Time out
   - Return malformed JSON
2. Write unit tests using the mock client verifying:
   - `500` on attempt 1 is retried and eventually succeeds
   - `400` (permanent error) is not retried
   - Backoff timing: second attempt waits longer than first
   - Max retries (`3`) exhausted raises the correct error
   - `429` handling waits and retries
   - Malformed response raises `PermanentAPIError`
   - Stale cache response is returned when the API is down
   - `WeatherUnavailableError` is raised when both API and cache fail
3. Add optional real-API integration tests marked with `@pytest.mark.slow` (e.g., `test_real_geocode`).
- **Commit:** `"test: add failure scenario tests for weather client and service"`

---

### Task 8 — Structured Logging
1. Emit structured JSON logs for every external API call:
   ```json
   {
     "timestamp": "2024-01-15T10:30:00Z",
     "event": "external_api_call",
     "url": "https://api.open-meteo.com/...",
     "attempt": 1,
     "status_code": 500,
     "duration_ms": 1240,
     "success": false,
     "error": "transient_error"
   }
   ```
2. Log the final outcome for each request:
   - Total number of attempts made (informational, not logged as an error)
   - Whether the result came from the API or cache
3. Strip any secrets from URLs before logging.
- **Commit:** `"feat: add structured logging for external API calls"`

---

## 5. Documentation (`README.md`)

Write `README.md` covering:
- Setup and run instructions for backend and frontend.
- Retry strategy (exponential backoff with jitter, max 3 attempts, `429` handling, idempotency rule).
- Error classification (transient vs permanent vs rate limit vs parse error).
- Circuit-breaker concept:
  - States (`Closed`, `Open`, `Half-open`).
  - Why the stale cache fallback is a simplified form of this pattern.
  - What a full circuit breaker would add.

---

## 6. Definition of Done Checklist

- [ ] All functional requirements (FR-01 through FR-09) are met
- [ ] All outbound HTTP calls have a 5-second timeout
- [ ] Transient errors are retried with exponential backoff (max 3 attempts)
- [ ] Permanent errors (4xx) are never retried
- [ ] 429 responses are handled: wait and retry
- [ ] Stale cache is returned when API fails and cache exists
- [ ] 503 is returned when both API and cache are unavailable
- [ ] Structured logs record every API call with attempt, status, duration
- [ ] Malformed API responses do not crash the server
- [ ] Failure scenario tests pass using mock client
- [ ] Frontend displays data source and age
- [ ] README explains the retry strategy, circuit-breaker concept, and error classification
- [ ] Debugging exercise completed and answers written
