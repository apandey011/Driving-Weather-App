import logging

import httpx
from fastapi import HTTPException

from ..config import settings
from .http_client import request_with_retry

logger = logging.getLogger(__name__)

DIRECTIONS_URL = "https://maps.googleapis.com/maps/api/directions/json"

client = httpx.AsyncClient(timeout=30.0)

# Directions API statuses caused by what the user entered → (HTTP status, message).
# Any other non-OK status (REQUEST_DENIED, OVER_QUERY_LIMIT, OVER_DAILY_LIMIT,
# UNKNOWN_ERROR, ...) is a problem on our side and becomes a 503.
_USER_ERRORS = {
    "NOT_FOUND": (404, "Couldn't find one of those locations. Check the spelling or pick a suggestion."),
    "ZERO_RESULTS": (404, "No driving route found between those locations."),
    "MAX_ROUTE_LENGTH_EXCEEDED": (422, "That route is too long to plan."),
    "INVALID_REQUEST": (400, "Couldn't plan that route. Check both locations and try again."),
}
SERVICE_UNAVAILABLE_MESSAGE = "The route service is unavailable right now. Please try again in a few minutes."


async def get_routes(origin: str, destination: str) -> dict:
    """Fetch all route alternatives from Google Directions API."""
    logger.info("Fetching directions: %s -> %s", origin, destination)
    response = await request_with_retry(
        client,
        "GET",
        DIRECTIONS_URL,
        params={
            "origin": origin,
            "destination": destination,
            "mode": "driving",
            "alternatives": "true",
            "key": settings.google_maps_api_key,
        },
    )
    response.raise_for_status()
    data = response.json()

    status = data.get("status")
    if status != "OK":
        if status in _USER_ERRORS:
            code, message = _USER_ERRORS[status]
            raise HTTPException(status_code=code, detail=message)
        logger.error(
            "Directions API returned %s: %s", status, data.get("error_message", "")
        )
        raise HTTPException(status_code=503, detail=SERVICE_UNAVAILABLE_MESSAGE)

    if not data["routes"]:
        raise HTTPException(status_code=404, detail=_USER_ERRORS["ZERO_RESULTS"][1])

    first_leg = data["routes"][0]["legs"][0]
    last_leg = data["routes"][0]["legs"][-1]

    routes = []
    for route in data["routes"]:
        steps = []
        for leg in route["legs"]:
            for step in leg["steps"]:
                steps.append(
                    {
                        "duration_seconds": step["duration"]["value"],
                        "distance_meters": step["distance"]["value"],
                        "start_location": step["start_location"],
                        "end_location": step["end_location"],
                        "polyline": step["polyline"]["points"],
                    }
                )

        routes.append(
            {
                "overview_polyline": route["overview_polyline"]["points"],
                "summary": route.get("summary", ""),
                "total_duration_seconds": sum(s["duration_seconds"] for s in steps),
                "total_distance_meters": sum(s["distance_meters"] for s in steps),
                "steps": steps,
            }
        )

    return {
        "origin_address": first_leg["start_address"],
        "destination_address": last_leg["end_address"],
        "routes": routes,
    }
