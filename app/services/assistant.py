"""Assistant service coordinating Gemini calls, JSON parsing, and safe fallbacks."""

import json
import logging
import re
import time
from datetime import UTC, datetime
from typing import Any

from pydantic import ValidationError

from app.config import get_settings
from app.constants import (
    GEMINI_RETRY_COUNT,
    GEMINI_RETRY_DELAYS_SECONDS,
    GENAI_MAX_OUTPUT_TOKENS,
    GENAI_TEMPERATURE,
)
from app.models import (
    AirQuality,
    AssistantPlan,
    CommuteMode,
    CookingFuel,
    ImpactEstimate,
    MaskType,
    PlanItem,
    UserProfile,
)
from app.services.prompt_builder import build_assistant_prompt

logger = logging.getLogger(__name__)

MEDICAL_DISCLAIMER = (
    "Guidance only; not medical advice. Recommendations are for environmental risk reduction. "
    "In case of acute respiratory distress, asthma attacks, or chest discomfort, seek emergency medical care."
)


def _clean_json_response(raw_text: str) -> str:
    """Strip markdown code fence blocks if returned by the LLM."""
    trimmed = raw_text.strip()
    match = re.search(r"```(?:json)?\s*([\s\S]*?)\s*```", trimmed)
    if match:
        return match.group(1).strip()
    return trimmed


def _build_fallback_routines(aq: AirQuality, profile: UserProfile) -> list[PlanItem]:
    """Generate deterministic routine guidelines tailored to profile and inversion."""
    if profile.household.has_children:
        timing_rec = PlanItem(
            title="Reschedule Morning Outdoor Commute / School Outing",
            recommendation="Shift morning walks and school drop-offs past 09:30 AM when possible.",
            why_it_helps="Nocturnal radiation inversion traps tailpipe smoke in a shallow 300m layer before 09:30 AM.",
            estimated_cost="Zero cost",
        )
    else:
        timing_rec = PlanItem(
            title="Reschedule Morning Outdoor Commute / Exercise",
            recommendation="Delay outdoor running, cycling, and travel until after 09:30 AM once inversion lifts.",
            why_it_helps="Morning ground-level pollutant concentrations peak between 07:00 and 09:00 AM.",
            estimated_cost="Zero cost",
        )

    if profile.mask_type == MaskType.N95_FFP2:
        mask_rec = PlanItem(
            title="Inspect N95 Respirator Fit & Replace Periodically",
            recommendation="Check the nose-clip seal to prevent leakage or glasses fogging; replace mask after 40h of use.",
            why_it_helps="Even a minor perimeter gap allows unfiltered PM2.5 nanoparticles into bronchial alveoli.",
            estimated_cost="Zero cost",
        )
    else:
        mask_rec = PlanItem(
            title="Equip Certified N95 / FFP2 Respirator for Outdoor Transit",
            recommendation="Upgrade from cloth or surgical masks to a certified N95 respirator with an airtight seal.",
            why_it_helps="Fine PM2.5 nanoparticles bypass nasal hairs; N95 filters over 90% of sub-micron particles.",
            estimated_cost="$2 - $5 per mask",
        )

    return [timing_rec, mask_rec]


def _build_fallback_indoor_hacks(
    profile: UserProfile, aq: AirQuality
) -> list[PlanItem]:
    """Generate deterministic indoor air defense recommendations tailored to home assets and AQI."""
    if not profile.home_assets.is_weatherized:
        first_rec = PlanItem(
            title="Apply Weather-Stripping to Drafty Windows & Doors",
            recommendation="Seal window sash gaps and door thresholds with self-adhesive rubber or silicone foam tape.",
            why_it_helps="Unsealed older building frames permit 50-75% outdoor PM2.5 infiltration into interior living spaces.",
            estimated_cost="Low / ~$5 tape",
        )
    elif aq.aqi <= 100:
        first_rec = PlanItem(
            title="Airing Window: Brief 13:00 - 14:30 Afternoon Cross-Ventilation",
            recommendation="Open windows for a brief 15-minute cross-ventilation during peak afternoon solar dispersion.",
            why_it_helps="When ambient AQI is moderate or good (<=100), afternoon boundary layer expansion allows fresh air exchange without severe particulate spikes.",
            estimated_cost="Zero cost",
        )
    else:
        first_rec = PlanItem(
            title="Keep Windows Sealed & Run HVAC Recirculation",
            recommendation="Keep all windows and exterior doors strictly closed; run split AC on recirculation or positive pressure mode.",
            why_it_helps="At elevated AQI (>100 and especially >=151), ambient air brings severe toxic PM2.5 indoors; outdoor ventilation must be avoided.",
            estimated_cost="Zero cost",
        )

    if profile.home_assets.has_hepa_filter:
        purifier_rec = PlanItem(
            title="Optimize HEPA Placement & Service Pre-Filters",
            recommendation="Position your True HEPA unit in the primary bedroom away from walls and vacuum the pre-filter monthly.",
            why_it_helps="Unobstructed airflow sustains 4.8 Air Changes per Hour; clean pre-filters maintain rated CADR delivery.",
            estimated_cost="Zero cost",
        )
    else:
        purifier_rec = PlanItem(
            title="Deploy a True HEPA Purifier or DIY MERV 13 Box Fan",
            recommendation="Install a True HEPA air purifier sized to your room CADR or assemble a low-cost DIY box-fan filter.",
            why_it_helps="Active mechanical filtration captures >85% of fine particulate matter circulating indoors.",
            estimated_cost="Zero cost (DIY ~$25) or ~$70 HEPA",
        )

    return [first_rec, purifier_rec]


