"""Unit and service tests for app/services/air_quality.py with mocked Open-Meteo and httpx."""

from typing import Any
from unittest.mock import patch

import httpx
import pytest

from app.models import AQILevel
from app.services.air_quality import (
    _extract_from_hourly,
    _fetch_open_meteo_raw,
    _find_preset_coordinates,
    _parse_pollutants,
    _parse_timestamp,
    calculate_sub_aqi_pm10,
    calculate_sub_aqi_pm25,
    classify_aqi,
    clear_air_quality_cache,
    close_shared_client,
    determine_driving_pollutant,
    geocode_city,
    get_air_quality,
    get_cached_air_quality,
    get_shared_client,
)


def test_classify_aqi_all_threshold_boundaries() -> None:
    """Verify AQI classification across all exact EPA breakpoints."""
    assert classify_aqi(0) == AQILevel.GOOD
    assert classify_aqi(50) == AQILevel.GOOD
    assert classify_aqi(51) == AQILevel.MODERATE
    assert classify_aqi(100) == AQILevel.MODERATE
    assert classify_aqi(101) == AQILevel.UNHEALTHY_SENSITIVE
    assert classify_aqi(150) == AQILevel.UNHEALTHY_SENSITIVE
    assert classify_aqi(151) == AQILevel.UNHEALTHY
    assert classify_aqi(200) == AQILevel.UNHEALTHY
    assert classify_aqi(201) == AQILevel.VERY_UNHEALTHY
    assert classify_aqi(300) == AQILevel.VERY_UNHEALTHY
    assert classify_aqi(301) == AQILevel.HAZARDOUS
    assert classify_aqi(500) == AQILevel.HAZARDOUS
    assert classify_aqi(900) == AQILevel.HAZARDOUS


def test_preset_coordinates_lookup() -> None:
    """Test instant lookup for well-known winter smog cities."""
    delhi_coords = _find_preset_coordinates("Delhi NCR")
    assert delhi_coords is not None
    assert round(delhi_coords[0], 2) == 28.61

    lahore_coords = _find_preset_coordinates("Lahore")
    assert lahore_coords is not None
    assert round(lahore_coords[0], 2) == 31.55

    unknown = _find_preset_coordinates("Atlantis")
    assert unknown is None


def test_parse_pollutants_defaults_and_fallbacks() -> None:
    """Test extracting AQI, PM2.5, PM10, driver, and timestamp with missing or partial fields."""
    aqi, pm25, pm10, driver, ts = _parse_pollutants(
        {"current": {"us_aqi": 210, "pm2_5": 160.0, "pm10": 240.0}}, None
    )
    assert aqi == 210
    assert pm25 == 160.0
    assert pm10 == 240.0
    assert driver in {"PM2.5", "PM10"}
    assert ts is not None

    aqi_fb, pm25_fb, pm10_fb, driver_fb, ts_fb = _parse_pollutants({}, 280)
    assert aqi_fb == 280
    assert pm25_fb == round(280 * 0.8, 1)
    assert pm10_fb == round(pm25_fb * 1.4, 1)
    assert driver_fb == "PM2.5"
    assert ts_fb is not None

    aqi_def, pm25_def, pm10_def, driver_def, ts_def = _parse_pollutants({}, None)
    assert aqi_def == 150
    assert pm25_def == round(150 * 0.8, 1)
    assert driver_def == "PM2.5"
    assert ts_def is not None


def test_calculate_sub_aqi_and_driving_pollutant() -> None:
    """Test EPA sub-AQI calculations and driver determinations across pollutants."""
    assert calculate_sub_aqi_pm25(-5.0) == 0
    assert calculate_sub_aqi_pm25(10.0) == 42
    assert calculate_sub_aqi_pm25(84.5) == 166
    assert calculate_sub_aqi_pm25(600.0) == 500

    assert calculate_sub_aqi_pm10(-10.0) == 0
    assert calculate_sub_aqi_pm10(50.0) == 46
    assert calculate_sub_aqi_pm10(260.0) == 153
    assert calculate_sub_aqi_pm10(700.0) == 500

    # PM2.5 driving (84.5 ug/m3 -> sub-AQI 166 vs PM10 50 ug/m3 -> sub-AQI 46)
    assert determine_driving_pollutant(84.5, 50.0) == "PM2.5"

    # PM10 driving (PM10 260 ug/m3 -> sub-AQI 154 vs PM2.5 30 ug/m3 -> sub-AQI 89)
    assert determine_driving_pollutant(30.0, 260.0) == "PM10"

    # Explicit sub-indices passed
    assert determine_driving_pollutant(50.0, 50.0, sub_pm25=120, sub_pm10=180) == "PM10"
    assert (
        determine_driving_pollutant(50.0, 50.0, sub_pm25=190, sub_pm10=140) == "PM2.5"
    )


