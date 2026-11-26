"""Deterministic impact estimator computing exposure reduction and carbon savings."""

from app.constants import (
    CLEAN_FUEL_REDUCTION_FACTOR,
    EFFICIENCY_CLOTH_MASK,
    EFFICIENCY_HEPA_PURIFIER,
    EFFICIENCY_N95_MASK,
    EFFICIENCY_NO_MASK,
    EFFICIENCY_NO_PURIFIER,
    EFFICIENCY_SURGICAL_MASK,
    EMISSION_FACTOR_ACTIVE,
    EMISSION_FACTOR_BUS,
    EMISSION_FACTOR_DIESEL_CAR,
    EMISSION_FACTOR_METRO,
    EMISSION_FACTOR_MOTORBIKE,
    EMISSION_FACTOR_PETROL_CAR,
    INFILTRATION_DRAFTY,
    INFILTRATION_TIGHT_SEAL,
)
from app.models import (
    AirQuality,
    CommuteMode,
    CookingFuel,
    ImpactEstimate,
    MaskType,
    SingleEstimate,
    UserProfile,
)


def _get_mask_efficiency(mask: MaskType) -> float:
    """Return particulate filtration efficiency fraction for mask type."""
    if mask == MaskType.N95_FFP2:
        return EFFICIENCY_N95_MASK
    if mask == MaskType.SURGICAL:
        return EFFICIENCY_SURGICAL_MASK
    if mask == MaskType.CLOTH:
        return EFFICIENCY_CLOTH_MASK
    return EFFICIENCY_NO_MASK


def calculate_exposure_reduction(
    mask_type: MaskType, has_hepa: bool, is_weatherized: bool
) -> SingleEstimate:
    """Compute estimated inhaled PM2.5 particulate reduction percentage."""
    mask_eff = _get_mask_efficiency(mask_type)
    purifier_eff = EFFICIENCY_HEPA_PURIFIER if has_hepa else EFFICIENCY_NO_PURIFIER
    infilt = INFILTRATION_TIGHT_SEAL if is_weatherized else INFILTRATION_DRAFTY

    indoor_reduction = purifier_eff * (1.0 - (infilt * 0.5))
    outdoor_reduction = mask_eff
    # 70% time indoors, 30% outdoors daily model
    total_pct = round(
        ((indoor_reduction * 0.70) + (outdoor_reduction * 0.30)) * 100.0, 1
    )

    infilt_label = (
        f"weatherized tight seal ({INFILTRATION_TIGHT_SEAL * 100:.0f}% infiltration)"
        if is_weatherized
        else f"drafty unsealed ({INFILTRATION_DRAFTY * 100:.0f}% infiltration)"
    )
    purifier_label = (
        f"True HEPA purifier ({EFFICIENCY_HEPA_PURIFIER * 100:.0f}% filtration)"
        if has_hepa
        else "no air purifier (0%)"
    )
    mask_label = f"{mask_type.value} ({mask_eff * 100:.0f}% filtration)"

    return SingleEstimate(
        metric_name="Inhaled PM2.5 Reduction",
        value=total_pct,
        unit="%",
        label="Estimate",
        assumptions=[
            "Formula: Inhaled PM2.5 Reduction (%) = ((Purifier Eff × (1 - Infiltration × 0.5)) × 0.70 + Mask Eff × 0.30) × 100.",
            f"Outdoor mask: {mask_label}.",
            f"Indoor air: {purifier_label}, building envelope: {infilt_label}.",
            "Time distribution assumption: 70% indoors, 30% outdoors during transit.",
        ],
        explanation="Combined reduction in particulate burden on lungs across both indoor and outdoor hours.",
    )


def _get_commute_emission_factor(mode: CommuteMode) -> float:
    """Return emission factor in kg CO2 per passenger km."""
    factors = {
        CommuteMode.CAR_PETROL: EMISSION_FACTOR_PETROL_CAR,
        CommuteMode.CAR_DIESEL: EMISSION_FACTOR_DIESEL_CAR,
        CommuteMode.MOTORBIKE: EMISSION_FACTOR_MOTORBIKE,
        CommuteMode.BUS: EMISSION_FACTOR_BUS,
        CommuteMode.METRO: EMISSION_FACTOR_METRO,
        CommuteMode.BICYCLE: EMISSION_FACTOR_ACTIVE,
        CommuteMode.WALKING: EMISSION_FACTOR_ACTIVE,
    }
    return factors.get(mode, EMISSION_FACTOR_PETROL_CAR)