def _build_fallback_alternatives(profile: UserProfile) -> list[PlanItem]:
    """Generate sustainable commute and clean cooking alternatives tailored to profile."""
    if profile.commute_mode in {
        CommuteMode.METRO,
        CommuteMode.BICYCLE,
        CommuteMode.WALKING,
    }:
        commute_rec = PlanItem(
            title="Low-Smog Route Selection & Internal HVAC Recirculation",
            recommendation="Choose green, low-traffic corridors away from heavy diesel truck arteries when commuting.",
            why_it_helps="Roadside particulate concentrations drop sharply just 50 meters away from congested roadways.",
            estimated_cost="Zero cost",
        )
    else:
        commute_rec = PlanItem(
            title="Shift Commute to Metro / Electric Public Transit",
            recommendation="Replace solo petrol or diesel vehicle trips with rail or bus transit with cabin air filtration.",
            why_it_helps="Reduces direct tailpipe emission exposure and avoids contributing to urban boundary-layer smog.",
            estimated_cost="Fare savings vs private fuel",
        )

    if profile.cooking_fuel in {CookingFuel.LPG, CookingFuel.ELECTRIC_INDUCTION}:
        cooking_rec = PlanItem(
            title="Kitchen Range Hood Ventilation & Cooking Exhaust",
            recommendation="Operate mechanical exhaust while cooking with LPG and keep cookware covered to vent moisture and gases.",
            why_it_helps="Even clean-burning gas produces nitrogen dioxide (NO2); active exhaust prevents indoor accumulation.",
            estimated_cost="Zero cost",
        )
    else:
        cooking_rec = PlanItem(
            title="Transition from Solid Fuel to Electric Induction or LPG",
            recommendation="Transition kitchen cooking from biomass firewood or charcoal to an electric induction hotplate or LPG gas.",
            why_it_helps="Solid biomass combustion generates indoor PM2.5 spikes exceeding 500 ug/m3.",
            estimated_cost="Low / One-time appliance",
        )

    return [commute_rec, cooking_rec]


def _build_rule_based_plan(
    profile: UserProfile, aq: AirQuality, impact: ImpactEstimate
) -> AssistantPlan:
    """Construct grounded, safe rule-based plan when LLM is unavailable or fails."""
    routines = _build_fallback_routines(aq, profile)
    indoor = _build_fallback_indoor_hacks(profile, aq)
    alternatives = _build_fallback_alternatives(profile)

    return AssistantPlan(
        generated_at=datetime.now(UTC),
        city=profile.city,
        aqi=aq.aqi,
        aqi_category=aq.category,
        pm25=aq.pm25,
        pm10=aq.pm10,
        driving_pollutant=aq.driving_pollutant,
        ai_generated=False,
        routines=routines,
        indoor_hacks=indoor,
        sustainable_alternatives=alternatives,
        impact=impact,
        disclaimer=MEDICAL_DISCLAIMER,
    )


def _call_gemini_raw(api_key: str, model: str, prompt: str) -> str:
    """Invoke Gemini API using google.genai or google.generativeai with bounded tokens."""
    import importlib
    from typing import Any

    config_dict = {
        "max_output_tokens": GENAI_MAX_OUTPUT_TOKENS,
        "temperature": GENAI_TEMPERATURE,
    }

    try:
        genai_mod: Any = importlib.import_module("google.genai")
        client = genai_mod.Client(api_key=api_key)
        res = client.models.generate_content(
            model=model, contents=prompt, config=config_dict
        )
        text_val: str = getattr(res, "text", "") or ""
        return text_val
    except (ImportError, AttributeError):
        legacy_mod: Any = importlib.import_module("google.generativeai")
        legacy_mod.configure(api_key=api_key)
        m = legacy_mod.GenerativeModel(model_name=model, generation_config=config_dict)
        r = m.generate_content(prompt)
        legacy_val: str = getattr(r, "text", "") or ""
        return legacy_val


