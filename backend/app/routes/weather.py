from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException, Query

from backend.app.clients.weather_client import PermanentAPIError
from backend.app.models.weather import WeatherResult, WeatherUnavailableError
from backend.app.routes.rate_limiter import enforce_rate_limit
from backend.app.services.weather_service import WeatherService

logger = logging.getLogger(__name__)

router = APIRouter(tags=["weather"])


def get_weather_service() -> WeatherService:
    """Dependency provider for WeatherService."""
    return WeatherService()


@router.get(
    "/weather",
    response_model=WeatherResult,
    dependencies=[Depends(enforce_rate_limit)],
)
def get_weather(
    city: str = Query(..., min_length=1, description="City name to look up"),
    refresh: bool = Query(False, description="Force fresh API call even if cache is valid"),
    service: WeatherService = Depends(get_weather_service),
) -> WeatherResult:
    """Fetch current weather and 5-day forecast for the requested city."""
    cleaned_city = city.strip()
    if not cleaned_city:
        raise HTTPException(status_code=400, detail="City name cannot be empty")

    try:
        return service.get_weather(cleaned_city, force_refresh=refresh)
    except PermanentAPIError as exc:
        if exc.status_code == 404 or "not found" in str(exc).lower():
            raise HTTPException(status_code=404, detail=f"City '{cleaned_city}' not found") from exc
        logger.warning("Permanent external API error for city lookup: %s", exc)
        raise HTTPException(status_code=503, detail="Weather service temporarily unavailable") from exc
    except WeatherUnavailableError as exc:
        raise HTTPException(status_code=503, detail="Weather service temporarily unavailable") from exc
    except Exception as exc:
        logger.exception("Unexpected error during weather lookup")
        raise HTTPException(status_code=503, detail="Weather service temporarily unavailable") from exc