def test_timestamp_and_hourly_alignment() -> None:
    """Test that AQI, PM2.5, and PM10 are aligned to the exact same hourly timestamp."""
    hourly_payload = {
        "time": ["2026-11-24T10:00", "2026-11-24T11:00", "2026-11-24T12:00"],
        "us_aqi": [120, 154, 180],
        "pm2_5": [45.0, 84.5, 110.0],
        "pm10": [90.0, 260.0, 310.0],
        "us_aqi_pm2_5": [120, 166, 180],
        "us_aqi_pm10": [70, 154, 178],
    }
    extracted = _extract_from_hourly(hourly_payload, target_time="2026-11-24T11:00")
    assert extracted is not None
    aqi, pm25, pm10, driver, dt = extracted
    assert aqi == 154
    assert pm25 == 84.5
    assert pm10 == 260.0
    assert driver == "PM2.5"  # 166 > 154
    assert dt.hour == 11

    # Test fallback to latest valid index when target_time not in list
    extracted_latest = _extract_from_hourly(
        hourly_payload, target_time="2026-11-24T99:00"
    )
    assert extracted_latest is not None
    assert extracted_latest[0] == 180
    assert extracted_latest[1] == 110.0
    assert extracted_latest[2] == 310.0

    # Test empty or invalid hourly block
    assert _extract_from_hourly({}, None) is None
    assert _extract_from_hourly({"time": []}, None) is None
    assert _extract_from_hourly({"time": ["2026-11-24T10:00"]}, None) is None

    # Test timestamp parser edge cases
    assert _parse_timestamp(12345).year >= 2026
    assert _parse_timestamp("invalid-date").year >= 2026


