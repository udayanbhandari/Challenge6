# Urban Air Quality Assistant — Architecture Plan

## 1. Problem Statement & Objectives
Urban Air Quality Assistant helps families and communities navigate hazardous winter smog. It delivers:
1. **Low-Emission Daily Routines:** Optimal school/work transit timing avoiding temperature inversion spikes.
2. **Indoor Air Quality (IAQ) Hacks:** Affordable, physics-grounded DIY and purificaton guidance (ventilation timing, DIY fan filters, weather stripping).
3. **Sustainable Alternatives:** Actionable lifestyle shifts (electric/transit commute, clean heating/cooking alternatives).
4. **Transparent Direct Impact:** Quantified estimates of health risk reduction and household emission savings.

---

## 2. System Architecture & Component Flow

```
[ User Input Form ] ───────┐
                           ▼
[ Open-Meteo API ] ──► [ Data Aggregator ] ──► [ Deterministic Impact Estimator ]
(Fallback: Manual AQI)     │                   (Exposure %, kg CO2 saved, assumptions)
                           ▼                                │
                 [ Prompt Builder ] ◄───────────────────────┘
                 (Sanitized Context)
                           │
                           ▼
                  [ Gemini GenAI API ]
                           │
                           ▼
                 [ Structured Plan UI ]
```

---

## 3. Specifications

### A. User Inputs (Validated via Pydantic)
- **City / Location:** Geocoded coordinates or preset urban smog hotspots.
- **Household Demographics:** Presence of children (&le;12y), infants (&le;2y), elderly (&ge;65y), and respiratory conditions (Asthma, COPD).
- **Commute Mode:** Private petrol/diesel car, motorbike, metro/bus, cycling, walking.
- **Home Type & IAQ Assets:** Room size (sq ft), window seal quality, ventilation type, AC/air purifier availability (HEPA CADR).
- **Cooking & Heating Fuel:** LPG, electricity/induction, biomass, firewood/coal, kerosene.
- **Budget Level:** Zero-cost hacks, low budget, moderate, premium.

### B. Live Data Layer (Open-Meteo Air Quality API)
- **Endpoint:** Open-Meteo Air Quality API (`https://air-quality-api.open-meteo.com/v1/air-quality`, free, no API key).
- **Parameters:** Hourly `pm2_5`, `pm10`, `european_aqi` / `us_aqi`, surface temperature, relative humidity.
- **Resilient Fallback:** If network fails, times out (&gt;3s), or location is unavailable, cleanly falls back to user-entered manual AQI and default winter stagnation defaults.

### C. Deterministic Impact Estimator (Pure Python, Non-LLM)
All calculations run deterministically with explicit assumptions and are strictly labelled **"Estimate"**:
1. **Personal PM2.5 Inhalation Reduction (Estimate):**
   - *Assumptions:* Well-fitted N95 respirator reduces inhaled particulate exposure by ~90%; True HEPA purifier in a closed room sized to CADR achieves 80–90% indoor PM2.5 reduction; surgical/cloth masks achieve &lt;20%.
   - *Formula:* $\text{Exposure Reduction \%} = 1 - (1 - \eta_{\text{mask}}) \times (1 - \eta_{\text{indoor}} \cdot f_{\text{indoor}})$.
2. **Commute Carbon & Emission Savings (Estimate):**
   - *Assumptions:* Average petrol car emits ~0.17 kg CO2/km; switching to public transit / electric bus saves ~0.11 kg CO2/km; cycling/walking saves 100% of direct tailpipe emissions.
   - *Formula:* $\text{kg CO2 Saved} = \text{km traveled} \times (\text{EF}_{\text{baseline}} - \text{EF}_{\text{alternative}})$.
3. **Cooking / Heating Exposure Shift (Estimate):**
   - *Assumptions:* Switching solid fuel (wood/coal) to induction/LPG reduces peak kitchen indoor PM2.5 spikes by ~85%.

### D. GenAI Advisory Layer (Gemini API)
- **Role:** Generates empathetic, lifestyle-aligned narrative plans synthesising the user profile, live AQI, and the deterministic impact metrics.
- **Prompt Sanitization:** Strictly sanitizes untrusted user text, bounds lengths, and isolates context with immutable boundaries to prevent prompt injection.

---

## 4. Target Folder Structure

```
d:/Dev/Challenge 6/
├── app/
│   ├── __init__.py
│   ├── config.py           # Pydantic BaseSettings (.env loading, Gemini key)
│   ├── constants.py        # Emission factors, CADR multipliers, WHO/EPA thresholds
│   ├── models/             # Pydantic schemas (UserRequest, AQIResponse, PlanResponse)
│   ├── services/
│   │   ├── air_quality.py  # Open-Meteo client + manual AQI fallback handler
│   │   ├── estimator.py    # Deterministic impact engine (exposure % & CO2 savings)
│   │   ├── sanitizer.py    # Prompt injection defense and input sanitization
│   │   └── gemini.py       # Gemini API client with structured prompt engineering
│   └── routes/
│       ├── __init__.py
│       └── api.py          # FastAPI endpoints (/api/aqi, /api/estimate, /api/plan)
├── static/
│   ├── index.html          # Semantic HTML5 (WCAG 2.1 AA compliant)
│   ├── css/style.css       # High-contrast accessible styling
│   └── js/app.js           # Vanilla JS controller (no heavy frontend frameworks)
├── tests/
│   ├── test_air_quality.py # Open-Meteo parsing and fallback tests
│   ├── test_estimator.py   # Deterministic impact calculation tests
│   ├── test_sanitizer.py   # Security & prompt injection tests
│   └── test_api.py         # FastAPI endpoint integration tests
├── docs/
│   └── ARCHITECTURE.md     # This architecture specification
├── .env.example
├── pyproject.toml
└── README.md
```
