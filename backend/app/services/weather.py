import asyncio
import logging
from datetime import datetime, timedelta, timezone

import httpx

from ..models import Waypoint, WeatherData
from .http_client import request_with_retry

logger = logging.getLogger(__name__)

OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast"

HOURLY_PARAMS = [
    "temperature_2m",
    "apparent_temperature",
    "precipitation",
    "precipitation_probability",
    "weather_code",
    "wind_speed_10m",
    "relative_humidity_2m",
    "is_day",
]

WMO_CODES = {
    0: "Clear sky",
    1: "Mainly clear",
    2: "Partly cloudy",
    3: "Overcast",
    45: "Fog",
    48: "Depositing rime fog",
    51: "Light drizzle",
    53: "Moderate drizzle",
    55: "Dense drizzle",
    56: "Light freezing drizzle",
    57: "Dense freezing drizzle",
    61: "Slight rain",
    63: "Moderate rain",
    65: "Heavy rain",
    66: "Light freezing rain",
    67: "Heavy freezing rain",
    71: "Slight snow",
    73: "Moderate snow",
    75: "Heavy snow",
    77: "Snow grains",
    80: "Slight rain showers",
    81: "Moderate rain showers",
    82: "Violent rain showers",
    85: "Slight snow showers",
    86: "Heavy snow showers",
    95: "Thunderstorm",
    96: "Thunderstorm with slight hail",
    99: "Thunderstorm with heavy hail",
}


_semaphore = asyncio.Semaphore(5)

# WMO codes at or above this describe precipitation (drizzle, rain, snow,
# showers, thunderstorms). Open-Meteo reports these for the preceding hour;
# cloud and fog codes are instantaneous.
_FIRST_PRECIP_CODE = 51


def weather_time_key(t: datetime) -> tuple[datetime, bool]:
    """Group times that map to the same forecast hours (see _hour_slots)."""
    utc_time = _as_utc(t)
    return utc_time.replace(minute=0, second=0, microsecond=0), utc_time.minute >= 30


def _as_utc(t: datetime) -> datetime:
    if t.tzinfo is None:
        t = t.replace(tzinfo=timezone.utc)
    return t.astimezone(timezone.utc)


def _is_daylight(utc_time: datetime, daily: dict | None, fallback: bool | None) -> bool | None:
    """Whether the sun is up at utc_time, from Open-Meteo's daily sunrise and
    sunset (GMT). Each GMT day lists its sunrise and the sunset after it; the
    events before the first day are estimated as the same events 24 hours
    earlier (they shift by a minute or two a day). Falls back to the hourly
    is_day value when there are no usable events (e.g. polar day or night,
    reported as sunrise == sunset)."""
    try:
        sunrises = [datetime.fromisoformat(t).replace(tzinfo=timezone.utc) for t in daily["sunrise"]]
        sunsets = [datetime.fromisoformat(t).replace(tzinfo=timezone.utc) for t in daily["sunset"]]
    except (KeyError, TypeError, ValueError):
        return fallback
    if not sunrises or any(rise == sets for rise, sets in zip(sunrises, sunsets)):
        return fallback
    events = [(t, True) for t in sunrises] + [(t, False) for t in sunsets]
    events += [(t - timedelta(days=1), up) for t, up in events]
    past = [event for event in events if event[0] <= utc_time]
    if not past:
        return fallback
    return max(past)[1]


def _hour_slots(utc_time: datetime) -> tuple[int, int]:
    """Indexes into an hourly array that starts at 00:00 UTC of utc_time's date.

    Returns (nearest, following): ``nearest`` is the closest hour, used for
    instantaneous values (temperature, wind, humidity, daylight); ``following``
    is the next full hour, whose preceding-hour values (precipitation,
    precipitation probability, precipitation weather codes) cover the time
    from utc_time's hour until then.
    """
    nearest = utc_time.hour + (1 if utc_time.minute >= 30 else 0)
    return nearest, utc_time.hour + 1