def calculate_commute_co2_savings(
    current_mode: CommuteMode, distance_km: float
) -> SingleEstimate:
    """Calculate daily carbon emissions avoided by switching to clean transit."""
    baseline_factor = _get_commute_emission_factor(current_mode)
    clean_factor = (
        EMISSION_FACTOR_ACTIVE if distance_km <= 5.0 else EMISSION_FACTOR_METRO
    )

    # 2 round-trip legs per day
    daily_saved_kg = round(
        max(0.0, (baseline_factor - clean_factor) * distance_km * 2.0), 2
    )

    clean_name = "Walking / Bicycle" if distance_km <= 5.0 else "Electric Metro"

    return SingleEstimate(
        metric_name="Daily Commute CO2 Savings",
        value=daily_saved_kg,
        unit="kg CO2/day",
        label="Estimate",
        assumptions=[
            "Formula: Daily CO2 Saved (kg) = max(0.0, (Baseline Factor - Clean Factor) × Distance (km) × 2 trips/day).",
            f"Baseline {current_mode.value}: {baseline_factor:.3f} kg CO2/km.",
            f"Clean mode factor ({clean_name}): {clean_factor:.3f} kg CO2/km.",
            f"Daily round-trip travel: 2 trips × {distance_km:.1f} km = {distance_km * 2.0:.1f} km/day.",
        ],
        explanation="Direct tailpipe greenhouse gas emissions eliminated by shifting commute mode.",
    )


def calculate_cooking_pm25_reduction(fuel: CookingFuel) -> SingleEstimate:
    """Estimate indoor kitchen PM2.5 spikes avoided by using clean cooking fuels."""
    is_clean = fuel in {CookingFuel.LPG, CookingFuel.ELECTRIC_INDUCTION}
    if is_clean:
        return SingleEstimate(
            metric_name="Kitchen PM2.5 Spike Reduction",
            value=0.0,
            unit="%",
            label="Estimate",
            assumptions=[
                "Formula: Spike Reduction (%) = 0.0% (user is already on clean cooking fuel).",
                f"Current cooking fuel ({fuel.value}) is already clean (LPG / Electric).",
                "Baseline indoor smoke spike (>500 ug/m3 from solid fuel) is already avoided.",
            ],
            explanation="You are already on clean fuel; no additional switch from solid fuel is needed.",
        )

    reduction_pct = CLEAN_FUEL_REDUCTION_FACTOR * 100.0
    return SingleEstimate(
        metric_name="Kitchen PM2.5 Spike Reduction",
        value=reduction_pct,
        unit="%",
        label="Estimate",
        assumptions=[
            f"Formula: Spike Reduction (%) = Clean Fuel Factor ({reduction_pct:.0f}%).",
            "Solid fuels (biomass wood, coal, kerosene) produce severe indoor PM2.5 spikes > 500 ug/m3.",
            f"Switching to electric induction or LPG reduces peak indoor smoke by ~{reduction_pct:.0f}%.",
        ],
        explanation="Eliminates primary domestic source of fine particulate matter and carbon monoxide.",
    )


def calculate_impact_estimates(profile: UserProfile, aq: AirQuality) -> ImpactEstimate:
    """Calculate all transparent deterministic impact metrics for a user profile."""
    exposure = calculate_exposure_reduction(
        profile.mask_type,
        profile.home_assets.has_hepa_filter,
        profile.home_assets.is_weatherized,
    )
    commute = calculate_commute_co2_savings(
        profile.commute_mode, profile.commute_distance_km
    )
    cooking = calculate_cooking_pm25_reduction(profile.cooking_fuel)

    return ImpactEstimate(
        inhaled_pm25_reduction_pct=exposure,
        commute_co2_saved_kg=commute,
        kitchen_pm25_spike_reduction_pct=cooking,
    )
