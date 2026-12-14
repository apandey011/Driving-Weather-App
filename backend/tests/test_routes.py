"""Integration tests for app.routes — the POST /api/route-weather endpoint."""

from datetime import datetime, timezone
from unittest.mock import AsyncMock, patch

import httpx
import pytest
from fastapi import HTTPException

from app.main import app
from app.models import (
    LatLng,
    RouteRecommendation,
    RouteScore,
    Waypoint,
)
from app.rate_limit import SLOWAPI_AVAILABLE, limiter
from app.services.cache import route_cache
from tests.conftest import make_weather


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


def _sample_route_data() -> dict:
    """Minimal return value for get_routes."""
    return {
        "origin_address": "San Francisco, CA, USA",
        "destination_address": "Los Angeles, CA, USA",
        "routes": [
            {
                "overview_polyline": "abc123",
                "summary": "via I-5 S",
                "total_duration_seconds": 21000,
                "total_distance_meters": 612300,
                "steps": [
                    {
                        "duration_seconds": 21000,
                        "distance_meters": 612300,
                        "start_location": {"lat": 37.77, "lng": -122.42},
                        "end_location": {"lat": 34.05, "lng": -118.24},
                        "polyline": "abc",
                    }
                ],
            }
        ],
    }


def _sample_waypoints() -> list[Waypoint]:
    """Minimal list of waypoints returned by sample_route_points."""
    return [
        Waypoint(
            location=LatLng(lat=37.77, lng=-122.42),
            minutes_from_start=0,
            estimated_time=datetime(2026, 2, 16, 10, 0, tzinfo=timezone.utc),
            weather=None,
        ),
        Waypoint(
            location=LatLng(lat=34.05, lng=-118.24),
            minutes_from_start=350,
            estimated_time=datetime(2026, 2, 16, 15, 50, tzinfo=timezone.utc),
            weather=None,
        ),
    ]


def _sample_waypoints_with_weather() -> list[Waypoint]:
    waypoints = _sample_waypoints()
    for wp in waypoints:
        wp.weather = make_weather()
    return waypoints


def _sample_recommendation() -> RouteRecommendation:
    return RouteRecommendation(
        recommended_route_index=0,
        scores=[
            RouteScore(
                overall_score=85.0,
                duration_score=90.0,
                weather_score=80.0,
                recommendation_reason="Fastest route with mostly clear weather",
            )
        ],
        advisories=[[]],
    )


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


