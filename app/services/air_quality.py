"""Open-Meteo Air Quality and Geocoding client with retry, caching, and fallback."""

import logging
import time
from datetime import UTC, datetime
from typing import Any

import httpx

from app.config import get_settings
from app.constants import (
    AQI_GOOD_MAX,
    AQI_MODERATE_MAX,
    AQI_SENSITIVE_MAX,
    AQI_UNHEALTHY_MAX,
    AQI_VERY_UNHEALTHY_MAX,
    HTTP_MAX_RETRIES,
    PRESET_COORDINATES,
)
from app.models import AirQuality, AQILevel

logger = logging.getLogger(__name__)

# In-memory TTL cache: city_key -> (timestamp, AirQuality)
_aq_cache: dict[str, tuple[float, AirQuality]] = {}

# Shared persistent async client
_shared_client: httpx.AsyncClient | None = None


def get_cached_air_quality(city: str, ttl: float) -> AirQuality | None:
    """Retrieve unexpired cached AirQuality metric if available."""
    key = city.lower().strip()
    if key in _aq_cache:
        ts, cached = _aq_cache[key]
        if (time.time() - ts) < ttl:
            return cached
    return None


def set_cached_air_quality(city: str, data: AirQuality) -> None:
    """Store AirQuality record in memory cache with current timestamp."""
    key = city.lower().strip()
    _aq_cache[key] = (time.time(), data)


def clear_air_quality_cache() -> None:
    """Clear all cached air quality items."""
    _aq_cache.clear()


async def get_shared_client() -> httpx.AsyncClient:
    """Obtain or initialize the singleton AsyncClient with configured timeout."""
    global _shared_client
    if _shared_client is None or _shared_client.is_closed:
        settings = get_settings()
        _shared_client = httpx.AsyncClient(timeout=settings.http_timeout_seconds)
    return _shared_client


async def close_shared_client() -> None:
    """Gracefully close the singleton AsyncClient connection pool."""
    global _shared_client
    if _shared_client is not None and not _shared_client.is_closed:
        await _shared_client.aclose()
        _shared_client = None


def classify_aqi(aqi: int) -> AQILevel:
    """Map numeric AQI to standardized EPA health category."""
    if aqi <= AQI_GOOD_MAX:
        return AQILevel.GOOD
    if aqi <= AQI_MODERATE_MAX:
        return AQILevel.MODERATE
    if aqi <= AQI_SENSITIVE_MAX:
        return AQILevel.UNHEALTHY_SENSITIVE
    if aqi <= AQI_UNHEALTHY_MAX:
        return AQILevel.UNHEALTHY
    if aqi <= AQI_VERY_UNHEALTHY_MAX:
        return AQILevel.VERY_UNHEALTHY
    return AQILevel.HAZARDOUS


def _find_preset_coordinates(city: str) -> tuple[float, float] | None:
    """Check if city matches any predefined urban hotspot coordinates."""
    key = city.lower().strip()
    for preset_name, coords in PRESET_COORDINATES.items():
        if preset_name in key or key in preset_name:
            return coords
    return None


async def geocode_city(city: str, client: Any) -> tuple[float, float]:
    """Resolve city name into latitude and longitude coordinates."""
    preset = _find_preset_coordinates(city)
    if preset:
        return preset

    url = (
        f"https://geocoding-api.open-meteo.com/v1/search"
        f"?name={city}&count=1&language=en&format=json"
    )
    try:
        res = await client.get(url)
        if getattr(res, "status_code", None) == 200:
            results = res.json().get("results")
            if results and len(results) > 0:
                first = results[0]
                return float(first["latitude"]), float(first["longitude"])
    except (httpx.HTTPError, ValueError, KeyError) as err:
        logger.warning("Geocoding lookup failed for %s: %s", city, err)

    return PRESET_COORDINATES["delhi"]


