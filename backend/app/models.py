from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import AwareDatetime, BaseModel, Field, NaiveDatetime


class RouteRequest(BaseModel):
    origin: str = Field(min_length=1, max_length=500)
    destination: str = Field(min_length=1, max_length=500)
    # An exact moment. Used when departure_local is absent, or as a fallback
    # when the origin's time zone can't be determined.
    departure_time: AwareDatetime | None = None
    # Wall-clock time at the origin (what a user types into a "depart at"
    # field). Takes precedence over departure_time. Omit both to leave now.
    departure_local: NaiveDatetime | None = None


class LatLng(BaseModel):
    lat: float
    lng: float


class WeatherData(BaseModel):
    temperature_c: float
    apparent_temperature_c: float
    precipitation_mm: float
    precipitation_probability: int
    weather_code: int
    weather_description: str
    wind_speed_kmh: float
    humidity_percent: int
    is_day: bool | None = None


class Waypoint(BaseModel):
    location: LatLng
    minutes_from_start: int
    estimated_time: datetime
    weather: WeatherData | None = None


class RouteWithWeather(BaseModel):
    route_index: int
    overview_polyline: str
    summary: str
    total_duration_minutes: int
    total_distance_km: float
    waypoints: list[Waypoint]


class WeatherAdvisory(BaseModel):
    type: str
    severity: Literal["warning", "danger"]
    message: str
    # Set for wind advisories so clients can show the speed in their units.
    wind_speed_kmh: float | None = None


class RouteScore(BaseModel):
    overall_score: float
    duration_score: float
    weather_score: float
    recommendation_reason: str


class RouteRecommendation(BaseModel):
    recommended_route_index: int
    scores: list[RouteScore]
    advisories: list[list[WeatherAdvisory]]


class MultiRouteResponse(BaseModel):
    origin_address: str
    destination_address: str
    # IANA time zone of the origin (e.g. "America/Los_Angeles"); departure_local
    # is read in this zone. None if it couldn't be determined.
    origin_timezone: str | None = None
    routes: list[RouteWithWeather]
    recommendation: RouteRecommendation | None = None
