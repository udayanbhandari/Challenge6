"""Unit tests for app/models.py Pydantic schemas and strict validation guards."""

import pytest
from pydantic import ValidationError

from app.models import (
    AQILevel,
    AssistantPlan,
    BudgetLevel,
    CommuteMode,
    CookingFuel,
    HomeAssets,
    HomeType,
    HouseholdProfile,
    ImpactEstimate,
    MaskType,
    PlanItem,
    SingleEstimate,
    UserProfile,
    VentilationType,
)


def test_user_profile_defaults_and_validation() -> None:
    """Verify default UserProfile creation and bounds enforcement."""
    profile = UserProfile(city="Delhi")
    assert profile.city == "Delhi"
    assert profile.commute_mode == CommuteMode.CAR_PETROL
    assert profile.home_assets.home_type == HomeType.APARTMENT
    assert profile.budget_level == BudgetLevel.LOW
    assert profile.mask_type == MaskType.N95_FFP2

    # Invalid city name (too short or empty)
    with pytest.raises(ValidationError):
        UserProfile(city="A")
    with pytest.raises(ValidationError):
        UserProfile(city="")

    # Invalid commute distance (negative or > 200)
    with pytest.raises(ValidationError):
        UserProfile(city="Delhi", commute_distance_km=-1.0)
    with pytest.raises(ValidationError):
        UserProfile(city="Delhi", commute_distance_km=250.0)

    # Invalid manual AQI fallback (< 0 or > 1000)
    with pytest.raises(ValidationError):
        UserProfile(city="Delhi", manual_aqi_fallback=-10)
    with pytest.raises(ValidationError):
        UserProfile(city="Delhi", manual_aqi_fallback=1200)


def test_strict_extra_forbidden_rejection() -> None:
    """Ensure unknown/extra fields are strictly rejected across all models."""
    with pytest.raises(ValidationError):
        UserProfile.model_validate(
            {"city": "Delhi", "malicious_injected_field": "hack"}
        )

    with pytest.raises(ValidationError):
        HouseholdProfile.model_validate({"total_members": 4, "extra_role": "admin"})

    with pytest.raises(ValidationError):
        HomeAssets.model_validate({"home_type": "apartment", "unauthorized_key": True})


def test_single_estimate_schema() -> None:
    """Ensure SingleEstimate always carries the 'Estimate' label and assumptions."""
    est = SingleEstimate(
        metric_name="Inhaled PM2.5 Reduction",
        value=75.5,
        unit="%",
        assumptions=["N95 respirator used", "HEPA active 70% of day"],
        explanation="Significant pulmonary burden reduction.",
    )
    assert est.label == "Estimate"
    assert len(est.assumptions) == 2


def test_plan_item_validation() -> None:
    """Ensure PlanItem validates title and why_it_helps lengths."""
    item = PlanItem(
        title="Seal Window Thresholds",
        recommendation="Apply foam weatherstripping to exterior doors.",
        why_it_helps="Prevents outdoor PM2.5 infiltration during cold inversions.",
        estimated_cost="$5",
    )
    assert "inversion" in item.why_it_helps

    # Too short title
    with pytest.raises(ValidationError):
        PlanItem(
            title="X",
            recommendation="Do something",
            why_it_helps="Because",
        )


def test_model_serialization_and_deserialization() -> None:
    """Verify clean roundtrip serialization to and from JSON."""
    profile = UserProfile(
        city="Lahore",
        commute_mode=CommuteMode.METRO,
        commute_distance_km=18.5,
        cooking_fuel=CookingFuel.ELECTRIC_INDUCTION,
        budget_level=BudgetLevel.PREMIUM,
        mask_type=MaskType.N95_FFP2,
        household=HouseholdProfile(
            total_occupants=5,
            has_children=True,
            has_elderly=True,
            has_asthma_respiratory=True,
        ),
        home_assets=HomeAssets(
            home_type=HomeType.INDEPENDENT_HOUSE,
            ventilation_type=VentilationType.NATURAL_WINDOWS,
            has_hepa_filter=True,
            is_weatherized=True,
            room_area_sqft=350.0,
        ),
    )
    data = profile.model_dump()
    reconstituted = UserProfile.model_validate(data)
    assert reconstituted.city == "Lahore"
    assert reconstituted.commute_distance_km == 18.5
    assert reconstituted.household.total_occupants == 5
    assert reconstituted.home_assets.has_hepa_filter is True


def test_assistant_plan_pm25_pm10_validation() -> None:
    """Validate AssistantPlan PM2.5 and PM10 metrics and bounds."""
    est = SingleEstimate(
        metric_name="Test Metric",
        value=10.0,
        unit="%",
        assumptions=["Formula: test"],
        explanation="test explanation",
    )
    impact = ImpactEstimate(
        inhaled_pm25_reduction_pct=est,
        commute_co2_saved_kg=est,
        kitchen_pm25_spike_reduction_pct=est,
    )
    item = PlanItem(
        title="Test item",
        recommendation="Actionable advice",
        why_it_helps="Physical mechanism",
    )
    plan = AssistantPlan(
        city="Delhi",
        aqi=250,
        aqi_category=AQILevel.VERY_UNHEALTHY,
        pm25=195.5,
        pm10=280.0,
        routines=[item],
        indoor_hacks=[item],
        sustainable_alternatives=[item],
        impact=impact,
    )
    assert plan.pm25 == 195.5
    assert plan.pm10 == 280.0
    assert plan.ai_generated is False

    # Negative pm25 / pm10 should fail validation
    with pytest.raises(ValidationError):
        AssistantPlan(
            city="Delhi",
            aqi=250,
            aqi_category=AQILevel.VERY_UNHEALTHY,
            pm25=-5.0,
            pm10=280.0,
            routines=[item],
            indoor_hacks=[item],
            sustainable_alternatives=[item],
            impact=impact,
        )
