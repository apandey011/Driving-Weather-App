import logging
from datetime import datetime, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import httpx
from fastapi import APIRouter, HTTPException, Request

from .config import settings
from .models import RouteRequest, RouteWithWeather, MultiRouteResponse
from .rate_limit import limiter
from .services.cache import route_cache
from .services.directions import get_routes
from .services.sampling import sample_route_points
from .services.scoring import score_routes
from .services.weather import get_timezone, get_weather_for_waypoints, weather_time_key

logger = logging.getLogger(__name__)

router = APIRouter()

# "Leave now" requests share cached results within this window.
NOW_CACHE_BUCKET_SECONDS = 5 * 60


def _departure_cache_key(payload: RouteRequest, now: datetime) -> str:
    """Departure part of the cache key, exact to the minute."""
    if payload.departure_local is not None:
        return "local:" + payload.departure_local.strftime("%Y-%m-%dT%H:%M")
    if payload.departure_time is not None:
        utc = payload.departure_time.astimezone(timezone.utc)
        return "utc:" + utc.strftime("%Y-%m-%dT%H:%M")
    bucket = int(now.timestamp()) // NOW_CACHE_BUCKET_SECONDS
    return f"now:{bucket}"


def _resolve_departure(payload: RouteRequest, origin_tz: str | None, now: datetime) -> datetime:
    """The departure moment: departure_local read in the origin's time zone,
    else departure_time, else now."""
    if payload.departure_local is not None:
        if origin_tz:
            try:
                return payload.departure_local.replace(tzinfo=ZoneInfo(origin_tz))
            except ZoneInfoNotFoundError:
                logger.warning("Unknown time zone %s; ignoring departure_local zone", origin_tz)
        if payload.departure_time is not None:
            return payload.departure_time
        logger.warning("Origin time zone unknown; reading departure_local as UTC")
        return payload.departure_local.replace(tzinfo=timezone.utc)
    return payload.departure_time or now


@router.post("/api/route-weather", response_model=MultiRouteResponse)
@limiter.limit(settings.route_weather_rate_limit)
async def route_weather(request: Request, payload: RouteRequest):
    now = datetime.now(timezone.utc)
    cache_key = route_cache.make_key(
        payload.origin, payload.destination, _departure_cache_key(payload, now)
    )
    cached = route_cache.get(cache_key)
    if cached:
        return cached

    try:
        routes_data = await get_routes(payload.origin, payload.destination)
        first_steps = routes_data["routes"][0]["steps"]
        origin = first_steps[0]["start_location"] if first_steps else None
        origin_tz = await get_timezone(origin["lat"], origin["lng"]) if origin else None
        departure = _resolve_departure(payload, origin_tz, now)

        # Sample waypoints for each route
        all_route_waypoints = []
        for route in routes_data["routes"]:
            waypoints = sample_route_points(route["steps"], departure)
            all_route_waypoints.append(waypoints)

        # Deduplicate weather calls across routes.
        # Routes often overlap, so many waypoints share nearly identical
        # locations and times. Key by (lat rounded to 2dp, lng rounded to
        # 2dp, forecast hours used) — ~1.1 km resolution.
        unique_weather = {}  # key → waypoint (representative)
        for waypoints in all_route_waypoints:
            for wp in waypoints:
                key = (
                    round(wp.location.lat, 2),
                    round(wp.location.lng, 2),
                    *weather_time_key(wp.estimated_time),
                )
                if key not in unique_weather:
                    unique_weather[key] = wp

        # Fetch weather for unique waypoints only
        unique_list = list(unique_weather.values())
        await get_weather_for_waypoints(unique_list)

        # Build lookup and assign weather to all waypoints
        weather_lookup = {k: wp.weather for k, wp in unique_weather.items()}
        for waypoints in all_route_waypoints:
            for wp in waypoints:
                key = (
                    round(wp.location.lat, 2),
                    round(wp.location.lng, 2),
                    *weather_time_key(wp.estimated_time),
                )
                wp.weather = weather_lookup[key]

        # Build response
        route_results = []
        for idx, (route, waypoints) in enumerate(
            zip(routes_data["routes"], all_route_waypoints)
        ):
            route_results.append(
                RouteWithWeather(
                    route_index=idx,
                    overview_polyline=route["overview_polyline"],
                    summary=route["summary"],
                    total_duration_minutes=route["total_duration_seconds"] // 60,
                    total_distance_km=round(
                        route["total_distance_meters"] / 1000, 1
                    ),
                    waypoints=waypoints,
                )
            )

        recommendation = await score_routes(route_results)

        response = MultiRouteResponse(
            origin_address=routes_data["origin_address"],
            destination_address=routes_data["destination_address"],
            origin_timezone=origin_tz,
            routes=route_results,
            recommendation=recommendation,
        )
        # Don't cache results with weather gaps (e.g. a brief Open-Meteo
        # outage), or a departure_local that couldn't be read in the origin's
        # zone (the fallback depends on the caller); retry next time instead.
        complete_weather = all(
            wp.weather is not None for r in route_results for wp in r.waypoints
        )
        departure_resolved = payload.departure_local is None or origin_tz is not None
        if complete_weather and departure_resolved:
            route_cache.set(cache_key, response)
        else:
            logger.warning(
                "Not caching route weather (complete_weather=%s, departure_resolved=%s)",
                complete_weather, departure_resolved,
            )
        return response
    except HTTPException:
        raise
    except httpx.TimeoutException:
        raise HTTPException(status_code=504, detail="External API timed out")
    except httpx.HTTPStatusError as exc:
        logger.error("Upstream API error: %s", exc.response.status_code)
        raise HTTPException(
            status_code=502,
            detail=f"Upstream API error: {exc.response.status_code}",
        )
    except Exception:
        logger.exception("Unexpected error in route_weather")
        raise HTTPException(status_code=500, detail="Internal server error")
