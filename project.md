# Project 07 — Weather Dashboard


## Learning Objectives

By the end of this project you will be able to:

- Call an external HTTP API from a backend service
- Set and enforce timeouts on outbound HTTP requests
- Classify errors: transient (retriable) vs permanent (non-retriable)
- Implement retry logic with exponential backoff
- Understand and implement a maximum retry limit
- Understand why some operations must not be retried
- Understand idempotency and identify when it applies
- Implement a simple circuit-breaker concept
- Handle malformed or unexpected API responses defensively
- Write structured logs that are useful for debugging failures
- Build a React frontend that displays data fetched from an external source via your backend

---

## Problem Statement

A logistics company has field teams working across multiple cities. They want a web dashboard that shows current weather conditions and a 5-day forecast for any city, so dispatchers can make routing decisions.

You will build:

1. A FastAPI backend that fetches weather data from a public weather API and caches results in PostgreSQL
2. A React frontend that allows dispatchers to search cities and view weather data

The external weather API has the following known characteristics:

- Occasionally returns 500 errors (transient failures)
- Occasionally times out under load
- Has a rate limit of 60 requests per minute
- Returns inconsistent response shapes between API versions
- Is sometimes completely unavailable

Your backend must handle all of these scenarios gracefully.

---

## External API

Use the **Open-Meteo API** (`https://open-meteo.com/`):

- It is free and requires no API key for basic use
- It provides current weather and forecasts
- Documentation: `https://open-meteo.com/en/docs`

You will need to geocode city names to latitude/longitude coordinates first. Use the **Open-Meteo Geocoding API** (`https://geocoding-api.open-meteo.com/`).

Both are free and require no account.

---

## Functional Requirements

```
FR-01: Users can search for a city by name.
FR-02: The dashboard displays current weather for the searched city: temperature, wind speed, weather code.
FR-03: The dashboard displays a 5-day forecast.
FR-04: Weather data for a city is cached in PostgreSQL for 30 minutes.
FR-05: If cached data exists and is less than 30 minutes old, the backend returns it without calling the external API.
FR-06: If the external API fails, the backend returns the most recent cached data (even if stale) with a warning.
FR-07: If no data exists (cache miss and API failure), the API returns a clear error.
FR-08: The frontend displays the data age: "Updated 5 minutes ago" or "Showing cached data from 2 hours ago".
FR-09: The UI clearly communicates when fresh data could not be retrieved.
```

---

## Non-Functional Requirements

```
NFR-01: All outbound HTTP requests have a configurable timeout (default: 5 seconds).
NFR-02: Transient failures are retried with exponential backoff (max 3 attempts).
NFR-03: Permanent failures (400, 401, 404) are never retried.
NFR-04: Every external API call is logged with: URL, attempt number, status code, duration.
NFR-05: The system never crashes due to a malformed external API response.
NFR-06: Rate limit responses (HTTP 429) are handled: wait and retry after the retry-after period.
```

---

## Technical Requirements

### Backend:

- Python 3.11+
- FastAPI
- `httpx` for outbound HTTP (not `requests`) — httpx supports timeouts and async natively
- PostgreSQL for caching weather data
- `python-dotenv`

### Frontend:

- React
- TypeScript
- Vite
- Tailwind CSS

### You must NOT use:

- A weather API wrapper library — call the API directly with httpx
- An HTTP retry library — implement retry logic yourself
- Docker

---

## Understanding Failure Modes

Before writing any code, understand the failure taxonomy for external API calls:

### Transient Failures (may succeed if retried)

| Failure | Cause | Should Retry? |
|---|---|---|
| HTTP 500 | Server error, may be temporary | Yes |
| HTTP 502 / 503 / 504 | Gateway/upstream error | Yes |
| Connection timeout | Network congestion | Yes |
| Read timeout | Server slow to respond | Yes |
| Connection refused | Service temporarily down | Yes (with limit) |

### Permanent Failures (retrying will not help)

| Failure | Cause | Should Retry? |
|---|---|---|
| HTTP 400 | Bad request — your code is wrong | No |
| HTTP 401 | Unauthorized — fix credentials | No |
| HTTP 403 | Forbidden | No |
| HTTP 404 | Resource does not exist | No |
| Malformed response | API returned garbage | No |

### Rate Limiting (429)

A 429 means the API is telling you to slow down. Retrying immediately makes it worse. You must wait.

---

## Retry Logic Specification

Implement this retry behavior:

```
attempt 1: call API
  if success: return result
  if permanent failure: raise immediately, do NOT retry
  if transient failure:
    wait 1 second
attempt 2: call API
  if success: return result
  if permanent failure: raise immediately
  if transient failure:
    wait 2 seconds
attempt 3: call API
  if success: return result
  if failure: raise "max retries exceeded"

if 429 received at any point:
  wait for the retry-after header value (or default 60 seconds)
  count as one attempt
```

