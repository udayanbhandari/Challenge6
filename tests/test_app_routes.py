"""Integration and API tests for app/routes.py and app/main.py."""

from collections.abc import MutableMapping
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import pytest
from fastapi import HTTPException
from starlette.types import Scope

from app.main import (
    ASGIReceive,
    ASGISend,
    RateLimitMiddleware,
    SecurityHeadersMiddleware,
    _mount_static_files,
    app,
    lifespan,
)
from app.models import (
    AirQuality,
    AQILevel,
    CommuteMode,
    CookingFuel,
    HomeAssets,
    MaskType,
    UserProfile,
)
from app.routes import create_plan, get_health


def test_get_health_endpoint() -> None:
    """Test health check route returns healthy status and metadata."""
    res = get_health()
    assert res.status == "healthy"
    assert res.version == "1.0.0"
    assert res.environment in {"development", "testing", "production"}


@pytest.mark.asyncio
async def test_serve_root_index_html() -> None:
    """Test root GET / route returns index.html FileResponse."""
    for route in app.routes:
        if getattr(route, "path", None) == "/":
            endpoint = getattr(route, "endpoint", None)
            if endpoint:
                resp = await endpoint()
                assert resp.status_code == 200
                assert "index.html" in str(resp.path)
                return
    raise AssertionError("Root '/' route not found")


@pytest.mark.asyncio
async def test_serve_favicon_ico() -> None:
    """Test GET /favicon.ico route returns SVG favicon."""
    for route in app.routes:
        if getattr(route, "path", None) == "/favicon.ico":
            endpoint = getattr(route, "endpoint", None)
            if endpoint:
                resp = await endpoint()
                assert resp.status_code == 200
                assert resp.media_type == "image/svg+xml"
                assert b"<svg" in resp.body
                return
    raise AssertionError("Route '/favicon.ico' not found")


@pytest.mark.asyncio
async def test_create_plan_endpoint_happy_path() -> None:
    """Test end-to-end plan creation route with valid profile using asyncio."""
    profile = UserProfile(
        city="Delhi",
        manual_aqi_fallback=280,
        commute_mode=CommuteMode.CAR_PETROL,
        commute_distance_km=12.0,
        cooking_fuel=CookingFuel.LPG,
        mask_type=MaskType.N95_FFP2,
    )
    mock_aq = AirQuality(
        location_name="Delhi",
        latitude=28.61,
        longitude=77.20,
        aqi=280,
        pm25=238.0,
        pm10=333.2,
        temperature_c=12.0,
        humidity_pct=80.0,
        category=AQILevel.VERY_UNHEALTHY,
        is_fallback=True,
    )
    with patch("app.routes.get_air_quality", return_value=mock_aq):
        plan = await create_plan(profile)

    assert plan.city == "Delhi"
    assert len(plan.routines) >= 2
    assert len(plan.indoor_hacks) >= 2
    assert len(plan.sustainable_alternatives) >= 2
    assert "Guidance only; not medical advice" in plan.disclaimer
    assert plan.impact.inhaled_pm25_reduction_pct.label == "Estimate"
    assert plan.pm25 == 238.0
    assert plan.pm10 == 333.2


@pytest.mark.asyncio
async def test_create_plan_generic_error_handling() -> None:
    """Verify unhandled service exceptions result in generic 500 error messages."""
    profile = UserProfile(city="Delhi", manual_aqi_fallback=280)

    with patch(
        "app.routes.get_air_quality",
        side_effect=RuntimeError("Secret internal database failed"),
    ):
        with pytest.raises(HTTPException) as exc_info:
            await create_plan(profile)
        assert exc_info.value.status_code == 500
        # Ensure internal exception details are NOT leaked to client
        assert "Secret" not in exc_info.value.detail
        assert "database" not in exc_info.value.detail
        assert "Unable to generate personalized plan" in exc_info.value.detail


@pytest.mark.asyncio
async def test_lifespan_startup_prewarm() -> None:
    """Verify application lifespan initializes settings cleanly."""
    async with lifespan(app):
        # Lifespan yielded cleanly
        pass


