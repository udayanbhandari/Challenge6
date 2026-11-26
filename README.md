# Urban Air Quality Assistant

An evidence-based, GenAI-powered web application engineered for families navigating severe winter smog, hazardous PM2.5 spikes, and atmospheric thermal inversions.

---

## 1. Purpose

During severe winter smog episodes in urban basins (e.g., Indo-Gangetic Plains, Salt Lake City Basin, Northern China Plain), nocturnal radiation inversions trap vehicle tailpipe exhaust, industrial emissions, and biomass smoke in a shallow planetary boundary layer (< 300m).

The **Urban Air Quality Assistant** empowers households to:
1. **Navigate daily routines** around the diurnal smog cycle, avoiding peak ground-level traps (07:00–09:30 AM).
2. **Implement high-efficiency indoor air hacks** (true HEPA filtration, targeted 13:00–14:30 afternoon solar dispersion airing, and weatherization).
3. **Adopt sustainable alternatives** (modal transit shifts and clean electric induction cooking).
4. **View transparent deterministic impact estimates** showing inhaled PM2.5 reduction and avoided CO2 emissions with stated assumptions.

---

## 2. Architecture Diagram

```mermaid
flowchart TD
    User["User / Family Profile\n(City, Demographics, Commute, Fuel, Budget)"] --> FE["Vanilla Frontend (static/)\n(WCAG 2.1 AA, textContent Only)"]
    FE -->|"POST /api/plan\n(Strict JSON Payload)"| ASGI["FastAPI ASGI Middleware\n(Rate Limit 60/min, Strict CSP)"]
    
    subgraph Backend Core ["FastAPI Backend (app/)"]
        ASGI --> Pydantic["Pydantic Validation (app/models.py)\n(Strict bounds, extra='forbid')"]
        
        Pydantic --> AQService["Air Quality Service (app/services/air_quality.py)\n(Open-Meteo Geocoding & Air Quality API)"]
        Pydantic --> ImpactService["Impact Estimator (app/services/impact.py)\n(Deterministic Pure Functions)"]
        
        AQService -->|"Live or Fallback AQI"| PlanService["Assistant Orchestrator (app/services/assistant.py)"]
        ImpactService -->|"Pre-computed Estimates & Assumptions"| PlanService
        
        PlanService --> PromptBuilder["Prompt Builder (app/services/prompt_builder.py)\n(Injection Sanitizer & Boundary Delimiters)"]
        
        PromptBuilder -->|"Strict Data Prompt"| GenAI{"Gemini API Key Available?"}
        
        GenAI -->|Yes| Gemini["Google Gemini API\n(Structured JSON Output)"]
        GenAI -->|No / API Failure| Fallback["Deterministic Rule-Based Fallback Plan\n(Inversion & Medical Heuristics)"]
        
        Gemini -->|"JSON Response"| CleanJSON["JSON Sanitizer & Validator\n(Markdown Fence Removal)"]
        CleanJSON -->|Valid| Escape["HTML Entity Escaper\n(XSS Prevention)"]
        CleanJSON -->|Malformed| Fallback
        Fallback --> Escape
    end
    
    Escape -->|"200 OK + AssistantPlan"| FE
    FE --> Display["Accessible UI Display\n(Live AQI Card, Impact Metrics, Plan Actions)"]
```

---

## 3. Key Features

- **Live Meteorological & Smog Tracking**: Fetches real-time PM2.5, PM10, and US AQI via Open-Meteo (free, no API key required) with automatic geocoding and resilient manual AQI fallback.
- **Deterministic Impact Calculations**: Computes transparent estimates for:
  - Inhaled PM2.5 particulate reduction percentage (mask type + HEPA + weatherization).
  - Daily commute CO2 emissions avoided by shifting to public transit.
  - Indoor kitchen particulate smoke spike reduction by fuel type.
  - Every calculation is labeled `"Estimate"` and displays full mathematical assumptions.
