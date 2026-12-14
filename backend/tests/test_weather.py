"""Tests for app.services.weather — Open-Meteo API client."""

from datetime import datetime, timedelta, timezone

import httpx
import pytest
import respx

from app.models import LatLng, Waypoint
from app.services import weather as weather_service
from app.services.weather import (
    HOURLY_PARAMS,
    OPEN_METEO_URL,
    WMO_CODES,
    get_timezone,
    get_weather_for_waypoints,
    weather_time_key,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_wp(
    lat: float = 37.77,
    lng: float = -122.42,
    hour: int = 10,
) -> Waypoint:
    return Waypoint(
        location=LatLng(lat=lat, lng=lng),
        minutes_from_start=0,
        estimated_time=datetime(2026, 2, 16, hour, 0, tzinfo=timezone.utc),
    )


def _hourly_response(
    *,
    hour_count: int = 24,
    temperature: float = 15.0,
    apparent_temp: float = 13.0,
    precipitation: float = 0.0,
    precip_prob: int = 10,
    weather_code: int = 1,
    wind_speed: float = 12.0,
    humidity: int = 65,
    is_day: int | None = 1,
) -> dict:
    """Build a mock Open-Meteo hourly response."""
    times = [f"2026-02-16T{h:02d}:00" for h in range(hour_count)]
    return {
        "hourly": {
            "time": times,
            "temperature_2m": [temperature] * hour_count,
            "apparent_temperature": [apparent_temp] * hour_count,
            "precipitation": [precipitation] * hour_count,
            "precipitation_probability": [precip_prob] * hour_count,
            "weather_code": [weather_code] * hour_count,
            "wind_speed_10m": [wind_speed] * hour_count,
            "relative_humidity_2m": [humidity] * hour_count,
            "is_day": [is_day] * hour_count,
        }
    }


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


class TestGetWeatherForWaypoints:
    @pytest.mark.asyncio
    @respx.mock
    async def test_successful_fetch_populates_weather(self):
        respx.get(OPEN_METEO_URL).mock(
            return_value=httpx.Response(200, json=_hourly_response(temperature=18.5))
        )
        wp = _make_wp()
        result = await get_weather_for_waypoints([wp])

        assert result[0].weather is not None
        assert result[0].weather.temperature_c == 18.5

    @pytest.mark.asyncio
    @respx.mock
    async def test_correct_api_params(self):
        route = respx.get(OPEN_METEO_URL).mock(
            return_value=httpx.Response(200, json=_hourly_response())
        )
        wp = _make_wp(lat=37.77, lng=-122.42)
        await get_weather_for_waypoints([wp])

        assert route.called
        request = route.calls[0].request
        url = str(request.url)
        assert "latitude=37.77" in url
        assert "longitude=-122.42" in url
        assert "start_date=2026-02-16" in url
        assert "end_date=2026-02-17" in url
        assert "timezone=GMT" in url
        # Check hourly params
        for param in HOURLY_PARAMS:
            assert param in url

    @pytest.mark.asyncio
    @respx.mock
    async def test_uses_nearest_hour_index(self):
        """The hour index should match the waypoint's hour."""
        # Set up different temps for each hour so we can verify the right index
        resp_data = _hourly_response()
        resp_data["hourly"]["temperature_2m"] = list(range(24))  # 0,1,2,...,23
        respx.get(OPEN_METEO_URL).mock(
            return_value=httpx.Response(200, json=resp_data)
        )
        wp = _make_wp(hour=14)
        await get_weather_for_waypoints([wp])

        assert wp.weather is not None
        assert wp.weather.temperature_c == 14.0

    @pytest.mark.asyncio
    @respx.mock
    async def test_hour_capped_at_array_length(self):
        """If hour exceeds array length, use last index."""
        resp_data = _hourly_response(hour_count=12)
        resp_data["hourly"]["temperature_2m"] = list(range(12))
        respx.get(OPEN_METEO_URL).mock(
            return_value=httpx.Response(200, json=resp_data)
        )
        wp = _make_wp(hour=20)  # beyond the 12 entries
        await get_weather_for_waypoints([wp])

        assert wp.weather is not None
        # idx = min(20, 12-1) = 11
        assert wp.weather.temperature_c == 11.0

    @pytest.mark.asyncio
    @respx.mock
    async def test_non_utc_time_uses_utc_date_and_hour(self):
        """8pm in UTC-8 is 04:00 UTC the next day: fetch that day, index 4."""
        resp_data = _hourly_response()
        resp_data["hourly"]["temperature_2m"] = list(range(24))
        route = respx.get(OPEN_METEO_URL).mock(
            return_value=httpx.Response(200, json=resp_data)
        )
        pst = timezone(timedelta(hours=-8))
        wp = Waypoint(
            location=LatLng(lat=37.77, lng=-122.42),
            minutes_from_start=0,
            estimated_time=datetime(2026, 2, 16, 20, 0, tzinfo=pst),
        )
        await get_weather_for_waypoints([wp])

        url = str(route.calls[0].request.url)
        assert "start_date=2026-02-17" in url
        assert "end_date=2026-02-18" in url
        assert wp.weather is not None
        assert wp.weather.temperature_c == 4.0

    @pytest.mark.asyncio
    @respx.mock
    @pytest.mark.parametrize("raw, expected", [(1, True), (0, False), (None, None)])
    async def test_is_day_mapped_to_bool(self, raw, expected):
        respx.get(OPEN_METEO_URL).mock(
            return_value=httpx.Response(200, json=_hourly_response(is_day=raw))
        )
        wp = _make_wp()
        await get_weather_for_waypoints([wp])

        assert wp.weather is not None
        assert wp.weather.is_day is expected

    @pytest.mark.asyncio
    @respx.mock
    async def test_missing_is_day_is_none(self):
        resp_data = _hourly_response()
        del resp_data["hourly"]["is_day"]
        respx.get(OPEN_METEO_URL).mock(
            return_value=httpx.Response(200, json=resp_data)
        )
        wp = _make_wp()
        await get_weather_for_waypoints([wp])

        assert wp.weather is not None
        assert wp.weather.is_day is None

    @pytest.mark.asyncio
    @respx.mock
    async def test_wmo_code_mapped_to_description(self):
        respx.get(OPEN_METEO_URL).mock(
            return_value=httpx.Response(200, json=_hourly_response(weather_code=45))
        )
        wp = _make_wp()
        await get_weather_for_waypoints([wp])

        assert wp.weather is not None
        assert wp.weather.weather_description == WMO_CODES[45]
        assert wp.weather.weather_description == "Fog"

    @pytest.mark.parametrize("code", [56, 57, 66, 67])
    def test_freezing_codes_have_descriptions(self, code):
        assert "freezing" in WMO_CODES[code].lower()

    @pytest.mark.asyncio
    @respx.mock
    async def test_unknown_wmo_code_returns_unknown(self):
        respx.get(OPEN_METEO_URL).mock(
            return_value=httpx.Response(200, json=_hourly_response(weather_code=999))
        )
        wp = _make_wp()
        await get_weather_for_waypoints([wp])

        assert wp.weather is not None
        assert wp.weather.weather_description == "Unknown"

    @pytest.mark.asyncio
    @respx.mock
    async def test_missing_hourly_key_raises_runtime_error(self):
        """If the response has no 'hourly' key, a RuntimeError should propagate."""
        respx.get(OPEN_METEO_URL).mock(
            return_value=httpx.Response(200, json={"error": True, "reason": "bad request"})
        )
        wp = _make_wp()
        # The error is caught by asyncio.gather(return_exceptions=True) in
        # get_weather_for_waypoints, so weather stays None
        result = await get_weather_for_waypoints([wp])
        assert result[0].weather is None

    @pytest.mark.asyncio
    @respx.mock
    async def test_multiple_waypoints_fetched_in_parallel(self):
        route = respx.get(OPEN_METEO_URL).mock(
            return_value=httpx.Response(200, json=_hourly_response())
        )
        wp1 = _make_wp(lat=37.77, lng=-122.42)
        wp2 = _make_wp(lat=34.05, lng=-118.24)
        wp3 = _make_wp(lat=40.71, lng=-74.01)

        await get_weather_for_waypoints([wp1, wp2, wp3])

        assert route.call_count == 3
        assert wp1.weather is not None
        assert wp2.weather is not None
        assert wp3.weather is not None

    @pytest.mark.asyncio
    @respx.mock
    async def test_one_failure_doesnt_block_others(self):
        """If one waypoint fetch fails, others should still succeed."""
        def responder(request: httpx.Request) -> httpx.Response:
            lat = request.url.params.get("latitude")
            if lat == "34.05":
                return httpx.Response(500, json={"error": "server error"})
            if lat == "37.77":
                return httpx.Response(200, json=_hourly_response(temperature=10.0))
            return httpx.Response(200, json=_hourly_response(temperature=20.0))

        respx.get(OPEN_METEO_URL).mock(side_effect=responder)
        wp1 = _make_wp(lat=37.77, lng=-122.42)
        wp2 = _make_wp(lat=34.05, lng=-118.24)
        wp3 = _make_wp(lat=40.71, lng=-74.01)

        await get_weather_for_waypoints([wp1, wp2, wp3])

        # wp1 and wp3 should have weather; wp2 should not (server returned no hourly)
        assert wp1.weather is not None
        assert wp1.weather.temperature_c == 10.0
        # wp2 got a 500 with no "hourly" key → RuntimeError → weather stays None
        assert wp2.weather is None
        assert wp3.weather is not None
        assert wp3.weather.temperature_c == 20.0


def _ramp_response(hour_count: int = 48) -> dict:
    """Every hourly series = its index, so assertions can read off indexes."""
    data = _hourly_response(hour_count=hour_count)
    for key in ("temperature_2m", "apparent_temperature", "precipitation",
                "precipitation_probability", "wind_speed_10m", "relative_humidity_2m"):
        data["hourly"][key] = list(range(hour_count))
    return data


def _wp_at(hour: int, minute: int) -> Waypoint:
    return Waypoint(
        location=LatLng(lat=37.77, lng=-122.42),
        minutes_from_start=0,
        estimated_time=datetime(2026, 2, 16, hour, minute, tzinfo=timezone.utc),
    )


class TestForecastHourSelection:
    """Instant values come from the nearest hour; precipitation values (which
    Open-Meteo reports for the preceding hour) from the hour after the time."""

    @pytest.mark.asyncio
    @respx.mock
    async def test_early_in_the_hour(self):
        respx.get(OPEN_METEO_URL).mock(return_value=httpx.Response(200, json=_ramp_response()))
        wp = _wp_at(10, 10)
        await get_weather_for_waypoints([wp])
        assert wp.weather.temperature_c == 10  # nearest: 10:00
        assert wp.weather.wind_speed_kmh == 10
        assert wp.weather.precipitation_mm == 11  # 10:00-11:00 total, stamped 11:00
        assert wp.weather.precipitation_probability == 11

    @pytest.mark.asyncio
    @respx.mock
    async def test_late_in_the_hour(self):
        respx.get(OPEN_METEO_URL).mock(return_value=httpx.Response(200, json=_ramp_response()))
        wp = _wp_at(10, 40)
        await get_weather_for_waypoints([wp])
        assert wp.weather.temperature_c == 11  # nearest: 11:00
        assert wp.weather.precipitation_mm == 11

    @pytest.mark.asyncio
    @respx.mock
    async def test_late_evening_reads_into_the_next_day(self):
        respx.get(OPEN_METEO_URL).mock(return_value=httpx.Response(200, json=_ramp_response()))
        wp = _wp_at(23, 40)
        await get_weather_for_waypoints([wp])
        assert wp.weather.temperature_c == 24  # 00:00 the next day
        assert wp.weather.precipitation_mm == 24

    @pytest.mark.asyncio
    @respx.mock
    @pytest.mark.parametrize(
        "nearest_code, following_code, expected",
        [
            (2, 61, 61),  # rain during the hour being driven -> rain
            (61, 3, 3),   # rain ended before this hour -> the sky afterwards
            (2, 3, 2),    # no rain -> sky at the nearest hour
            (45, 2, 45),  # fog at the nearest hour
        ],
    )
    async def test_weather_code_choice(self, nearest_code, following_code, expected):
        data = _ramp_response()
        codes = [0] * 48
        codes[10] = nearest_code
        codes[11] = following_code
        data["hourly"]["weather_code"] = codes
        respx.get(OPEN_METEO_URL).mock(return_value=httpx.Response(200, json=data))
        wp = _wp_at(10, 10)
        await get_weather_for_waypoints([wp])
        assert wp.weather.weather_code == expected
        assert wp.weather.weather_description == WMO_CODES[expected]

    def test_time_key_groups_times_that_use_the_same_hours(self):
        t = lambda h, m: datetime(2026, 2, 16, h, m, tzinfo=timezone.utc)  # noqa: E731
        assert weather_time_key(t(10, 5)) == weather_time_key(t(10, 25))
        assert weather_time_key(t(10, 25)) != weather_time_key(t(10, 35))
        assert weather_time_key(t(10, 35)) != weather_time_key(t(11, 5))


class TestGetTimezone:
    @pytest.fixture(autouse=True)
    def _clear_cache(self):
        weather_service._timezone_cache.clear()
        yield
        weather_service._timezone_cache.clear()

    @pytest.mark.asyncio
    @respx.mock
    async def test_returns_zone_name_and_caches_it(self):
        route = respx.get(OPEN_METEO_URL).mock(
            return_value=httpx.Response(200, json={"timezone": "America/New_York"})
        )
        assert await get_timezone(40.71, -74.0) == "America/New_York"
        assert await get_timezone(40.712, -74.001) == "America/New_York"
        assert route.call_count == 1
        assert "timezone=auto" in str(route.calls[0].request.url)

    @pytest.mark.asyncio
    @respx.mock
    async def test_failure_returns_none(self):
        respx.get(OPEN_METEO_URL).mock(return_value=httpx.Response(400, json={"error": True}))
        assert await get_timezone(40.71, -74.0) is None


class TestDaylight:
    """Day/night comes from the exact sunrise/sunset when Open-Meteo gives them.
    San Francisco, 14 Dec: sunrise 15:17Z, sunset 00:51Z (the next UTC day)."""

    DAILY = {
        "time": ["2026-02-16", "2026-02-17"],
        "sunrise": ["2026-02-16T15:17", "2026-02-17T15:17"],
        "sunset": ["2026-02-17T00:51", "2026-02-18T00:51"],
    }

    async def _is_day_at(self, hour, minute, daily, hourly_is_day=1):
        data = _hourly_response(hour_count=48, is_day=hourly_is_day)
        if daily is not None:
            data["daily"] = daily
        respx.get(OPEN_METEO_URL).mock(return_value=httpx.Response(200, json=data))
        wp = _wp_at(hour, minute)
        await get_weather_for_waypoints([wp])
        return wp.weather.is_day

    @pytest.mark.asyncio
    @respx.mock
    async def test_requests_sunrise_and_sunset(self):
        route = respx.get(OPEN_METEO_URL).mock(
            return_value=httpx.Response(200, json=_hourly_response(hour_count=48))
        )
        await get_weather_for_waypoints([_wp_at(12, 0)])
        assert "daily=sunrise%2Csunset" in str(route.calls[0].request.url)

    @pytest.mark.asyncio
    @respx.mock
    @pytest.mark.parametrize(
        "hour, minute, expected",
        [
            (0, 44, True),    # 4:44 PM PST, sunset (estimated from the next day's) at 00:51
            (0, 55, False),   # just after sunset
            (15, 10, False),  # just before sunrise
            (15, 20, True),   # just after sunrise
            (20, 0, True),    # midday
        ],
    )
    async def test_exact_sunrise_and_sunset(self, hour, minute, expected):
        # hourly is_day deliberately disagrees, to show it isn't used
        assert await self._is_day_at(hour, minute, self.DAILY, hourly_is_day=int(not expected)) is expected

    @pytest.mark.asyncio
    @respx.mock
    async def test_polar_night_falls_back_to_hourly_flag(self):
        polar = {
            "time": ["2026-02-16", "2026-02-17"],
            "sunrise": ["2026-02-16T00:00", "2026-02-17T00:00"],
            "sunset": ["2026-02-16T00:00", "2026-02-17T00:00"],
        }
        assert await self._is_day_at(12, 0, polar, hourly_is_day=0) is False

    @pytest.mark.asyncio
    @respx.mock
    async def test_missing_daily_falls_back_to_hourly_flag(self):
        assert await self._is_day_at(12, 0, None, hourly_is_day=1) is True