**Backoff formula:** `wait_seconds = base_delay * (2 ** (attempt_number - 1))`

This is exponential backoff. It prevents overwhelming a struggling service with rapid retries.

**Maximum attempts:** 3. Never retry forever.

### What is a retry storm?

If many clients all retry simultaneously after a failure, the recovering service gets flooded the moment it comes back up. This can cause it to fail again. A small random jitter added to the backoff delay helps prevent synchronized retries.

Add jitter: `wait_seconds = base_delay * (2 ** (attempt - 1)) + random.uniform(0, 0.5)`

---

## Suggested Project Structure

```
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
        │   └── weather_client.py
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

### Why `clients/`?

The external API call logic lives in `clients/weather_client.py`. This includes the retry logic, timeout configuration, and response parsing. The service layer never calls `httpx` directly.

---

## Implementation Tasks
postgres url : DATABASE_URL=postgresql://postgres:postgresahmed@localhost:5432/weather_dashboard
open meteo : api url ; https://geocoding-api.open-meteo.com/v1/search?name=Berlin&count=10&language=en&format=json

### Task 1 — Set Up the Project

Set up backend and frontend.

Set up PostgreSQL with a `weather_cache` table:

```sql
CREATE TABLE weather_cache (
    city_name TEXT PRIMARY KEY,
    latitude NUMERIC,
    longitude NUMERIC,
    weather_data JSONB,
    fetched_at TIMESTAMP NOT NULL
);
```

The `weather_data` column stores the raw parsed response as JSON.

Commit: `"chore: initialize project and weather cache schema"`

---

### Task 2 — Build the Weather Client

In `clients/weather_client.py`, implement:

1. `geocode_city(city_name)` — calls the Geocoding API, returns (lat, lon)
2. `fetch_weather(lat, lon)` — calls the Weather API, returns parsed weather data

Both functions must:
- Set a 5-second timeout on the httpx call
- Implement retry with exponential backoff and jitter
- Raise a `PermanentAPIError` for 4xx responses (do not retry)
- Raise a `TransientAPIError` for 5xx and timeouts (retry)
- Log every attempt with URL, attempt number, status code, and duration
- Defensively parse the response: never assume a field exists

Commit: `"feat: implement weather client with retry and timeout"`

---

### Task 3 — Build the Cache Layer

In `cache/weather_cache.py`:

- `get(city_name)` → returns cached data if less than 30 minutes old, else None
- `set(city_name, lat, lon, weather_data)` → upserts cache entry with current timestamp
- `get_stale(city_name)` → returns cached data regardless of age (for fallback)

Commit: `"feat: implement weather cache with PostgreSQL"`

---

### Task 4 — Build the Service Layer

In `services/weather_service.py`:

```python
def get_weather(city_name: str) -> WeatherResult:
    # 1. Check cache
    cached = cache.get(city_name)
    if cached:
        return WeatherResult(data=cached, source="cache", age_seconds=...)

    # 2. Call external API (with retry)
    try:
        lat, lon = client.geocode_city(city_name)
        weather = client.fetch_weather(lat, lon)
        cache.set(city_name, lat, lon, weather)
        return WeatherResult(data=weather, source="api", age_seconds=0)
    except PermanentAPIError:
        raise  # City not found, bad request — do not fall back
    except TransientAPIError:
        # API is unavailable — try stale cache
        stale = cache.get_stale(city_name)
        if stale:
            return WeatherResult(data=stale.data, source="stale_cache", age_seconds=...)
        raise WeatherUnavailableError("Weather service unavailable and no cached data exists")