def _build_fallback_air_quality(city: str, manual_aqi: int | None) -> AirQuality:
    """Generate resilient fallback air quality metrics when API is unreachable."""
    aqi_val = manual_aqi if manual_aqi is not None else 280
    pm25_val = round(aqi_val * 0.85, 1)
    coords = _find_preset_coordinates(city) or PRESET_COORDINATES["delhi"]

    return AirQuality(
        location_name=city,
        latitude=coords[0],
        longitude=coords[1],
        aqi=aqi_val,
        pm25=pm25_val,
        pm10=round(pm25_val * 1.45, 1),
        temperature_c=12.0,
        humidity_pct=82.0,
        category=classify_aqi(aqi_val),
        driving_pollutant="PM2.5",
        is_fallback=True,
        timestamp=datetime.now(UTC),
    )


def calculate_sub_aqi_pm25(c: float) -> int:
    """Calculate EPA standard US AQI for PM2.5 concentration in ug/m3."""
    bp = [
        (0.0, 12.0, 0, 50),
        (12.1, 35.4, 51, 100),
        (35.5, 55.4, 101, 150),
        (55.5, 150.4, 151, 200),
        (150.5, 250.4, 201, 300),
        (250.5, 350.4, 301, 400),
        (350.5, 500.4, 401, 500),
    ]
    if c <= 0.0:
        return 0
    if c > 500.4:
        return 500
    for c_low, c_high, i_low, i_high in bp:
        if c_low <= c <= c_high:
            return round(((i_high - i_low) / (c_high - c_low)) * (c - c_low) + i_low)
    return round(c)


def calculate_sub_aqi_pm10(c: float) -> int:
    """Calculate EPA standard US AQI for PM10 concentration in ug/m3."""
    bp = [
        (0.0, 54.0, 0, 50),
        (55.0, 154.0, 51, 100),
        (155.0, 254.0, 101, 150),
        (255.0, 354.0, 151, 200),
        (355.0, 424.0, 201, 300),
        (425.0, 504.0, 301, 400),
        (505.0, 604.0, 401, 500),
    ]
    if c <= 0.0:
        return 0
    if c > 604.0:
        return 500
    for c_low, c_high, i_low, i_high in bp:
        if c_low <= c <= c_high:
            return round(((i_high - i_low) / (c_high - c_low)) * (c - c_low) + i_low)
    return round(c)


def determine_driving_pollutant(
    pm25: float,
    pm10: float,
    sub_pm25: int | None = None,
    sub_pm10: int | None = None,
) -> str:
    """Identify which pollutant drives the overall AQI based on EPA sub-AQI."""
    s_pm25 = sub_pm25 if sub_pm25 is not None else calculate_sub_aqi_pm25(pm25)
    s_pm10 = sub_pm10 if sub_pm10 is not None else calculate_sub_aqi_pm10(pm10)
    return "PM10" if s_pm10 > s_pm25 else "PM2.5"


async def _fetch_open_meteo_raw(
    lat: float, lon: float, client: Any
) -> dict[str, Any] | None:
    """Execute Open-Meteo HTTP request with a single retry on timeout or error."""
    url = (
        f"https://air-quality-api.open-meteo.com/v1/air-quality"
        f"?latitude={lat}&longitude={lon}"
        f"&current=us_aqi,pm2_5,pm10,us_aqi_pm2_5,us_aqi_pm10"
        f"&hourly=us_aqi,pm2_5,pm10,us_aqi_pm2_5,us_aqi_pm10"
    )
    for attempt in range(HTTP_MAX_RETRIES + 1):
        try:
            res = await client.get(url)
            if getattr(res, "status_code", None) == 200:
                result: dict[str, Any] = res.json()
                return result
        except (httpx.HTTPError, ValueError, KeyError) as err:
            logger.warning("Open-Meteo fetch attempt %d failed: %s", attempt + 1, err)
            continue
    return None


def _parse_timestamp(raw_ts: Any) -> datetime:
    """Parse ISO timestamp string or return current UTC time."""
    if isinstance(raw_ts, str):
        try:
            dt = datetime.fromisoformat(raw_ts)
            return dt if dt.tzinfo else dt.replace(tzinfo=UTC)
        except ValueError:
            pass
    return datetime.now(UTC)


