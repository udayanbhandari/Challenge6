/**
 * Urban Air Quality Assistant - Vanilla Accessible Client Application
 * Strictly adheres to WCAG 2.1 AA and CSP (uses textContent exclusively).
 */

(() => {
  'use strict';

  // DOM Elements
  const form = document.getElementById('profile-form');
  const cityInput = document.getElementById('city-input');
  const cityError = document.getElementById('city-error');
  const manualAqiInput = document.getElementById('manual-aqi-input');
  const chkChildren = document.getElementById('chk-children');
  const chkInfants = document.getElementById('chk-infants');
  const chkElderly = document.getElementById('chk-elderly');
  const chkAsthma = document.getElementById('chk-asthma');
  const commuteModeSelect = document.getElementById('commute-mode-select');
  const commuteDistanceInput = document.getElementById('commute-distance-input');
  const maskTypeSelect = document.getElementById('mask-type-select');
  const homeTypeSelect = document.getElementById('home-type-select');
  const roomAreaInput = document.getElementById('room-area-input');
  const cookingFuelSelect = document.getElementById('cooking-fuel-select');
  const budgetLevelSelect = document.getElementById('budget-level-select');
  const chkHepa = document.getElementById('chk-hepa');
  const chkWeatherized = document.getElementById('chk-weatherized');
  const submitBtn = document.getElementById('submit-btn');

  // Status & Display Elements
  const statusLive = document.getElementById('status-live');
  const errorContainer = document.getElementById('error-container');
  const errorTitle = document.getElementById('error-title');
  const errorDesc = document.getElementById('error-desc');
  const resultsContainer = document.getElementById('results-container');

  // Result Card Elements
  const aqiVal = document.getElementById('aqi-val');
  const aqiCategoryText = document.getElementById('aqi-category-text');
  const aqiIcon = document.getElementById('aqi-icon');
  const aqiCategoryBadge = document.getElementById('aqi-category-badge');
  const aqiLocation = document.getElementById('aqi-location');
  const aqiSource = document.getElementById('aqi-source');
  const aqiDriver = document.getElementById('aqi-driver');
  const aqiPm25 = document.getElementById('aqi-pm25');
  const aqiPm10 = document.getElementById('aqi-pm10');

  const impactGrid = document.getElementById('impact-grid');
  const routinesList = document.getElementById('routines-list');
  const indoorList = document.getElementById('indoor-list');
  const alternativesList = document.getElementById('alternatives-list');
  const planDisclaimer = document.getElementById('plan-disclaimer');

  /**
   * Announce state updates to screen readers via aria-live.
   * @param {string} text - Message to announce.
   */
  function announceStatus(text) {
    if (statusLive) {
      statusLive.textContent = text;
    }
  }

  /**
   * Display friendly accessible error card.
   * @param {string} title - High-level error summary.
   * @param {string} desc - Actionable guidance for user.
   */
  function showError(title, desc) {
    if (errorContainer) {
      errorTitle.textContent = title;
      errorDesc.textContent = desc;
      errorContainer.classList.remove('hidden');
    }
    announceStatus(`Error: ${title}. ${desc}`);
  }

  /**
   * Clear error state.
   */
  function clearError() {
    if (errorContainer) {
      errorContainer.classList.add('hidden');
    }
    if (cityError) {
      cityError.textContent = '';
    }
    cityInput.removeAttribute('aria-invalid');
  }

  /**
   * Map AQI category to text descriptor, icon symbol, and accessible styling.
   * Never relies on color alone.
   * @param {string} category - EPA Category.
   */
  function getAqiVisuals(category) {
    switch (category) {
      case 'Good':
        return { icon: '[Safe / OK]', symbol: '\u25CF' };
      case 'Moderate':
        return { icon: '[Moderate / Fair]', symbol: '\u25A0' };
      case 'Unhealthy for Sensitive Groups':
        return { icon: '[Caution / Sensitive Risk]', symbol: '\u25B2' };
      case 'Unhealthy':
        return { icon: '[Warning / High Smog]', symbol: '\u25C6' };
      case 'Very Unhealthy':
        return { icon: '[Alert / Emergency Trap]', symbol: '\u26A0' };
      default:
        return { icon: '[Hazardous / Stay Indoors]', symbol: '\u2620' };
    }
  }

  /**
   * Create an accessible DOM card for a plan recommendation.
   * Strictly uses textContent to prevent XSS.
   * @param {object} item - PlanItem object.
   */
  function createPlanItemCard(item) {
    const card = document.createElement('div');
    card.className = 'plan-item-card';

    const top = document.createElement('div');
    top.className = 'plan-item-top';

    const title = document.createElement('h3');
    title.className = 'plan-item-title';
    title.textContent = item.title;

    const cost = document.createElement('span');
    cost.className = 'plan-cost-pill';
    cost.textContent = `Cost: ${item.estimated_cost}`;

    top.appendChild(title);
    top.appendChild(cost);

    const rec = document.createElement('p');
    rec.className = 'plan-recommendation';
    rec.textContent = item.recommendation;

    const whyBox = document.createElement('div');
    whyBox.className = 'plan-why-box';

    const whyTitle = document.createElement('strong');
    whyTitle.textContent = 'Why this helps: ';

    const whyText = document.createTextNode(item.why_it_helps);

    whyBox.appendChild(whyTitle);
    whyBox.appendChild(whyText);

    card.appendChild(top);
    card.appendChild(rec);
    card.appendChild(whyBox);

    return card;
  }

  /**
   * Create an accessible impact estimate card with explicit assumptions.
   * @param {object} est - SingleEstimate object.
   */
  function createImpactCard(est) {
    const card = document.createElement('div');
    card.className = 'impact-card';

    const header = document.createElement('div');
    header.className = 'impact-header';

    const name = document.createElement('span');
    name.className = 'impact-metric-name';
    name.textContent = est.metric_name;

    const badge = document.createElement('span');
    badge.className = 'estimate-badge';
    badge.textContent = est.label;

    header.appendChild(name);
    header.appendChild(badge);

    const valRow = document.createElement('div');
    valRow.className = 'impact-value-row';

    const num = document.createElement('span');
    num.className = 'impact-num';
    num.textContent = est.value.toString();

    const unit = document.createElement('span');
    unit.className = 'impact-unit';
    unit.textContent = est.unit;

    valRow.appendChild(num);
    valRow.appendChild(unit);

    const exp = document.createElement('p');
    exp.className = 'impact-explanation';
    exp.textContent = est.explanation;

    const box = document.createElement('div');
    box.className = 'assumptions-box';

    const boxTitle = document.createElement('div');
    boxTitle.className = 'assumptions-title';
    boxTitle.textContent = 'Assumptions (transparent model):';

    const list = document.createElement('ul');
    list.className = 'assumptions-list';

    est.assumptions.forEach((assump) => {
      const li = document.createElement('li');
      li.textContent = assump;
      list.appendChild(li);
    });

    box.appendChild(boxTitle);
    box.appendChild(list);

    card.appendChild(header);
    card.appendChild(valRow);
    card.appendChild(exp);
    card.appendChild(box);

    return card;
  }

  /**
   * Render complete plan and air quality data to the DOM.
   * @param {object} plan - AssistantPlan payload from /api/plan.
   */
  function renderPlan(plan) {
    // Show live AI busy notice if rule-based fallback was used
    const aiNotice = document.getElementById('ai-notice');
    if (aiNotice) {
      if (!plan.ai_generated) {
        aiNotice.classList.remove('hidden');
      } else {
        aiNotice.classList.add('hidden');
      }
    }

    // Air Quality Status
    aqiVal.textContent = plan.aqi.toString();
    aqiLocation.textContent = plan.city;
    aqiSource.textContent = 'Open-Meteo Air Quality API';

    const visuals = getAqiVisuals(plan.aqi_category);
    aqiIcon.textContent = visuals.symbol;
    const driverText = plan.driving_pollutant ? ` (Driven by ${plan.driving_pollutant})` : '';
    aqiCategoryText.textContent = `${plan.aqi_category} ${visuals.icon}${driverText}`;

    if (aqiDriver && plan.driving_pollutant) {
      aqiDriver.textContent = plan.driving_pollutant;
    }

    const pm25Text = typeof plan.pm25 === 'number' ? plan.pm25.toFixed(1) : '--';
    const pm10Text = typeof plan.pm10 === 'number' ? plan.pm10.toFixed(1) : '--';
    aqiPm25.textContent = `${pm25Text} \u00B5g/m\u00B3`;
    aqiPm10.textContent = `${pm10Text} \u00B5g/m\u00B3`;

    // Clear and populate Impact Estimates
    impactGrid.replaceChildren();
    if (plan.impact) {
      impactGrid.appendChild(createImpactCard(plan.impact.inhaled_pm25_reduction_pct));
      impactGrid.appendChild(createImpactCard(plan.impact.commute_co2_saved_kg));
      impactGrid.appendChild(createImpactCard(plan.impact.kitchen_pm25_spike_reduction_pct));
    }

    // Populate Routines
    routinesList.replaceChildren();
    plan.routines.forEach((item) => {
      routinesList.appendChild(createPlanItemCard(item));
    });

    // Populate Indoor Hacks
    indoorList.replaceChildren();
    plan.indoor_hacks.forEach((item) => {
      indoorList.appendChild(createPlanItemCard(item));
    });

    // Populate Sustainable Alternatives
    alternativesList.replaceChildren();
    plan.sustainable_alternatives.forEach((item) => {
      alternativesList.appendChild(createPlanItemCard(item));
    });

    // Medical Disclaimer
    if (plan.disclaimer) {
      planDisclaimer.textContent = plan.disclaimer;
    }

    // Reveal results
    resultsContainer.classList.remove('hidden');
    announceStatus(`Personalized plan generated for ${plan.city}. Current AQI is ${plan.aqi}.`);

    // Smoothly scroll to results
    resultsContainer.scrollIntoView({ behavior: 'smooth' });
  }

  /**
   * Handle form submission, input validation, and asynchronous plan retrieval.
   * @param {Event} e - Submit event.
   */
  async function handleSubmit(e) {
    e.preventDefault();
    clearError();

    const city = cityInput.value.trim();
    if (!city || city.length < 2) {
      cityInput.setAttribute('aria-invalid', 'true');
      cityError.textContent = 'Please enter a valid city or area name (at least 2 characters).';
      cityInput.focus();
      return;
    }

    const manualVal = manualAqiInput.value.trim();
    const manualAqi = manualVal !== '' ? parseInt(manualVal, 10) : null;
    const commuteDist = parseFloat(commuteDistanceInput.value) || 10.0;
    const roomArea = parseFloat(roomAreaInput.value) || 250.0;
    const hasHepa = chkHepa.checked;

    // Strict schema payload matching app.models.UserProfile
    const payload = {
      city: city,
      manual_aqi_fallback: manualAqi,
      household: {
        has_children: chkChildren.checked,
        has_infants: chkInfants.checked,
        has_elderly: chkElderly.checked,
        has_asthma_respiratory: chkAsthma.checked,
        total_occupants: 3,
      },
      commute_mode: commuteModeSelect.value,
      commute_distance_km: commuteDist,
      home_assets: {
        home_type: homeTypeSelect.value,
        room_area_sqft: roomArea,
        has_air_purifier: hasHepa,
        purifier_cadr_cfm: hasHepa ? 180.0 : 0.0,
        has_hepa_filter: hasHepa,
        is_weatherized: chkWeatherized.checked,
        ventilation_type: 'natural_windows',
      },
      cooking_fuel: cookingFuelSelect.value,
      budget_level: budgetLevelSelect.value,
      mask_type: maskTypeSelect.value,
    };

    // Enter Loading State
    submitBtn.disabled = true;
    submitBtn.textContent = 'Analyzing Air Quality & Sizing Hacks...';
    announceStatus('Retrieving live air quality data and generating personalized action plan...');

    try {
      const response = await fetch('/api/plan', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'Accept': 'application/json',
        },
        body: JSON.stringify(payload),
      });

      if (!response.ok) {
        const errorData = await response.json().catch(() => ({}));
        let message = 'Service temporarily unavailable. Please try again.';
        if (typeof errorData.detail === 'string') {
          message = errorData.detail;
        } else if (Array.isArray(errorData.detail)) {
          // Format FastAPI 422 validation errors into readable text
          message = errorData.detail
            .map((item) => {
              const field = Array.isArray(item.loc) ? item.loc.slice(1).join('.') : 'Field';
              return `${field}: ${item.msg || 'Invalid value'}`;
            })
            .join('; ');
        } else if (errorData.detail && typeof errorData.detail === 'object') {
          message = JSON.stringify(errorData.detail);
        }
        throw new Error(message);
      }

      const planData = await response.json();
      renderPlan(planData);
    } catch (err) {
      showError(
        'Could Not Retrieve Plan',
        err.message || 'Network communication error. Please verify your connection.'
      );
    } finally {
      submitBtn.disabled = false;
      submitBtn.textContent = 'Get My Personalized Plan \u2192';
    }
  }

  // Initialize Event Listeners
  form.addEventListener('submit', handleSubmit);
})();