```

This is the core reliability logic. Read it carefully and understand each branch.

Commit: `"feat: implement weather service with cache fallback"`

---

### Task 5 — Build the API Route

```
GET /weather?city=London
```

Returns:
- 200 with weather data and `source` field ("api", "cache", "stale_cache")
- 404 if city not found
- 503 if weather unavailable and no cache exists

Commit: `"feat: implement weather API route"`

---

### Task 6 — Build the Frontend

Build:
- `CitySearch.tsx` — city name input with search button
- `WeatherCard.tsx` — current weather display with data source and age
- `ForecastRow.tsx` — a single day in the 5-day forecast

Display clearly:
- Current temperature and conditions
- Wind speed
- The data source: fresh from API, cached, or stale
- How old the data is

Display an appropriate message when the service is unavailable.

Commit: `"feat: implement weather dashboard frontend"`

---

### Task 7 — Test Failure Scenarios

This task is about testing failure handling, not happy paths.

Create a mock weather client (`clients/mock_weather_client.py`) that you can configure to:
- Return success
- Return a 500 error on the first N attempts, then succeed
- Return a 429 with a retry-after header
- Time out
- Return malformed JSON

Write tests using the mock client that verify:
- A 500 on attempt 1 is retried and eventually succeeds
- A 400 is not retried
- Max retries are exhausted and the correct error is raised
- A stale cache response is returned when the API is down
- A WeatherUnavailableError is raised when both API and cache fail

Commit: `"test: add failure scenario tests for weather client and service"`

---

### Task 8 — Structured Logging

Ensure every external API call logs:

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

Log the final outcome:
- How many attempts were made
- Whether the result came from the API or cache

Commit: `"feat: add structured logging for external API calls"`

---

## Error Handling Requirements

### Error Classification

You must classify every error before handling it:

| Error Type | Example | Handling |
|---|---|---|
| Permanent API error | 400, 401, 404 | Raise immediately, do not retry, propagate to caller |
| Transient API error | 500, 502, 503, timeout | Retry with backoff, fall back to cache |
| Rate limit | 429 | Wait for retry-after, then retry |
| Parse error | Malformed JSON | Log with full response body (truncated), raise as permanent error |
| Cache miss + API failure | Both unavailable | Return 503 with clear message |

### What to expose to the client

| Scenario | Response to Client |
|---|---|
| City not found | 404: "City 'XYZ' not found" |
| Weather unavailable, no cache | 503: "Weather service temporarily unavailable" |
| Weather unavailable, stale cache | 200 with `source: "stale_cache"` and age |

Never expose: external API error messages, retry counts, internal exception details.

---

## Idempotency Note

Weather lookups are idempotent — calling `GET /weather?city=London` twice returns the same result (or fresher data). There is no side effect.

Compare this to creating a resource: `POST /orders` is not idempotent — calling it twice creates two orders. Retrying a POST request can create duplicates.

**Rule:** Only retry operations that are safe to repeat. GET requests are almost always safe. POST, PUT, DELETE require careful analysis.

You will encounter non-idempotent operations in Project 09.

---

## Circuit-Breaker Concept

A circuit breaker is a pattern that stops making requests to a failing service entirely for a period of time, rather than continuing to retry and failing slowly.

States:
- **Closed** (normal): requests go through
- **Open** (tripped): requests fail immediately without attempting the call
- **Half-open** (recovering): one test request is allowed through; if it succeeds, close the circuit

You do NOT need to implement a full circuit breaker this week. Instead:

1. Understand the concept
2. Explain in your README why the stale cache fallback is a simplified form of this pattern
3. Describe what a full circuit breaker would add

---

## Testing Requirements

### Unit tests (mock client)

- Retry logic: transient failures are retried, permanent are not
- Backoff timing: second attempt waits longer than first
- Max retries: exception raised after 3 failures
- 429 handling: waits and retries
- Malformed response: raises permanent error

### Integration tests (real external API, optional)

Mark these as optional/slow — they depend on network access and should not run in CI:

```python
@pytest.mark.slow
def test_real_geocode():
    ...
```

---

## Git Requirements
github repo : 'https://github.com/AhmedMelliti9/Weather-Dashboard.git'

Continue feature branches.

New concept this week: **Do not commit API keys or secrets.**

If the weather API required an API key, it would go in `.env`. Verify your `.env` is in `.gitignore` before every push.

---

## Security Requirements

**Timeout on all outbound requests**

An HTTP request with no timeout can block a thread forever. Always set a timeout.

```python
response = httpx.get(url, timeout=5.0)
```

**Validate external API responses defensively**

The external API may change. Never assume a field exists:

```python
# WRONG
temperature = response_json["current"]["temperature_2m"]

# CORRECT
temperature = response_json.get("current", {}).get("temperature_2m")
```

**Do not log sensitive data**

If the API required an API key as a query parameter, you must not log the full URL. Strip secrets before logging.

---


---

## Stretch Goals

```


Do NOT implement:
- Authentication
- Docker
- Multiple weather API providers
```

---

## Definition of Done

```
[ ] All functional requirements (FR-01 through FR-09) are met
[ ] All outbound HTTP calls have a 5-second timeout
[ ] Transient errors are retried with exponential backoff (max 3 attempts)
[ ] Permanent errors (4xx) are never retried
[ ] 429 responses are handled: wait and retry
[ ] Stale cache is returned when API fails and cache exists
[ ] 503 is returned when both API and cache are unavailable
[ ] Structured logs record every API call with attempt, status, duration
[ ] Malformed API responses do not crash the server
[ ] Failure scenario tests pass using mock client
[ ] Frontend displays data source and age
[ ] README explains the retry strategy, circuit-breaker concept, and error classification
[ ] Debugging exercise completed and answers written
```

---



### Common Mistakes

- Retrying everything including 400 errors — this wastes time and accomplishes nothing
- Setting no timeout — a single slow request can block your server
- Logging the retry count as an error — it is informational, not an error
- Not adding jitter — synchronized retries from multiple clients cause stampedes
- Treating malformed API responses as "impossible" — external APIs change without warning

