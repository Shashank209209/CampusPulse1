# CampusPulse backend

FastAPI backend for the CampusPulse Smart Campus Energy Management project.

## Run locally

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
uvicorn app.main:app --reload
```

Swagger UI is available at `/docs`; OpenAPI JSON is at `/openapi.json`.

For a hosted deployment, configure the service root directory as `backend/`, install
`requirements.txt`, and use `python run.py` as the start command. The launcher binds
to `0.0.0.0` and uses the platform-provided `PORT` (falling back to `8000` for
local use). Set `CORS_ORIGINS` in the backend host to a JSON array containing the
exact deployed frontend origin(s). Set `VITE_API_BASE_URL` in the frontend host
to the backend's public origin before building the frontend; the Vite `/api` proxy
is development-only and is not included in production builds.

## Dataset and model artifacts

The bundled `data/campus_dataset_merged.csv.gz` contains simulated energy estimates, not actual meter readings. Campus overview and room endpoints aggregate the dataset. The two historical periods stay separate. Weather uses Open-Meteo; LightGBM forecasts `normal_energy_kwh`; Isolation Forest classifies unusual energy records; SHAP provides explanations for LightGBM predictions; model metrics use chronological held-out data. These endpoints keep simulated-energy labeling.

Model artifacts are loaded from `models/`. Training is an offline operation and does not happen at API startup. To train or refresh artifacts from `backend/`:

```powershell
py -m app.services.ml_models --dataset data/campus_dataset_merged.csv.gz --output models
```

When model artifacts are missing or invalid, forecasting and model metrics fall back to their existing empty placeholder responses, and anomaly reads fall back to dataset-provided labels. With `USE_MOCK_SERVICES=false`, a missing campus dataset returns HTTP 503 instead of silently selecting mock data. Set `USE_MOCK_SERVICES=true` to run all routes with offline mock services and without weather API calls.

Open-Meteo requests use the configured campus location and `Asia/Kolkata` timestamps. The archive service may not yet have the most recent historical days; forecasts beyond Open-Meteo's published forecast window are passed to the model with missing weather inputs. Weather values are external weather observations; energy values remain simulated dataset estimates.

## Environment and API assumptions

`APP_ENV` accepts `development` or `production`. `CORS_ORIGINS` is a JSON array of allowed browser origins; see `.env.example`. Requests receive an `X-Request-ID` response header, also included in request and exception logs.

- Room, building, and explanation identifiers are 1–64 characters using letters, digits, dots, underscores, or hyphens.
- Optimization objectives are `energy_savings`, `cost_savings`, and `carbon_reduction`; its numeric constraints are finite and non-negative.
- Simulation values may be finite numbers, booleans, or short strings. Numeric values whose names imply energy, cost, tariff, power, or duration must be non-negative.
- Energy is in kWh, power in kW, temperature in °C, humidity and percentages in percent, and avoided emissions in kg. Forecast MAE/RMSE are in kWh; WAPE is a percentage.
- Missing values remain `null`; unavailable collections are empty lists. Energy cost and monetary savings remain unavailable without a configured tariff.

## Service integration

Routes call the `CampusPulseBackend` supplied by `Depends(get_services)` in `app/api/dependencies.py`. Component protocols live in `app/services/interfaces.py`; response contracts live in `app/schemas/common.py`. Tests can replace the provider with FastAPI's `app.dependency_overrides[get_services]`.

## Energy planning endpoints

`POST /api/optimize`, `POST /api/simulate`, `GET /api/savings`, and `GET /api/recommendations` use the dataset-backed planner through the same service provider. Energy is modeled from equipment watts × active units × runtime hours; thermal estimates use each row's thermal capacity, heat transfer, AC COP, indoor/outdoor temperature, and comfort bounds. Missing equipment or thermal inputs remain unavailable. Class schedules and expected occupancy constrain optimized schedules; the CP-SAT optimizer uses 30-minute intervals and reports infeasible/unavailable results without claiming optimality. The simulator omits occupant heat gain because no calibrated parameter is available. All outputs are simulated estimates and do not control devices.

Tariff and emissions factors are unset by default. Configure `ELECTRICITY_TARIFF_INR_PER_KWH` and `GRID_EMISSION_FACTOR_KG_PER_KWH` only with team-approved values; otherwise money saved and CO₂ avoided are `null`. Optimization can be limited with `OPTIMIZATION_MAX_RUNTIME_SECONDS` (0.1–30 seconds; default 5). The simulation parameter `hours` remains accepted as an alias for `operating_hours`; do not send both.

The current source dataset has some occupied intervals whose indoor temperatures are below the configured minimum. Since this thermal model only models AC cooling, those intervals can make an otherwise valid optimization infeasible. Explicit comfort overrides are available through the optimization constraints, but should only be used when approved for that scenario.

## Tests

```powershell
py -m pytest
```

## Selected Person 3 model integration
The default provider is `ML_MODEL_SOURCE=person3` and uses the saved artifacts in
`../ml/models/` through `ml.inference`. The older backend model bundle is retained
as an explicit alternative via `ML_MODEL_SOURCE=backend`. Neither provider trains
at startup. Missing selected artifacts fail explicitly; there is no silent model switch.
Use a single Python environment containing both ML and backend dependencies.
From the repository root:

```powershell
.\ml\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
cd backend
..\ml\.venv\Scripts\python.exe -m uvicorn app.main:app --port 8000
```

Forecast responses keep per-room points and add optional `campus_forecasts`,
with independently calibrated campus bounds. The frontend must not sum room
uncertainty bounds as though they were 90% campus bounds. Future inputs reuse
the latest matching weekday timetable, with explicitly disclosed historical
template weather for missing Open-Meteo slots. Anomaly results use the selected
combined detector; residual excess is not asserted as verified avoidable energy.
