"""Centralized constants, emission factors, and assumptions for air quality calculations."""

from typing import Final

# ---------------------------------------------------------------------------
# AQI and Health Thresholds (US EPA Guidelines)
# ---------------------------------------------------------------------------
AQI_GOOD_MAX: Final[int] = 50
AQI_MODERATE_MAX: Final[int] = 100
AQI_SENSITIVE_MAX: Final[int] = 150
AQI_UNHEALTHY_MAX: Final[int] = 200
AQI_VERY_UNHEALTHY_MAX: Final[int] = 300
AQI_HAZARDOUS_MAX: Final[int] = 500

# PM2.5 Concentration Thresholds (ug/m3)
PM25_GOOD_MAX: Final[float] = 12.0
PM25_MODERATE_MAX: Final[float] = 35.4
PM25_SENSITIVE_MAX: Final[float] = 55.4
PM25_UNHEALTHY_MAX: Final[float] = 150.4
PM25_VERY_UNHEALTHY_MAX: Final[float] = 250.4

# ---------------------------------------------------------------------------
# Commute Emission Factors (kg CO2 per passenger-km)
# ---------------------------------------------------------------------------
EMISSION_FACTOR_PETROL_CAR: Final[float] = 0.170
EMISSION_FACTOR_DIESEL_CAR: Final[float] = 0.190
EMISSION_FACTOR_MOTORBIKE: Final[float] = 0.085
EMISSION_FACTOR_BUS: Final[float] = 0.050
EMISSION_FACTOR_METRO: Final[float] = 0.030
EMISSION_FACTOR_ACTIVE: Final[float] = 0.000

# ---------------------------------------------------------------------------
# Filtration & Infiltration Efficiencies (Assumptions)
# ---------------------------------------------------------------------------
EFFICIENCY_N95_MASK: Final[float] = 0.90
EFFICIENCY_SURGICAL_MASK: Final[float] = 0.20
EFFICIENCY_CLOTH_MASK: Final[float] = 0.10
EFFICIENCY_NO_MASK: Final[float] = 0.00

EFFICIENCY_HEPA_PURIFIER: Final[float] = 0.85
EFFICIENCY_DIY_FILTER: Final[float] = 0.65
EFFICIENCY_NO_PURIFIER: Final[float] = 0.00

INFILTRATION_TIGHT_SEAL: Final[float] = 0.25
INFILTRATION_AVERAGE: Final[float] = 0.50
INFILTRATION_DRAFTY: Final[float] = 0.75

# Kitchen PM2.5 Spike Reduction (Clean vs Solid fuels)
CLEAN_FUEL_REDUCTION_FACTOR: Final[float] = 0.85

# ---------------------------------------------------------------------------
# Network, Timeouts & Defaults
# ---------------------------------------------------------------------------
HTTP_DEFAULT_TIMEOUT_SECONDS: Final[float] = 3.0
HTTP_MAX_RETRIES: Final[int] = 1
DEFAULT_RATE_LIMIT_PER_MINUTE: Final[int] = 60
DEFAULT_CACHE_TTL_SECONDS: Final[int] = 300
MAX_CITY_NAME_LENGTH: Final[int] = 64
MAX_PROMPT_LENGTH: Final[int] = 1000
GENAI_MAX_OUTPUT_TOKENS: Final[int] = 800
GENAI_TEMPERATURE: Final[float] = 0.2
DEFAULT_GEMINI_MODEL: Final[str] = "gemini-3.8-flash"
DEFAULT_GEMINI_FALLBACK_MODEL: Final[str] = "gemini-3.8-flash"
GEMINI_RETRY_COUNT: Final[int] = 3
GEMINI_RETRY_DELAYS_SECONDS: Final[tuple[float, ...]] = (1.5, 3.0, 5.0)
GEMINI_RETRY_DELAY_SECONDS: Final[float] = 1.5

# Geocoding Preset Coordinates for Instant Fallback
PRESET_COORDINATES: Final[dict[str, tuple[float, float]]] = {
    "delhi": (28.6139, 77.2090),
    "delhi ncr": (28.6139, 77.2090),
    "lahore": (31.5497, 74.3436),
    "salt lake city": (40.7608, -111.8910),
    "beijing": (39.9042, 116.4074),
    "sarajevo": (43.8563, 18.4131),
    "krakow": (50.0647, 19.9450),
    "ulaanbaatar": (47.9188, 106.9176),
}
