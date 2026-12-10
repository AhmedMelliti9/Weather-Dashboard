from __future__ import annotations

from collections import defaultdict, deque
import math
import time

from fastapi import HTTPException, Request


class RateLimiter:
    """In-memory sliding-window rate limiter keyed by client IP."""

    def __init__(self, max_requests: int = 60, window_seconds: int = 60) -> None:
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._requests: dict[str, deque[float]] = defaultdict(deque)

    def check(self, key: str) -> None:
        """Record a request for key or raise HTTP 429 if the window limit is exceeded."""
        now = time.monotonic()
        cutoff = now - self.window_seconds
        timestamps = self._requests[key]

        while timestamps and timestamps[0] <= cutoff:
            timestamps.popleft()

        if len(timestamps) >= self.max_requests:
            retry_after = max(1, math.ceil(self.window_seconds - (now - timestamps[0])))
            raise HTTPException(
                status_code=429,
                detail="Rate limit exceeded. Please try again later.",
                headers={"Retry-After": str(retry_after)},
            )

        timestamps.append(now)

    def reset(self) -> None:
        """Clear all recorded request timestamps."""
        self._requests.clear()


default_rate_limiter = RateLimiter(max_requests=60, window_seconds=60)


def enforce_rate_limit(request: Request) -> None:
    """FastAPI dependency enforcing the default per-IP rate limit."""
    client_ip = request.client.host if request.client else "unknown"
    default_rate_limiter.check(client_ip)