async def _fetch_weather_for_point(
    client: httpx.AsyncClient,
    lat: float,
    lng: float,
    target_time: datetime,
) -> WeatherData:
    """Fetch the hourly forecast for a point and pick the hours for target_time.

    Open-Meteo is asked for GMT timestamps over two days (so the following
    hour exists late in the day), making index = hours since 00:00 UTC.
    """
    utc_time = _as_utc(target_time)
    date_str = utc_time.strftime("%Y-%m-%d")
    end_date_str = (utc_time + timedelta(days=1)).strftime("%Y-%m-%d")
    async with _semaphore:
        response = await request_with_retry(
            client,
            "GET",
            OPEN_METEO_URL,
            params={
                "latitude": round(lat, 4),
                "longitude": round(lng, 4),
                "hourly": ",".join(HOURLY_PARAMS),
                "daily": "sunrise,sunset",
                "start_date": date_str,
                "end_date": end_date_str,
                "timezone": "GMT",
            },
        )
    response.raise_for_status()
    data = response.json()

    if "hourly" not in data:
        raise RuntimeError(
            f"Open-Meteo error for ({lat}, {lng}) on {date_str}: {data}"
        )

    hourly = data["hourly"]

    last = len(hourly["time"]) - 1
    nearest, following = (min(i, last) for i in _hour_slots(utc_time))

    # Precipitation codes come from the hour being driven through; otherwise
    # use the sky (cloud/fog) at the nearest hour.
    following_code = hourly["weather_code"][following]
    nearest_code = hourly["weather_code"][nearest]
    if following_code >= _FIRST_PRECIP_CODE or nearest_code >= _FIRST_PRECIP_CODE:
        weather_code = following_code
    else:
        weather_code = nearest_code

    is_day_values = hourly.get("is_day")
    hourly_is_day = (
        bool(is_day_values[nearest])
        if is_day_values and is_day_values[nearest] is not None
        else None
    )
    is_day = _is_daylight(utc_time, data.get("daily"), hourly_is_day)

    return WeatherData(
        temperature_c=hourly["temperature_2m"][nearest],
        apparent_temperature_c=hourly["apparent_temperature"][nearest],
        precipitation_mm=hourly["precipitation"][following],
        precipitation_probability=hourly["precipitation_probability"][following],
        weather_code=weather_code,
        weather_description=WMO_CODES.get(weather_code, "Unknown"),
        wind_speed_kmh=hourly["wind_speed_10m"][nearest],
        humidity_percent=hourly["relative_humidity_2m"][nearest],
        is_day=is_day,
    )


client = httpx.AsyncClient(timeout=30.0)

_timezone_cache: dict[tuple[float, float], str] = {}


async def get_timezone(lat: float, lng: float) -> str | None:
    """IANA time zone name for a point (e.g. "America/Los_Angeles"), or None."""
    key = (round(lat, 2), round(lng, 2))
    if key in _timezone_cache:
        return _timezone_cache[key]
    try:
        async with _semaphore:
            response = await request_with_retry(
                client,
                "GET",
                OPEN_METEO_URL,
                params={
                    "latitude": round(lat, 4),
                    "longitude": round(lng, 4),
                    "timezone": "auto",
                    "forecast_days": 1,
                },
            )
        response.raise_for_status()
        tz = response.json().get("timezone")
    except Exception as exc:
        logger.warning("Time zone lookup failed for (%s, %s): %s", lat, lng, exc)
        return None
    if not tz or tz in ("GMT", "UTC"):
        # "auto" falls back to GMT when it can't resolve a zone.
        return tz or None
    _timezone_cache[key] = tz
    return tz


async def get_weather_for_waypoints(
    waypoints: list[Waypoint],
) -> list[Waypoint]:
    """Fetch weather for all waypoints in parallel."""
    tasks = [
        _fetch_weather_for_point(
            client,
            wp.location.lat,
            wp.location.lng,
            wp.estimated_time,
        )
        for wp in waypoints
    ]
    weather_results = await asyncio.gather(*tasks, return_exceptions=True)

    for wp, weather in zip(waypoints, weather_results):
        if isinstance(weather, Exception):
            logger.warning(
                "Weather fetch failed for (%s, %s): %s",
                wp.location.lat, wp.location.lng, weather,
            )
            continue  # leave wp.weather as None
        wp.weather = weather

    return waypoints