- **GenAI Personalization + Safe Fallback**: Uses Google Gemini to generate structured schedules and hacks. If Gemini is unreachable or unconfigured, cleanly falls back to an evidence-based deterministic rule engine.
- **Prompt Injection Defense**: Strips control characters, caps input lengths, surrounds inputs with explicit data delimiters, and instructs the model to ignore embedded directives.
- **Defense in Depth**: Pure ASGI rate limiting (sliding window), strict Content Security Policy (`script-src 'self'`, `style-src 'self'`, zero inline scripts/styles), and HTML entity escaping on all model outputs.
- **WCAG 2.1 AA Compliance**: Semantic landmarks, keyboard skip link, single `<h1>`, visible `:focus-visible` indicators, $\ge 44\text{px}$ touch targets, `aria-live` containers, `role="alert"`, and non-color-dependent status badges.

---

## 4. Setup & Installation

### Prerequisites
- Python 3.11 or higher (Python 3.12 recommended)
- A modern web browser

### Local Setup
```bash
# Clone or navigate to the repository
cd "Urban Air Quality Assistant"

# Create a virtual environment
python -m venv .venv

# Activate the virtual environment
# Windows (PowerShell):
.venv\Scripts\Activate.ps1
# Linux / macOS:
source .venv/bin/activate

# Install production and development dependencies
pip install -r requirements-dev.txt
```

---

## 5. Environment Variables

Copy the provided `.env.example` to `.env`:
```bash
cp .env.example .env
```

| Variable | Type | Default | Description |
|---|---|---|---|
| `APP_ENV` | string | `development` | Environment name (`development`, `testing`, `production`) |
| `APP_HOST` | string | `127.0.0.1` | Local bind address |
| `APP_PORT` | integer | `8000` | Local bind port |
| `DEBUG` | boolean | `false` | Enable verbose debugging |
| `GEMINI_API_KEY` | string | `""` | Optional Google AI Studio key for GenAI synthesis |
| `GEMINI_MODEL` | string | `gemini-3.8-flash` | Gemini model name |
| `HTTP_TIMEOUT_SECONDS`| float | `3.0` | Timeout for Open-Meteo HTTP requests |
| `RATE_LIMIT_PER_MINUTE`| integer | `60` | Maximum requests per rolling minute per IP |
| `CORS_ORIGINS` | string | `http://localhost:8000,http://127.0.0.1:8000` | Permitted CORS origins |

---

## 6. Running the Application

Using **Make**:
```bash
# Start local server
make run

# Run linting and type checks
make lint

# Run automated tests with coverage
make test

# Auto-format codebase
make format
```

