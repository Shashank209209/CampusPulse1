# CampusPulse Frontend API Guide

This guide matches the current FastAPI routes and Pydantic response schemas. With the bundled dataset and trained artifacts, overview/rooms/anomalies use dataset/model-backed simulated estimates, weather comes from Open-Meteo, forecasts use LightGBM, explanations use SHAP, and optimization/simulation/savings/recommendations use the dataset-backed energy planning service. Dataset energy values are not actual campus meter readings. `USE_MOCK_SERVICES=true` explicitly selects offline mock responses.

## Start the backend

From the repository root in PowerShell, enter `backend/` and run:

```powershell
Set-Location backend
py -m venv .venv
.\.venv\Scripts\Activate.ps1
py -m pip install -r requirements.txt
Copy-Item .env.example .env
py -m uvicorn app.main:app --reload
```

The server listens at `http://127.0.0.1:8000`. Interactive docs are at [`/docs`](http://127.0.0.1:8000/docs); OpenAPI JSON is at [`/openapi.json`](http://127.0.0.1:8000/openapi.json).

**Base URL:** `http://127.0.0.1:8000`
**API prefix:** empty by default. If `API_PREFIX=/v1` is configured, prepend `/v1` to the API paths below. `/health`, `/docs`, and `/openapi.json` remain at the root.

## Routes and response shapes

All response objects include `data_status` and `message`.

| Method and path | Query/body | Response fields |
|---|---|---|
| `GET /api/campus/overview` | — | `total_buildings`, `total_rooms`, `total_energy_consumption_kwh`, `energy_cost`, `energy_trends[]` (`timestamp`, `energy_kwh`) |
| `GET /api/rooms` | `room_id?`, `building?` | `rooms[]` (`room_id`, `building_id`, `room_type`, `capacity`, `equipment[]`, `energy_consumption_kwh`) |
| `GET /api/weather` | `location?` | `location`, `timestamp`, `outdoor_temperature_c`, `humidity_percent` |
| `GET /api/forecast` | `room_id?`, `horizon_hours?` (default 24, range 1–720) | `room_id`, `forecasts[]` (`room_id`, `forecast_timestamp`, `predicted_energy_kwh`, optional uncertainty fields) |
| `GET /api/anomalies` | `room_id?` | `anomalies[]` (`incident_id`, `room_id`, `timestamp`, `anomaly_type`, `evidence[]`, `estimated_avoidable_energy_kwh`) |
| `GET /api/explanations/{id}` | Path `id` | `explanation_id`, `related_incident_id`, `related_prediction_id`, `important_features[]`, `explanation_text` |
| `POST /api/optimize` | JSON: `room_ids`, `objective`, `constraints` | `recommended_schedules[]`, `baseline_energy_kwh`, `optimized_energy_kwh`, `optimization_status` |
| `POST /api/simulate` | JSON: `scenario_name`, `parameters` | `scenario_id`, `input_assumptions`, `simulated_energy_kwh`, `comparison` |
| `GET /api/savings` | `period?` | `energy_saved_kwh`, `money_saved`, `co2_avoided_kg`, `savings_percentage` |
| `GET /api/recommendations` | `room_id?` | `recommendations[]` (`recommendation_id`, `room_id`, `recommendation_text`, `reason`, `estimated_impact`) |
| `GET /api/model/metrics` | — | `model_name`, `mae`, `rmse`, `wape`, `r2`, `anomaly_detection_metrics` |

Energy is in kWh, rated equipment power is in kW, temperature is °C, humidity and savings percentages are percent, and avoided CO₂ is kg. Timestamps serialize as ISO-8601 strings; dataset timestamps are timezone-aware Asia/Kolkata values. Missing values are `null`; absent collections are empty arrays. Room and building IDs use 1–64 letters, digits, dots, underscores, or hyphens. `energy_cost` and `money_saved` use INR only when an approved tariff is configured; without it, those values are `null`.

## JavaScript fetch examples

The helper below parses the backend's JSON errors and raises an `Error` with `status` and `code` properties.

```js
const API_BASE = "http://127.0.0.1:8000";

async function apiFetch(path, options = {}) {
  const response = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers: {
      Accept: "application/json",
      ...(options.body ? { "Content-Type": "application/json" } : {}),
      ...options.headers,
    },
  });
  const body = await response.json();
  if (!response.ok) {
    const error = new Error(body.error?.message ?? "API request failed");
    error.status = response.status;
    error.code = body.error?.code;
    error.details = body.error?.details;
    throw error;
  }
  return body;
}

// GET examples
const overview = await apiFetch("/api/campus/overview");
const rooms = await apiFetch("/api/rooms?room_id=R001&building=B01");
const weather = await apiFetch("/api/weather?location=Campus");
const forecast = await apiFetch("/api/forecast?room_id=R001&horizon_hours=24");
const anomalies = await apiFetch("/api/anomalies?room_id=R001");
const explanation = await apiFetch("/api/explanations/demo-id");
const savings = await apiFetch("/api/savings?period=month");
const recommendations = await apiFetch("/api/recommendations?room_id=R001");
const metrics = await apiFetch("/api/model/metrics");

// POST examples
const optimization = await apiFetch("/api/optimize", {
  method: "POST",
  body: JSON.stringify({ room_ids: ["R-101"], objective: "energy_savings", constraints: {} }),
});
const simulation = await apiFetch("/api/simulate", {
  method: "POST",
  body: JSON.stringify({ scenario_name: "reduced-hours", parameters: { hours: 4 } }),
});
```

## Current data sources and planning behavior

The dataset provider returns simulated values for campus overview, rooms, forecasts, anomalies, model metrics, and explanations. `data_status` remains `simulated` for all energy/model results, distinct from Open-Meteo weather observations:

- Overview: 3 buildings and 50 rooms; total observed energy and daily `energy_trends` describe only the latest source period. `energy_cost` is `null` without a configured tariff.
- Rooms: returns the 50 dataset rooms. Per-room energy describes only the latest source period; room capacity and equipment counts reflect the latest available configuration. Missing equipment values remain `null`, not zero.
- Anomalies: returns Isolation Forest predictions with scores; dataset-provided labels appear separately as evaluation evidence. `estimated_avoidable_energy_kwh` is `null` for model-predicted anomalies.
- Forecasts: returns LightGBM normal-energy predictions at 30-minute timestamps; weather inputs are used where available. Predictions are trained on simulated estimates.
- Weather: current values are from Open-Meteo, use `Asia/Kolkata`, and do not change the simulated status of energy values.
- Explanation: predictions cached during forecast/anomaly requests can be explained; absent explanation IDs return 404. SHAP contributions describe model behavior, not causality.
- Model metrics: chronological held-out metrics are available; MAE/RMSE are kWh and WAPE is a percentage.
- Optimization: uses OR-Tools CP-SAT in 30-minute intervals. The request objective is `energy_savings`, `cost_savings`, or `carbon_reduction`. Supported numeric constraints are `tariff_inr_per_kwh`, `emission_factor_kg_per_kwh`, `comfort_min_c` and `comfort_max_c` (supply as a pair), `max_runtime_seconds` (0.1–30), and `day_offset` (0–60). Class-essential equipment, installed unit counts, and occupied-slot comfort are enforced when required inputs exist. Dataset-backed response status is `completed`, `infeasible`, or `unavailable`; explicit offline mock mode may return `pending`. Inspect `message` for CP-SAT `OPTIMAL`, `FEASIBLE`, `INFEASIBLE`, or `UNKNOWN` detail. No device control occurs.
- Simulation: supports `room_id`, ISO `date` or `day_offset`, `occupancy_multiplier`, `operating_hours` (or compatibility alias `hours`, 0–24), `outdoor_temp_offset_c`, `ac_scheduling` (`baseline`, `off_when_unoccupied`, `class_only`, `always_on`), and `equipment_scheduling` (`baseline`, `occupied_only`, `all_on`). Optional tariff/emissions factors can be supplied if approved. Missing energy inputs remain unavailable; thermal estimates omit occupant heat gain because no calibrated coefficient is provided.
- Savings: `period` accepts `day`, `latest_day`, `week`, `month`, `scenario`, or `latest_scenario`. Latest-day/week/month calculations use the dataset's simulated avoidable-energy estimates only where source coverage is complete. Scenario savings come from the latest in-process optimization or simulation. Money and CO₂ are `null` without configured tariff and grid emissions factors.
- Recommendations: returns advisory text from anomaly, forecast, and schedule data. Estimated impact is included only when the optimizer returns a complete schedule; recommendations do not assert causes or operate equipment.

Example optimization request:

```json
{"room_ids":["R001"],"objective":"energy_savings","constraints":{}}
```

An infeasible result retains the existing schema and can be shown directly by the frontend:

```json
{"data_status":"simulated","message":"... CP-SAT status INFEASIBLE. ...","recommended_schedules":[],"baseline_energy_kwh":1.519553,"optimized_energy_kwh":null,"optimization_status":"infeasible"}
```

The bundled dataset has occupied intervals with indoor temperatures below some configured comfort minima. Since the thermal model only represents AC cooling, optimization can correctly return infeasible. Do not relax constraints in the UI or interpret infeasible as an empty successful plan.

Cold dataset-backed requests are CPU-intensive on a developer machine. In Phase 7 Windows runs, the first campus overview took 43–46 seconds and full-campus anomaly scans took 75–153 seconds; warm overview and anomaly requests took about 0.01 and 3.1–3.4 seconds. The anomaly page allows up to four minutes for the first result and shares identical in-flight GETs. Completed summaries, forecasts, anomalies, and identical proven-optimal or infeasible optimization requests are cached in process; the cache is cleared on backend restart. Keep the loading state visible during the first scan.

## Errors

Validation errors are HTTP 422; missing records are 404; unavailable services are 503; unexpected failures are 500. Error bodies have this form (422 includes `details`):

```json
{"error":{"code":"validation_error","message":"Request validation failed.","details":[{"location":["query","horizon_hours"],"message":"Input should be less than or equal to 720","type":"less_than_equal"}]}}
```

Catch errors around calls and use `error.status` / `error.code`; validation messages are available in `error.details`. Internal exception details are not returned.

## CORS

The default allowed frontend origins include the Vite dev server (`http://localhost:5173` and `http://127.0.0.1:5173`) and common port 3000 origins. They are set in `.env.example`. To allow a different local origin, set `CORS_ORIGINS` in `.env` as a JSON array, for example:

```dotenv
CORS_ORIGINS='["http://localhost:3000","http://127.0.0.1:3000","http://localhost:5173"]'
```

Restart the backend after changing `.env`. Avoid comma-only text; Pydantic Settings expects a JSON list for this field.