def _extract_from_hourly(
    hourly: dict[str, Any], target_time: str | None
) -> tuple[int, float, float, str, datetime] | None:
    """Extract aligned metrics from hourly block matching timestamp or latest valid."""
    times: list[Any] = hourly.get("time") or []
    if not times:
        return None

    idx: int = -1
    if target_time and target_time in times:
        idx = times.index(target_time)
    else:
        for i in range(len(times) - 1, -1, -1):
            if (
                hourly.get("pm2_5", [None])[i] is not None
                or hourly.get("us_aqi", [None])[i] is not None
            ):
                idx = i
                break

    if idx < 0:
        return None

    pm25 = float(hourly.get("pm2_5", [0.0])[idx] or 0.0)
    pm10 = float(hourly.get("pm10", [0.0])[idx] or (pm25 * 1.4))
    sub25 = hourly.get("us_aqi_pm2_5", [None])[idx]
    sub10 = hourly.get("us_aqi_pm10", [None])[idx]
    driver = determine_driving_pollutant(
        pm25,
        pm10,
        int(sub25) if sub25 is not None else None,
        int(sub10) if sub10 is not None else None,
    )
    calc_aqi = max(calculate_sub_aqi_pm25(pm25), calculate_sub_aqi_pm10(pm10))
    aqi_raw = hourly.get("us_aqi", [None])[idx]
    aqi = int(aqi_raw if aqi_raw is not None else calc_aqi)
    return aqi, pm25, pm10, driver, _parse_timestamp(times[idx])


def _parse_pollutants(
    data: dict[str, Any], fallback_aqi: int | None
) -> tuple[int, float, float, str, datetime]:
    """Extract AQI, PM2.5, PM10, driver and timestamp from synchronized payload."""
    raw_current = data.get("current")
    current: dict[str, Any] = raw_current if isinstance(raw_current, dict) else {}
    raw_hourly = data.get("hourly")
    hourly: dict[str, Any] = raw_hourly if isinstance(raw_hourly, dict) else {}
    target_time = str(current.get("time")) if current.get("time") else None

    if hourly:
        extracted = _extract_from_hourly(hourly, target_time)
        if extracted:
            return extracted

    if current:
        pm25 = float(current.get("pm2_5") or 0.0)
        pm10 = float(current.get("pm10") or (pm25 * 1.4))
        sub25 = current.get("us_aqi_pm2_5")
        sub10 = current.get("us_aqi_pm10")
        driver = determine_driving_pollutant(
            pm25,
            pm10,
            int(sub25) if sub25 is not None else None,
            int(sub10) if sub10 is not None else None,
        )
        calc_aqi = max(calculate_sub_aqi_pm25(pm25), calculate_sub_aqi_pm10(pm10))
        aqi_raw = current.get("us_aqi") or fallback_aqi or calc_aqi
        aqi = int(aqi_raw)
        return aqi, pm25, pm10, driver, _parse_timestamp(current.get("time"))

    aqi_fb = int(fallback_aqi or 150)
    pm25_fb = round(aqi_fb * 0.8, 1)
    pm10_fb = round(pm25_fb * 1.4, 1)
    driver_fb = determine_driving_pollutant(pm25_fb, pm10_fb)
    return aqi_fb, pm25_fb, pm10_fb, driver_fb, datetime.now(UTC)


async def get_air_quality(
    city: str,
    manual_aqi_fallback: int | None = None,
    client: Any = None,
) -> AirQuality:
    """Fetch localized air quality metrics from Open-Meteo with caching and fallback."""
    settings = get_settings()

    cached = get_cached_air_quality(city, settings.cache_ttl_seconds)
    if cached is not None:
        return cached

    active_client = client if client is not None else await get_shared_client()
    lat, lon = await geocode_city(city, active_client)
    raw_data = await _fetch_open_meteo_raw(lat, lon, active_client)

    if not raw_data or (not raw_data.get("current") and not raw_data.get("hourly")):
        return _build_fallback_air_quality(city, manual_aqi_fallback)

    aqi, pm25, pm10, driver, ts = _parse_pollutants(raw_data, manual_aqi_fallback)

    result = AirQuality(
        location_name=city,
        latitude=lat,
        longitude=lon,
        aqi=aqi,
        pm25=pm25,
        pm10=pm10,
        temperature_c=14.0,
        humidity_pct=75.0,
        category=classify_aqi(aqi),
        driving_pollutant=driver,
        is_fallback=False,
        timestamp=ts,
    )
    set_cached_air_quality(city, result)
    return result