def _parse_gemini_json_to_plan(
    data: dict[str, Any], profile: UserProfile, aq: AirQuality, impact: ImpactEstimate
) -> AssistantPlan | None:
    """Parse decoded Gemini JSON dict into validated AssistantPlan."""
    routines = [PlanItem(**item) for item in data.get("routines", [])]
    indoor = [PlanItem(**item) for item in data.get("indoor_hacks", [])]
    alternatives = [
        PlanItem(**item) for item in data.get("sustainable_alternatives", [])
    ]
    if not routines or not indoor or not alternatives:
        return None

    return AssistantPlan(
        generated_at=datetime.now(UTC),
        city=profile.city,
        aqi=aq.aqi,
        aqi_category=aq.category,
        pm25=aq.pm25,
        pm10=aq.pm10,
        driving_pollutant=aq.driving_pollutant,
        ai_generated=True,
        routines=routines,
        indoor_hacks=indoor,
        sustainable_alternatives=alternatives,
        impact=impact,
        disclaimer=MEDICAL_DISCLAIMER,
    )


def _is_retryable_error(exc: Exception) -> bool:
    """Check if exception represents a transient 503 Service Unavailable or 429 Rate Limit error."""
    code = getattr(exc, "code", None) or getattr(exc, "status_code", None)
    if code in {429, 503}:
        return True
    msg = str(exc).lower()
    return (
        "429" in msg
        or "503" in msg
        or "resource_exhausted" in msg
        or "unavailable" in msg
    )


def _is_503_error(exc: Exception) -> bool:
    """Check if exception represents a 503 Service Unavailable / backend error."""
    code = getattr(exc, "code", None) or getattr(exc, "status_code", None)
    if code == 503:
        return True
    msg = str(exc).lower()
    return "503" in msg or "unavailable" in msg


def _call_gemini_with_retry(api_key: str, model: str, prompt: str) -> str:
    """Invoke Gemini API with up to 3 retries on 503/429 errors using growing delays."""
    last_err: Exception | None = None
    for attempt in range(GEMINI_RETRY_COUNT + 1):
        try:
            res = _call_gemini_raw(api_key, model, prompt)
            logger.info("Gemini answered using model: %s", model)
            return res
        except Exception as err:
            last_err = err
            if attempt < GEMINI_RETRY_COUNT and _is_retryable_error(err):
                delay = (
                    GEMINI_RETRY_DELAYS_SECONDS[attempt]
                    if attempt < len(GEMINI_RETRY_DELAYS_SECONDS)
                    else GEMINI_RETRY_DELAYS_SECONDS[-1]
                )
                logger.warning(
                    "Gemini API transient error on model %s (%s); retry %d/%d in %.1fs...",
                    model,
                    err,
                    attempt + 1,
                    GEMINI_RETRY_COUNT,
                    delay,
                )
                time.sleep(delay)
                continue
            break
    assert last_err is not None
    raise last_err


def _call_gemini_with_model_fallback(
    api_key: str, primary_model: str, fallback_model: str, prompt: str
) -> str:
    """Call primary model with retries; on persistent 503, try fallback model once."""
    try:
        return _call_gemini_with_retry(api_key, primary_model, prompt)
    except Exception as err:
        if _is_503_error(err) and fallback_model and fallback_model != primary_model:
            logger.warning(
                "Primary model %s failed with 503 after retries. Attempting fallback model %s...",
                primary_model,
                fallback_model,
            )
            res = _call_gemini_raw(api_key, fallback_model, prompt)
            logger.info("Gemini answered using fallback model: %s", fallback_model)
            return res
        raise


def generate_plan(
    profile: UserProfile, aq: AirQuality, impact: ImpactEstimate
) -> AssistantPlan:
    """Generate personalized assistant plan using Gemini with safe rule fallback."""
    settings = get_settings()
    if not settings.has_gemini_key:
        return _build_rule_based_plan(profile, aq, impact)

    prompt = build_assistant_prompt(profile, aq, impact)
    try:
        raw_text = _call_gemini_with_model_fallback(
            settings.gemini_api_key,
            settings.gemini_model,
            settings.gemini_fallback_model,
            prompt,
        )
        data = json.loads(_clean_json_response(raw_text))
        plan = _parse_gemini_json_to_plan(data, profile, aq, impact)
        if plan is None:
            logger.warning(
                "Gemini response on model %s missing required plan categories",
                settings.gemini_model,
            )
            return _build_rule_based_plan(profile, aq, impact)
        return plan
    except (json.JSONDecodeError, ValidationError, TypeError, KeyError) as err:
        logger.warning(
            "Gemini output parsing failed on model %s (%s); using rule-based plan",
            settings.gemini_model,
            err,
        )
        return _build_rule_based_plan(profile, aq, impact)
    except Exception as err:
        logger.warning(
            "GenAI error on model %s (%s); falling back to rule-based plan",
            settings.gemini_model,
            err,
        )
        return _build_rule_based_plan(profile, aq, impact)