Or using **Uvicorn directly**:
```bash
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```
Navigate to [http://localhost:8000](http://localhost:8000) to access the web application.

---

## 7. Running Tests & Quality Verification

The test suite achieves **>95% test coverage** without external network dependencies:

```bash
# Run pytest with coverage report
pytest --cov=app --cov-report=term-missing

# Run ruff linting (E, F, I, B, UP, SIM, C90, D)
ruff check .

# Check formatting
ruff format --check .

# Run mypy strict type checker
mypy app backend tests
```

---

## 8. Deployment Guidelines (Google Cloud Run & Containers)

### Google Cloud Run Deployment

Google Cloud Run provides serverless container execution that scales to zero when idle. Secrets such as `GEMINI_API_KEY` are mounted via **Google Cloud Secret Manager** and are never baked into container images or checked into source control.

#### Step 1: Store Secret in Google Secret Manager
```bash
# Create the secret in Secret Manager
echo -n "your-gemini-api-key" | gcloud secrets create gemini-api-key --data-file=-

# Grant Cloud Run service account access to the secret
PROJECT_NUMBER=$(gcloud projects describe $(gcloud config get-value project) --format='value(projectNumber)')
gcloud secrets add-iam-policy-binding gemini-api-key \
    --member="serviceAccount:${PROJECT_NUMBER}-compute@developer.gserviceaccount.com" \
    --role="roles/secretmanager.secretAccessor"
```

#### Step 2: Deploy Container to Cloud Run
```bash
gcloud run deploy urban-air-quality-assistant \
    --source . \
    --platform managed \
    --region us-central1 \
    --allow-unauthenticated \
    --set-secrets="GEMINI_API_KEY=gemini-api-key:latest" \
    --set-env-vars="APP_ENV=production,RATE_LIMIT_PER_MINUTE=60,HTTP_TIMEOUT_SECONDS=3.0,CACHE_TTL_SECONDS=300"
```

### Production Docker Container (Multi-Stage & Non-Root)

The project includes a production multi-stage [`Dockerfile`](file:///d:/Dev/Challenge%206/Dockerfile):
- **Stage 1 (`builder`)**: Compiles dependencies in `python:3.12-slim`.
- **Stage 2 (`runner`)**: Minimal runtime image with an unprivileged non-root user (`appuser`, UID 10001).
- **Healthcheck**: Uses Python built-in standard library to ping `/api/health` without requiring `curl`.
- **Port Dynamic Binding**: Executes `uvicorn` using `${PORT:-8080}` as injected by Google Cloud Run.

```bash
# Build local container
docker build -t urban-air-quality-assistant:latest .

# Run container locally
docker run -p 8080:8080 --env-file .env urban-air-quality-assistant:latest
```

### Reverse Proxy & Security Best Practices
- **Reverse Proxy**: Terminate TLS at Cloudflare or Nginx. Forward `X-Forwarded-For` and `X-Forwarded-Proto`.
- **CORS**: Set `CORS_ORIGINS` to the exact production domain (no wildcards).
- **Process Isolation**: Container runs as unprivileged user (`appuser`, UID 10001).
- **Monitoring**: Automated health check is exposed at `GET /api/health`.

---

## 9. Accessibility & Security Notes

### Accessibility (WCAG 2.1 AA)
- **Landmarks & Structure**: Semantic `<header>`, `<main id="main-content">`, `<section>`, and `<footer>` tags with a single top-level `<h1>`.
- **Skip Link**: Top-of-page keyboard skip link (`href="#main-content"`) visible on tab focus.
- **Labels & Descriptions**: Form controls have explicit `<label for="...">` elements and `aria-describedby` hint text.
- **Contrast & Motion**: Text contrast ratios exceed $4.5:1$. Full respect for `@media (prefers-reduced-motion)` and `@media (prefers-color-scheme: dark)`.
- **Target Size**: Interactive elements enforce a minimum touch target size of $44\text{px} \times 44\text{px}$.
- **Screen Reader Feedback**: Dynamic status updates and error banners broadcast via `aria-live="polite"` and `role="alert"`.

### Security Hardening
- **Content Security Policy (CSP)**: `default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; object-src 'none'; base-uri 'self'; frame-ancestors 'none'`.
- **Client DOM Safety**: Frontend exclusively uses `textContent` and DOM nodes (`document.createElement`), completely banning `innerHTML`.
- **Input Validation**: All requests are validated against strict Pydantic schemas with `extra="forbid"` to reject unknown or malicious payload injections.
- **Rate Limiting**: Pure ASGI sliding-window token bucket prevents DoS and brute-force traffic.
- **Prompt Injection Defense**: User strings are stripped of control characters, capped in length, and isolated inside structured data boundaries with explicit instructions to the LLM to ignore embedded commands.

---

## 10. Limitations & Disclaimer

> [!WARNING]
> **Medical Disclaimer**: Guidance provided by the Urban Air Quality Assistant is strictly for environmental exposure reduction and lifestyle adaptation. It is **not** a substitute for professional medical advice, diagnosis, or clinical treatment. Individuals with asthma, COPD, cardiovascular conditions, or acute respiratory distress must consult a licensed healthcare professional or contact emergency services immediately.

- **Air Quality Data Proximity**: Live measurements from Open-Meteo represent municipal and satellite monitoring grid points and may differ from hyper-local street-corner microclimates.
- **Estimates**: Inhaled particulate reduction and carbon savings are deterministic empirical calculations based on standard engineering factors (AHAM, US EPA, and ARAI coefficients); actual savings depend on individual fit, room leakage, and travel speeds.