@pytest.mark.asyncio
async def test_geocode_city_open_meteo_success_and_fallbacks() -> None:
    """Test geocoding API resolution, empty results fallback, and exception fallback."""

    def mock_geo_success(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200, json={"results": [{"latitude": 19.07, "longitude": 72.87}]}
        )

    client_success = httpx.AsyncClient(transport=httpx.MockTransport(mock_geo_success))
    lat, lon = await geocode_city("MumbaiCustom", client_success)
    assert round(lat, 2) == 19.07
    assert round(lon, 2) == 72.87

    def mock_geo_empty(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"results": []})

    client_empty = httpx.AsyncClient(transport=httpx.MockTransport(mock_geo_empty))
    lat_fb, _ = await geocode_city("UnknownNowhere", client_empty)
    assert round(lat_fb, 2) == 28.61

    def mock_geo_err(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, json={"error": "server error"})

    client_err = httpx.AsyncClient(transport=httpx.MockTransport(mock_geo_err))
    lat_err, _ = await geocode_city("BrokenCity", client_err)
    assert round(lat_err, 2) == 28.61

    def mock_geo_fail(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("Network down")

    client_fail = httpx.AsyncClient(transport=httpx.MockTransport(mock_geo_fail))
    lat_fail, _ = await geocode_city("DownCity", client_fail)
    assert round(lat_fail, 2) == 28.61

    # Preset coordinates hit
    lat_preset, lon_preset = await geocode_city("Delhi NCR", client_fail)
    assert round(lat_preset, 2) == 28.61
    assert round(lon_preset, 2) == 77.21 or round(lon_preset, 2) == 77.20


@pytest.mark.asyncio
async def test_fetch_open_meteo_raw_success_and_retry_failure() -> None:
    """Test fetching raw Open-Meteo air quality data with retry on failure."""

    def mock_aq_success(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200, json={"current": {"us_aqi": 320, "pm2_5": 270.0, "pm10": 390.0}}
        )

    client_ok = httpx.AsyncClient(transport=httpx.MockTransport(mock_aq_success))
    res = await _fetch_open_meteo_raw(28.61, 77.20, client_ok)
    assert res is not None
    assert res["current"]["us_aqi"] == 320

    def mock_aq_404(request: httpx.Request) -> httpx.Response:
        return httpx.Response(404, json={"reason": "not found"})

    client_404 = httpx.AsyncClient(transport=httpx.MockTransport(mock_aq_404))
    res_404 = await _fetch_open_meteo_raw(28.61, 77.20, client_404)
    assert res_404 is None

    def mock_aq_timeout(request: httpx.Request) -> httpx.Response:
        raise httpx.TimeoutException("Read timed out")

    client_timeout = httpx.AsyncClient(transport=httpx.MockTransport(mock_aq_timeout))
    res_timeout = await _fetch_open_meteo_raw(28.61, 77.20, client_timeout)
    assert res_timeout is None


@pytest.mark.asyncio
async def test_get_air_quality_full_happy_path_with_httpx_mock() -> None:
    """Test end-to-end get_air_quality with httpx mock transport."""
    clear_air_quality_cache()

    def handler(request: httpx.Request) -> httpx.Response:
        url_str = str(request.url)
        if "geocoding" in url_str:
            return httpx.Response(
                200, json={"results": [{"latitude": 28.61, "longitude": 77.23}]}
            )
        return httpx.Response(
            200, json={"current": {"us_aqi": 340, "pm2_5": 290.0, "pm10": 410.0}}
        )

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    aq = await get_air_quality("CustomCity", manual_aqi_fallback=180, client=client)

    assert aq.is_fallback is False
    assert aq.aqi == 340
    assert aq.pm25 == 290.0
    assert aq.pm10 == 410.0
    assert aq.category == AQILevel.HAZARDOUS


@pytest.mark.asyncio
async def test_air_quality_in_memory_cache_hit_and_invalidation() -> None:
    """Verify that repeat requests hit the in-memory cache and skip remote calls."""
    clear_air_quality_cache()
    call_counts = {"count": 0}

    def counting_handler(request: httpx.Request) -> httpx.Response:
        call_counts["count"] += 1
        return httpx.Response(
            200, json={"current": {"us_aqi": 195, "pm2_5": 145.0, "pm10": 210.0}}
        )

    client = httpx.AsyncClient(transport=httpx.MockTransport(counting_handler))
    # First call - cache miss, triggers remote call
    first = await get_air_quality("CachedCity", client=client)
    assert first.aqi == 195
    assert call_counts["count"] >= 1

    # Second call - cache hit, call_counts unchanged
    prior_calls = call_counts["count"]
    cached = await get_air_quality("CachedCity", client=client)
    assert cached.aqi == 195
    assert call_counts["count"] == prior_calls

    # Verify cache lookup & clear
    assert get_cached_air_quality("CachedCity", ttl=300) is not None
    clear_air_quality_cache()
    assert get_cached_air_quality("CachedCity", ttl=300) is None


@pytest.mark.asyncio
async def test_shared_client_lifecycle() -> None:
    """Verify persistent shared client reuse and proper cleanup."""
    client1 = await get_shared_client()
    client2 = await get_shared_client()
    assert client1 is client2
    assert not client1.is_closed

    await close_shared_client()
    assert client1.is_closed

    # Reopening creates a fresh active client
    client3 = await get_shared_client()
    assert not client3.is_closed
    await close_shared_client()


@pytest.mark.asyncio
async def test_get_air_quality_malformed_and_fallback_path() -> None:
    """Test get_air_quality handling malformed JSON and returning resilient fallback."""
    clear_air_quality_cache()

    def malformed_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"something_else": 123})

    client = httpx.AsyncClient(transport=httpx.MockTransport(malformed_handler))
    aq = await get_air_quality("Agra", manual_aqi_fallback=275, client=client)

    assert aq.is_fallback is True
    assert aq.aqi == 275
    assert aq.category == AQILevel.VERY_UNHEALTHY


@pytest.mark.asyncio
async def test_get_air_quality_default_client_context_manager() -> None:
    """Test get_air_quality when client is None (uses internal httpx.AsyncClient)."""
    clear_air_quality_cache()
    fake_raw: dict[str, Any] = {
        "current": {"us_aqi": 185, "pm2_5": 120.0, "pm10": 180.0}
    }

    with (
        patch("app.services.air_quality.geocode_city", return_value=(28.61, 77.20)),
        patch("app.services.air_quality._fetch_open_meteo_raw", return_value=fake_raw),
    ):
        aq = await get_air_quality("Delhi", manual_aqi_fallback=None, client=None)
        assert aq.aqi == 185
        assert aq.category == AQILevel.UNHEALTHY
        assert aq.is_fallback is False
