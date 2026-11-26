"""Unit tests for app/services/impact.py deterministic estimators covering edge cases."""

import pytest

from app.constants import (
    EMISSION_FACTOR_DIESEL_CAR,
    EMISSION_FACTOR_METRO,
)
from app.models import (
    AirQuality,
    AQILevel,
    BudgetLevel,
    CommuteMode,
    CookingFuel,
    MaskType,
    UserProfile,
)
from app.services.impact import (
    calculate_commute_co2_savings,
    calculate_cooking_pm25_reduction,
    calculate_exposure_reduction,
    calculate_impact_estimates,
)


def test_calculate_exposure_reduction_all_mask_types() -> None:
    """Verify exposure reduction across all mask types and room sealing levels."""
    # N95 mask + HEPA + Weatherized
    n95 = calculate_exposure_reduction(MaskType.N95_FFP2, True, True)
    assert n95.value >= 70.0
    assert n95.label == "Estimate"
    assert len(n95.assumptions) > 0
    assert "Formula: Inhaled PM2.5 Reduction" in n95.assumptions[0]

    # Surgical mask
    surgical = calculate_exposure_reduction(MaskType.SURGICAL, False, True)
    assert 0.0 < surgical.value < n95.value
    assert surgical.label == "Estimate"

    # Cloth mask
    cloth = calculate_exposure_reduction(MaskType.CLOTH, False, False)
    assert 0.0 < cloth.value < surgical.value
    assert cloth.label == "Estimate"

    # No mask + No HEPA + Unsealed
    none = calculate_exposure_reduction(MaskType.NONE, False, False)
    assert none.value == 0.0
    assert none.label == "Estimate"


def test_calculate_commute_co2_savings_diesel_and_zero_distance() -> None:
    """Test emissions saved from diesel car, public transit baseline, and zero km."""
    # Diesel car 20 km (40 km round trip)
    diesel_savings = calculate_commute_co2_savings(CommuteMode.CAR_DIESEL, 20.0)
    expected_diesel = round(
        (EMISSION_FACTOR_DIESEL_CAR - EMISSION_FACTOR_METRO) * 40.0, 2
    )
    assert diesel_savings.value == expected_diesel
    assert diesel_savings.label == "Estimate"

    # Already on Metro -> 0.0 savings (already sustainable baseline)
    metro_savings = calculate_commute_co2_savings(CommuteMode.METRO, 15.0)
    assert metro_savings.value == 0.0
    assert "Formula: Daily CO2 Saved" in metro_savings.assumptions[0]
    assert "Baseline metro" in metro_savings.assumptions[1]

    # Walk / Bicycle -> 0.0 savings
    walk_savings = calculate_commute_co2_savings(CommuteMode.WALKING, 3.0)
    assert walk_savings.value == 0.0

    # Zero distance commute -> 0.0 savings
    zero_dist = calculate_commute_co2_savings(CommuteMode.CAR_PETROL, 0.0)
    assert zero_dist.value == 0.0


def test_calculate_cooking_pm25_reduction_all_fuels() -> None:
    """Test kitchen particulate spike reduction for all cooking fuels."""
    # Solid fuels: Biomass, Charcoal, Kerosene
    biomass = calculate_cooking_pm25_reduction(CookingFuel.BIOMASS_WOOD)
    assert biomass.value == 85.0
    assert biomass.label == "Estimate"
    assert "Formula: Spike Reduction" in biomass.assumptions[0]

    charcoal = calculate_cooking_pm25_reduction(CookingFuel.COAL_CHARCOAL)
    assert charcoal.value == 85.0

    # Kerosene
    kerosene = calculate_cooking_pm25_reduction(CookingFuel.KEROSENE)
    assert kerosene.value == 85.0

    # Clean fuel: LPG must be 0% with note saying user is already on clean fuel
    lpg = calculate_cooking_pm25_reduction(CookingFuel.LPG)
    assert lpg.value == 0.0
    assert lpg.label == "Estimate"
    assert "already on clean fuel" in lpg.explanation.lower()
    assert "Formula: Spike Reduction (%) = 0.0%" in lpg.assumptions[0]

    # Clean fuel: Electric induction must be 0% with clean fuel explanation
    electric = calculate_cooking_pm25_reduction(CookingFuel.ELECTRIC_INDUCTION)
    assert electric.value == 0.0
    assert "already on clean fuel" in electric.explanation.lower()


@pytest.mark.parametrize(
    "aqi_val,cat",
    [
        (25, AQILevel.GOOD),
        (150, AQILevel.UNHEALTHY_SENSITIVE),
        (450, AQILevel.HAZARDOUS),
    ],
)
def test_calculate_all_impacts_with_varying_aqi(aqi_val: int, cat: AQILevel) -> None:
    """Verify aggregate impact computation under different ambient pollution levels."""
    profile = UserProfile(
        city="Patna",
        commute_mode=CommuteMode.CAR_PETROL,
        commute_distance_km=12.0,
        cooking_fuel=CookingFuel.COAL_CHARCOAL,
        mask_type=MaskType.SURGICAL,
        budget_level=BudgetLevel.LOW,
    )
    aq = AirQuality(
        location_name="Patna",
        latitude=25.59,
        longitude=85.13,
        aqi=aqi_val,
        pm25=float(aqi_val * 0.8),
        pm10=float(aqi_val * 1.2),
        temperature_c=14.0,
        humidity_pct=70.0,
        category=cat,
    )
    impact = calculate_impact_estimates(profile, aq)
    assert impact.inhaled_pm25_reduction_pct.value >= 0.0
    assert impact.inhaled_pm25_reduction_pct.label == "Estimate"
    assert impact.commute_co2_saved_kg.value > 0.0
    assert impact.commute_co2_saved_kg.label == "Estimate"
    assert impact.kitchen_pm25_spike_reduction_pct.value == 85.0
    assert impact.kitchen_pm25_spike_reduction_pct.label == "Estimate"