class TestRouteWeatherEndpoint:
    @pytest.fixture(autouse=True)
    def clear_cache(self):
        """Clear the route cache before each test."""
        route_cache.clear()
        storage = getattr(limiter, "_storage", None)
        if storage and hasattr(storage, "reset"):
            storage.reset()
        yield
        route_cache.clear()
        storage = getattr(limiter, "_storage", None)
        if storage and hasattr(storage, "reset"):
            storage.reset()

    @pytest.mark.asyncio
    async def test_successful_end_to_end(self):
        with (
            patch("app.routes.get_routes", new_callable=AsyncMock) as mock_routes,
            patch("app.routes.sample_route_points") as mock_sample,
            patch("app.routes.get_weather_for_waypoints", new_callable=AsyncMock) as mock_weather,
            patch("app.routes.score_routes", new_callable=AsyncMock) as mock_score,
        ):
            mock_routes.return_value = _sample_route_data()
            mock_sample.return_value = _sample_waypoints()
            mock_weather.return_value = []
            mock_score.return_value = _sample_recommendation()

            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app),
                base_url="http://test",
            ) as client:
                resp = await client.post(
                    "/api/route-weather",
                    json={
                        "origin": "San Francisco, CA",
                        "destination": "Los Angeles, CA",
                    },
                )

            assert resp.status_code == 200
            data = resp.json()
            assert data["origin_address"] == "San Francisco, CA, USA"
            assert data["destination_address"] == "Los Angeles, CA, USA"

    @pytest.mark.asyncio
    async def test_response_includes_correct_fields(self):
        with (
            patch("app.routes.get_routes", new_callable=AsyncMock) as mock_routes,
            patch("app.routes.sample_route_points") as mock_sample,
            patch("app.routes.get_weather_for_waypoints", new_callable=AsyncMock) as mock_weather,
            patch("app.routes.score_routes", new_callable=AsyncMock) as mock_score,
        ):
            mock_routes.return_value = _sample_route_data()
            mock_sample.return_value = _sample_waypoints()
            mock_weather.return_value = []
            mock_score.return_value = _sample_recommendation()

            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app),
                base_url="http://test",
            ) as client:
                resp = await client.post(
                    "/api/route-weather",
                    json={
                        "origin": "SF",
                        "destination": "LA",
                    },
                )

            data = resp.json()
            assert "origin_address" in data
            assert "destination_address" in data
            assert "routes" in data
            assert "recommendation" in data
            assert len(data["routes"]) == 1
            route = data["routes"][0]
            assert "overview_polyline" in route
            assert "summary" in route
            assert "total_duration_minutes" in route
            assert "total_distance_km" in route
            assert "waypoints" in route

    @pytest.mark.asyncio
    async def test_cache_hit_returns_cached_response(self):
        """A second identical request should return the cached response."""
        with (
            patch("app.routes.get_routes", new_callable=AsyncMock) as mock_routes,
            patch("app.routes.sample_route_points") as mock_sample,
            patch("app.routes.get_weather_for_waypoints", new_callable=AsyncMock) as mock_weather,
            patch("app.routes.score_routes", new_callable=AsyncMock) as mock_score,
        ):
            mock_routes.return_value = _sample_route_data()
            mock_sample.side_effect = lambda *_: _sample_waypoints_with_weather()
            mock_weather.return_value = []
            mock_score.return_value = _sample_recommendation()

            request_body = {
                "origin": "San Francisco, CA",
                "destination": "Los Angeles, CA",
            }

            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app),
                base_url="http://test",
            ) as client:
                resp1 = await client.post("/api/route-weather", json=request_body)
                resp2 = await client.post("/api/route-weather", json=request_body)

            assert resp1.status_code == 200
            assert resp2.status_code == 200
            # get_routes should only be called once (second time is cached)
            assert mock_routes.call_count == 1

    @pytest.mark.asyncio
    async def test_http_exception_propagates(self):
        with patch("app.routes.get_routes", new_callable=AsyncMock) as mock_routes:
            mock_routes.side_effect = HTTPException(
                status_code=400,
                detail="Directions API error: ZERO_RESULTS",
            )

            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app),
                base_url="http://test",
            ) as client:
                resp = await client.post(
                    "/api/route-weather",
                    json={"origin": "Nowhere", "destination": "Nowhere"},
                )

            assert resp.status_code == 400
            assert "ZERO_RESULTS" in resp.json()["detail"]

    @pytest.mark.asyncio
    async def test_generic_exception_returns_500(self):
        with patch("app.routes.get_routes", new_callable=AsyncMock) as mock_routes:
            mock_routes.side_effect = RuntimeError("Unexpected failure")

            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app),
                base_url="http://test",
            ) as client:
                resp = await client.post(
                    "/api/route-weather",
                    json={"origin": "SF", "destination": "LA"},
                )

            assert resp.status_code == 500
            assert resp.json()["detail"] == "Internal server error"

    @pytest.mark.asyncio
    async def test_naive_departure_time_returns_422(self):
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://test",
        ) as client:
            resp = await client.post(
                "/api/route-weather",
                json={
                    "origin": "SF",
                    "destination": "LA",
                    "departure_time": "2026-02-16T10:00",
                },
            )

        assert resp.status_code == 422

    @pytest.mark.asyncio
    @pytest.mark.skipif(not SLOWAPI_AVAILABLE, reason="slowapi not installed")
    async def test_rate_limit_exceeded_returns_429(self):
        with (
            patch("app.routes.get_routes", new_callable=AsyncMock) as mock_routes,
            patch("app.routes.sample_route_points") as mock_sample,
            patch("app.routes.get_weather_for_waypoints", new_callable=AsyncMock) as mock_weather,
            patch("app.routes.score_routes", new_callable=AsyncMock) as mock_score,
        ):
            mock_routes.return_value = _sample_route_data()
            mock_sample.return_value = _sample_waypoints()
            mock_weather.return_value = []
            mock_score.return_value = _sample_recommendation()

            statuses: list[int] = []
            details: list[str] = []
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app),
                base_url="http://test",
            ) as client:
                for _ in range(40):
                    resp = await client.post(
                        "/api/route-weather",
                        json={"origin": "SF", "destination": "LA"},
                    )
                    statuses.append(resp.status_code)
                    if resp.status_code == 429:
                        details.append(resp.json().get("detail", ""))

            assert 429 in statuses
            assert "Rate limit exceeded" in details