@pytest.mark.asyncio
async def test_non_http_scope_passthrough() -> None:
    """Ensure middleware gracefully passes through non-HTTP (e.g. websocket) scopes."""
    called: list[str] = []

    async def dummy_app(scope: Scope, receive: ASGIReceive, send: ASGISend) -> None:
        called.append(scope["type"])

    sec_mw = SecurityHeadersMiddleware(dummy_app)
    rate_mw = RateLimitMiddleware(dummy_app)

    dummy_scope: Scope = {"type": "websocket"}

    async def dummy_receive() -> MutableMapping[str, Any]:
        return {}

    async def dummy_send(m: MutableMapping[str, Any]) -> None:
        pass

    await sec_mw(dummy_scope, dummy_receive, dummy_send)
    await rate_mw(dummy_scope, dummy_receive, dummy_send)

    assert called == ["websocket", "websocket"]


def test_mount_static_files_when_dir_missing() -> None:
    """Test _mount_static_files branch when STATIC_DIR does not exist."""
    fake_app = MagicMock()
    with patch("app.main.STATIC_DIR", Path("/nonexistent/path/for/test")):
        _mount_static_files(fake_app)
        fake_app.mount.assert_not_called()


def test_custom_exception_hierarchy() -> None:
    """Verify application domain exception inheritance and attributes."""
    from app.exceptions import (
        AirQualityServiceError,
        AirQualityTimeoutError,
        AssistantPlanError,
        RateLimitExceededError,
        UrbanAirQualityError,
    )

    base_err = UrbanAirQualityError("test error")
    assert base_err.message == "test error"
    assert issubclass(AirQualityServiceError, UrbanAirQualityError)
    assert issubclass(AirQualityTimeoutError, AirQualityServiceError)
    assert issubclass(AssistantPlanError, UrbanAirQualityError)
    assert issubclass(RateLimitExceededError, UrbanAirQualityError)


@pytest.mark.asyncio
async def test_hepa_and_weatherized_checkboxes_affect_plan() -> None:
    """Verify has_hepa and is_weatherized flags sent from frontend alter impact and fallback."""
    mock_aq = AirQuality(
        location_name="Delhi",
        latitude=28.61,
        longitude=77.20,
        aqi=250,
        pm25=200.0,
        pm10=300.0,
        temperature_c=12.0,
        humidity_pct=80.0,
        category=AQILevel.VERY_UNHEALTHY,
        is_fallback=True,
    )
    with patch("app.routes.get_air_quality", return_value=mock_aq):
        # 1. Protected household with both checkboxes checked
        profile_protected = UserProfile(
            city="Delhi",
            home_assets=HomeAssets(has_hepa_filter=True, is_weatherized=True),
        )
        plan_protected = await create_plan(profile_protected)

        # 2. Unprotected household with both checkboxes unchecked
        profile_unprotected = UserProfile(
            city="Delhi",
            home_assets=HomeAssets(has_hepa_filter=False, is_weatherized=False),
        )
        plan_unprotected = await create_plan(profile_unprotected)

    # Inhaled PM2.5 reduction must be strictly higher with HEPA + weatherizing
    assert (
        plan_protected.impact.inhaled_pm25_reduction_pct.value
        > plan_unprotected.impact.inhaled_pm25_reduction_pct.value
    )

    # Protected skips purifier purchase & weatherstrip advice
    assert any("Optimize HEPA" in h.title for h in plan_protected.indoor_hacks)
    assert any("Keep Windows Sealed" in h.title for h in plan_protected.indoor_hacks)
    assert not any("Deploy a True HEPA" in h.title for h in plan_protected.indoor_hacks)
    assert not any("Weather-Stripping" in h.title for h in plan_protected.indoor_hacks)

    # Unprotected recommends purifier purchase & weatherstripping
    assert any("Deploy a True HEPA" in h.title for h in plan_unprotected.indoor_hacks)
    assert any("Weather-Stripping" in h.title for h in plan_unprotected.indoor_hacks)


@pytest.mark.asyncio
async def test_lifespan_logs_gemini_model_without_key(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Test FastAPI lifespan logs the loaded GEMINI_MODEL without exposing the key."""
    import logging

    with caplog.at_level(logging.INFO):
        async with lifespan(app):
            pass

    log_text = caplog.text
    assert "Loaded GEMINI_MODEL: gemini-3.8-flash" in log_text
    assert "fake-key" not in log_text
