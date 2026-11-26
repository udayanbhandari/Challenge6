"""Pydantic models for user profile, air quality, impact estimates, and assistant plans."""

from datetime import UTC, datetime
from enum import Enum

from pydantic import BaseModel, ConfigDict, Field

from app.constants import MAX_CITY_NAME_LENGTH


class CommuteMode(str, Enum):
    """Available primary commute options."""

    CAR_PETROL = "car_petrol"
    CAR_DIESEL = "car_diesel"
    MOTORBIKE = "motorbike"
    BUS = "bus"
    METRO = "metro"
    BICYCLE = "bicycle"
    WALKING = "walking"


class HomeType(str, Enum):
    """Structural seal quality of living residence."""

    APARTMENT = "apartment"
    INDEPENDENT_HOUSE = "independent_house"
    DRAFTY_UNSEALED = "drafty_unsealed"
    WEATHERIZED_TIGHT = "weatherized_tight"


class VentilationType(str, Enum):
    """Household fresh air ventilation mechanism."""

    NATURAL_WINDOWS = "natural_windows"
    MECHANICAL_HVAC = "mechanical_hvac"
    SPLIT_AC_NO_FRESH_AIR = "split_ac_no_fresh_air"
    NONE = "none"


class CookingFuel(str, Enum):
    """Primary cooking and space heating fuel."""

    LPG = "lpg"
    ELECTRIC_INDUCTION = "electric_induction"
    BIOMASS_WOOD = "biomass_wood"
    COAL_CHARCOAL = "coal_charcoal"
    KEROSENE = "kerosene"


class BudgetLevel(str, Enum):
    """Household intervention budget tier."""

    ZERO_COST = "zero_cost"
    LOW = "low"
    MODERATE = "moderate"
    PREMIUM = "premium"


class MaskType(str, Enum):
    """Respiratory protective equipment used outdoors."""

    N95_FFP2 = "n95_ffp2"
    SURGICAL = "surgical"
    CLOTH = "cloth"
    NONE = "none"


class AQILevel(str, Enum):
    """EPA standard health categories for air quality."""

    GOOD = "Good"
    MODERATE = "Moderate"
    UNHEALTHY_SENSITIVE = "Unhealthy for Sensitive Groups"
    UNHEALTHY = "Unhealthy"
    VERY_UNHEALTHY = "Very Unhealthy"
    HAZARDOUS = "Hazardous"


class HouseholdProfile(BaseModel):
    """Vulnerable demographics residing in the household."""

    model_config = ConfigDict(extra="forbid")

    has_children: bool = Field(default=False, description="Children aged 3-12")
    has_infants: bool = Field(default=False, description="Infants aged 0-2")
    has_elderly: bool = Field(default=False, description="Seniors aged 65+")
    has_asthma_respiratory: bool = Field(
        default=False, description="Diagnosed respiratory conditions"
    )
    total_occupants: int = Field(default=3, ge=1, le=20)


class HomeAssets(BaseModel):
    """Living quarters dimensions and indoor air cleaning equipment."""

    model_config = ConfigDict(extra="forbid")

    home_type: HomeType = Field(default=HomeType.APARTMENT)
    room_area_sqft: float = Field(default=250.0, ge=50.0, le=5000.0)
    has_air_purifier: bool = Field(default=False)
    purifier_cadr_cfm: float = Field(default=0.0, ge=0.0, le=2000.0)
    has_hepa_filter: bool = Field(default=False)
    is_weatherized: bool = Field(default=False)
    ventilation_type: VentilationType = Field(default=VentilationType.NATURAL_WINDOWS)


class UserProfile(BaseModel):
    """Comprehensive user situation profile for smog planning."""

    model_config = ConfigDict(extra="forbid")

    city: str = Field(min_length=2, max_length=MAX_CITY_NAME_LENGTH)
    manual_aqi_fallback: int | None = Field(default=None, ge=0, le=1000)
    household: HouseholdProfile = Field(default_factory=HouseholdProfile)
    commute_mode: CommuteMode = Field(default=CommuteMode.CAR_PETROL)
    commute_distance_km: float = Field(default=10.0, ge=0.5, le=200.0)
    home_assets: HomeAssets = Field(default_factory=HomeAssets)
    cooking_fuel: CookingFuel = Field(default=CookingFuel.LPG)
    budget_level: BudgetLevel = Field(default=BudgetLevel.LOW)
    mask_type: MaskType = Field(default=MaskType.N95_FFP2)


class AirQuality(BaseModel):
    """Snapshot of localized meteorological and pollutant metrics."""

    location_name: str
    latitude: float
    longitude: float
    aqi: int = Field(ge=0, le=1000)
    pm25: float = Field(ge=0.0)
    pm10: float = Field(ge=0.0)
    temperature_c: float
    humidity_pct: float = Field(ge=0.0, le=100.0)
    category: AQILevel
    driving_pollutant: str = Field(default="PM2.5", max_length=20)
    is_fallback: bool = False
    timestamp: datetime = Field(default_factory=lambda: datetime.now(UTC))


class SingleEstimate(BaseModel):
    """Individual impact calculation with explicit assumptions and estimate tag."""

    metric_name: str
    value: float
    unit: str
    label: str = Field(default="Estimate")
    assumptions: list[str]
    explanation: str


class ImpactEstimate(BaseModel):
    """Collection of transparent, deterministic impact metrics."""

    inhaled_pm25_reduction_pct: SingleEstimate
    commute_co2_saved_kg: SingleEstimate
    kitchen_pm25_spike_reduction_pct: SingleEstimate


class PlanItem(BaseModel):
    """Actionable guidance item with an explanation of why it helps."""

    title: str = Field(min_length=3, max_length=100)
    recommendation: str = Field(min_length=5, max_length=500)
    why_it_helps: str = Field(min_length=5, max_length=500)
    estimated_cost: str = Field(default="Low / Zero cost", max_length=100)


class AssistantPlan(BaseModel):
    """Complete personalized assistant plan returned to the family."""

    generated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    city: str
    aqi: int
    aqi_category: AQILevel
    pm25: float = Field(default=0.0, ge=0.0)
    pm10: float = Field(default=0.0, ge=0.0)
    driving_pollutant: str = Field(default="PM2.5", max_length=20)
    ai_generated: bool = Field(default=False)
    routines: list[PlanItem] = Field(min_length=1)
    indoor_hacks: list[PlanItem] = Field(min_length=1)
    sustainable_alternatives: list[PlanItem] = Field(min_length=1)
    impact: ImpactEstimate
    disclaimer: str = Field(
        default=(
            "Environmental risk mitigation guidance. Not a substitute for professional medical care."
        )
    )