class TestDepartureAndCaching:
    @pytest.fixture(autouse=True)
    def _clear(self):
        route_cache.clear()
        storage = getattr(limiter, "_storage", None)
        if storage is not None:
            storage.reset()
        yield
        route_cache.clear()

    async def _post(self, body: dict, sample_side_effect=None):
        with (
            patch("app.routes.get_routes", new_callable=AsyncMock) as mock_routes,
            patch("app.routes.sample_route_points") as mock_sample,
            patch("app.routes.get_weather_for_waypoints", new_callable=AsyncMock),
            patch("app.routes.score_routes", new_callable=AsyncMock) as mock_score,
        ):
            mock_routes.return_value = _sample_route_data()
            mock_sample.side_effect = sample_side_effect or (lambda *_: _sample_waypoints_with_weather())
            mock_score.return_value = _sample_recommendation()
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://test"
            ) as client:
                resp = await client.post("/api/route-weather", json=body)
            return resp, mock_routes, mock_sample

    @pytest.mark.asyncio
    async def test_departure_local_is_read_in_origin_time_zone(self):
        resp, _, mock_sample = await self._post(
            {"origin": "SF", "destination": "LA", "departure_local": "2026-02-16T10:00"}
        )
        assert resp.status_code == 200
        departure = mock_sample.call_args.args[1]
        # 10:00 in Los Angeles (PST, UTC-8) is 18:00 UTC.
        assert departure.astimezone(timezone.utc) == datetime(2026, 2, 16, 18, 0, tzinfo=timezone.utc)
        assert resp.json()["origin_timezone"] == "America/Los_Angeles"

    @pytest.mark.asyncio
    async def test_departure_local_falls_back_to_departure_time(self, monkeypatch):
        async def no_tz(lat, lng):
            return None

        monkeypatch.setattr("app.routes.get_timezone", no_tz)
        resp, _, mock_sample = await self._post({
            "origin": "SF",
            "destination": "LA",
            "departure_local": "2026-02-16T10:00",
            "departure_time": "2026-02-16T15:00:00Z",
        })
        assert resp.status_code == 200
        assert mock_sample.call_args.args[1] == datetime(2026, 2, 16, 15, 0, tzinfo=timezone.utc)
        assert resp.json()["origin_timezone"] is None

    @pytest.mark.asyncio
    async def test_departure_time_alone_is_used_as_is(self):
        resp, _, mock_sample = await self._post(
            {"origin": "SF", "destination": "LA", "departure_time": "2026-02-16T15:00:00Z"}
        )
        assert resp.status_code == 200
        assert mock_sample.call_args.args[1] == datetime(2026, 2, 16, 15, 0, tzinfo=timezone.utc)

    @pytest.mark.asyncio
    async def test_departures_in_the_same_hour_are_cached_separately(self):
        _, first, _ = await self._post(
            {"origin": "SF", "destination": "LA", "departure_local": "2026-02-16T10:05"}
        )
        _, second, _ = await self._post(
            {"origin": "SF", "destination": "LA", "departure_local": "2026-02-16T10:50"}
        )
        assert first.call_count == 1
        assert second.call_count == 1  # not served from the 10:05 entry

    @pytest.mark.asyncio
    async def test_results_with_missing_weather_are_not_cached(self):
        body = {"origin": "SF", "destination": "LA", "departure_local": "2026-02-16T10:00"}
        _, first, _ = await self._post(body, sample_side_effect=lambda *_: _sample_waypoints())
        _, second, _ = await self._post(body, sample_side_effect=lambda *_: _sample_waypoints())
        assert first.call_count == 1
        assert second.call_count == 1  # fetched again instead of cached

    @pytest.mark.asyncio
    async def test_departure_local_without_time_zone_is_not_cached(self, monkeypatch):
        async def no_tz(lat, lng):
            return None

        monkeypatch.setattr("app.routes.get_timezone", no_tz)
        body = {"origin": "SF", "destination": "LA", "departure_local": "2026-02-16T10:00"}
        _, first, _ = await self._post(body)
        _, second, _ = await self._post(body)
        assert first.call_count == 1
        assert second.call_count == 1
