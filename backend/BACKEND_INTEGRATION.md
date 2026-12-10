# CampusPulse Backend Integration

This guide describes the current FastAPI contract for frontend and module integration. Campus overview, rooms, and anomaly reads use `data/campus_dataset_merged.csv.gz`; its energy, occupancy, and anomaly labels are simulated estimates, not meter readings. Overview and room energy values use only the latest source period, and time-series aggregation keeps source/configuration periods separate. Weather, forecasting, explanations, and model metrics use their existing services with placeholder fallback when unavailable. Simulation, optimization, savings, and recommendations use the dataset-backed planning service. All dataset-derived values retain `data_status: "simulated"`.

## Shared contract rules

- Timestamps are Pydantic `datetime` values serialized as ISO-8601 strings. Timezone awareness is not enforced today.
- Energy fields named `*_kwh` are kWh; equipment `rated_power_kw` is kW; outdoor temperature is °C; humidity and savings percentages are percentages; avoided CO₂ is kg.
- Room, building, and explanation IDs must be 1–64 characters: letters, digits, `.`, `_`, or `-`. Example: `R-101`.
- Missing measurements are `null`; empty result collections are `[]`. Responses inherit `data_status` (`simulated`, `placeholder`, or `available`) and `message`.
- Errors use `{"error":{"code":"...","message":"..."}}`; validation errors also include a `details` array with `location`, `message`, and `type`. Invalid queries/bodies are 422; missing records are 404; unavailable services are 503; unexpected failures are 500. Internal exception details are not returned.

```json
{"error":{"code":"validation_error","message":"Request validation failed.","details":[{"location":["query","horizon_hours"],"message":"Input should be less than or equal to 720","type":"less_than_equal"}]}}
```

## Existing endpoint contracts

| Method and path | Query or request body | Response structure | Units, timestamps, IDs | Relevant errors |
|---|---|---|---|---|
| `GET /api/campus/overview` | None | `CampusOverviewResponse`: `total_buildings`, `total_rooms`, `total_energy_consumption_kwh`, `energy_cost`, `energy_trends[]` (`timestamp`, `energy_kwh`) | Energy in kWh; `energy_cost` currency is not defined | 503 if service unavailable; 500 unexpected failure |
| `GET /api/rooms` | Optional `room_id`, `building` | `RoomsResponse`: `rooms[]`; each room has `room_id`, `building_id`, `room_type`, `capacity`, `equipment[]`, `energy_consumption_kwh` | IDs follow shared format; equipment may include `rated_power_kw`; energy in kWh | 422 invalid IDs; 503/500 service failures |
| `GET /api/weather` | Optional `location` (1–120 nonblank chars) | `WeatherResponse`: `location`, `timestamp`, `outdoor_temperature_c`, `humidity_percent` | °C, percent, datetime | 422 invalid location; 503/500 service failures |
| `GET /api/forecast` | Optional `room_id`; `horizon_hours` defaults to 24 and must be 1–720 | `ForecastResponse`: optional `room_id`, `forecasts[]` with `room_id`, `forecast_timestamp`, `predicted_energy_kwh`, optional uncertainty bounds/level | Energy and bounds in kWh; timestamps are datetime; uncertainty level is between 0 and 1 (its statistical meaning is not yet specified) | 422 invalid ID/horizon; 503/500 service failures |
| `GET /api/anomalies` | Optional `room_id` | `AnomaliesResponse`: `anomalies[]` with `incident_id`, `room_id`, `timestamp`, `anomaly_type`, `evidence[]`, optional `estimated_avoidable_energy_kwh` | Energy in kWh; IDs follow shared room format | 422 invalid room ID; 503/500 service failures |
| `GET /api/explanations/{id}` | Path ID (shared 1–64 character format) | `ExplanationResponse`: `explanation_id`, optional `related_incident_id`/`related_prediction_id`, `important_features[]` (`feature`, optional `value`/`contribution`), optional `explanation_text` | IDs are strings; timestamp is not part of this response | 422 malformed ID; 404 unknown ID; 503/500 service failures |
| `POST /api/optimize` | JSON below; supported objectives: `energy_savings`, `cost_savings`, `carbon_reduction`; numeric constraints must be finite and non-negative | `OptimizationResponse`: `recommended_schedules[]`, optional `baseline_energy_kwh`/`optimized_energy_kwh`, `optimization_status` | Energy in kWh; schedules have equipment/room IDs, ISO times, ISO weekdays 1–7 | 422 invalid body; 503/500 service failures |
| `POST /api/simulate` | JSON below; name is nonblank (max 120); parameters are finite numbers, booleans, or strings up to 200 chars | `SimulationResponse`: optional `scenario_id`, `input_assumptions`, optional `simulated_energy_kwh` and `comparison` | Energy in kWh; signed differences are allowed; strings containing energy/cost/tariff/power/duration-related terms are treated as non-negative numeric quantities | 422 invalid body; 503/500 service failures |
| `GET /api/savings` | Optional nonblank `period` (max 32 chars; no fixed period vocabulary) | `SavingsResponse`: optional `energy_saved_kwh`, `money_saved`, `co2_avoided_kg`, `savings_percentage` | kWh, campus currency (unspecified), kg, percent | 422 invalid period; 503/500 service failures |
| `GET /api/recommendations` | Optional `room_id` | `RecommendationsResponse`: `recommendations[]` with `recommendation_id`, optional `room_id`, `recommendation_text`, optional `reason` and `estimated_impact` | Impact fields use kWh, money, kg CO₂, and percent | 422 invalid room ID; 503/500 service failures |
| `GET /api/model/metrics` | None | `ModelMetricsResponse`: optional `model_name`, `mae`, `rmse`, `wape`, `r2`, `anomaly_detection_metrics` (precision, recall, F1, false-positive rate) | MAE/RMSE target units and WAPE scale are not explicitly defined; anomaly metric values are 0–1 | 503/500 service failures |

### Request examples

```json
{
  "room_ids": ["R-101"],
  "objective": "energy_savings",
  "constraints": {}
}
```

```json
{
  "scenario_name": "reduced-hours",
  "parameters": {"hours": 4}
}
```

### Mock response examples

These show the fallback shapes produced by `MockCampusPulseServices` when `USE_MOCK_SERVICES=true`. With mock mode off, a missing campus dataset returns HTTP 503 rather than silently switching to mock responses. Dataset-backed campus and energy planning routes return dataset-derived values when required rows and inputs are available.

```json
{"data_status":"simulated","message":"Simulated placeholder; no campus integration is connected.","total_buildings":null,"total_rooms":null,"total_energy_consumption_kwh":null,"energy_cost":null,"energy_trends":[]}
```

```json
{"data_status":"simulated","message":"Simulated placeholder; no campus integration is connected.","rooms":[]}
```

```json
{"data_status":"simulated","message":"Simulated placeholder; no campus integration is connected.","location":"Campus","timestamp":null,"outdoor_temperature_c":null,"humidity_percent":null}
```

```json
{"data_status":"simulated","message":"Simulated placeholder; no campus integration is connected.","room_id":"R-101","forecasts":[]}
```

```json
{"data_status":"simulated","message":"Simulated placeholder; no campus integration is connected.","anomalies":[]}
```

```json
{"data_status":"simulated","message":"Simulated placeholder; no campus integration is connected.","explanation_id":"demo-id","related_incident_id":null,"related_prediction_id":null,"important_features":[],"explanation_text":null}
```

```json
{"data_status":"simulated","message":"Simulated placeholder; no campus integration is connected.","recommended_schedules":[],"baseline_energy_kwh":null,"optimized_energy_kwh":null,"optimization_status":"pending"}
```

For the simulation request above, the mock echoes assumptions and leaves computed results unavailable:

```json
{"data_status":"simulated","message":"Simulated placeholder; no campus integration is connected.","scenario_id":null,"input_assumptions":{"hours":4.0},"simulated_energy_kwh":null,"comparison":null}
```

```json
{"data_status":"simulated","message":"Simulated placeholder; no campus integration is connected.","energy_saved_kwh":null,"money_saved":null,"co2_avoided_kg":null,"savings_percentage":null}
```

```json
{"data_status":"simulated","message":"Simulated placeholder; no campus integration is connected.","recommendations":[]}
```

```json
{"data_status":"simulated","message":"Simulated placeholder; no campus integration is connected.","model_name":null,"mae":null,"rmse":null,"wape":null,"r2":null,"anomaly_detection_metrics":null}
```

## Integration ownership and handoff

### Person 3 — weather and ML outputs

Weather, forecast, anomaly detection, SHAP explainability, and model metrics are composed in `get_services()`. Open-Meteo timestamps use `Asia/Kolkata`; LightGBM forecasts `normal_energy_kwh`; Isolation Forest classifications are returned separately from dataset-provided labels. Energy remains simulated. The chronological splits are built per source/configuration period; review `app/services/ml_models.py` before changing features or artifacts.

### Person 4 — campus data and energy calculations

The merged campus dataset is wired to overview, rooms, anomaly labels, and energy planning. Its `observed_energy_kwh` and `normal_energy_kwh` are simulated. The planner uses equipment wattage, installed/active unit counts, runtime minutes, class schedule, expected occupancy, and provided thermal parameters. Optimization uses OR-Tools CP-SAT on a complete 48-interval day within a single source period; it retains essential equipment for scheduled classes and enforces comfort during occupied slots when required parameters exist. It may report `infeasible` or `unavailable`; only optimal solver results are described as proven optimal. Simulation reports modeled comfort violations or missing thermal inputs. Do not calculate money or CO2 without configured factors. Keep source periods separate and retain dataset provenance. Outputs are advisory estimates and do not control equipment.

### Person 1 — frontend

Use the paths and response shapes above (or `/openapi.json`); do not infer live values from `data_status: "simulated"`, `null` fields, or empty lists. Send the two POST bodies as JSON. Handle 422 validation, 404 missing records, 503 unavailable service, and generic 500 responses. The default CORS origins are `http://localhost:3000` and `http://127.0.0.1:3000`; configure `CORS_ORIGINS` if the frontend origin differs.

## Wiring pattern

Routes call the composite `CampusPulseBackend` supplied by `Depends(get_services)` in `app/api/dependencies.py`. Implementations should satisfy the component Protocols in `app/services/interfaces.py` and return the Pydantic response types in `app/schemas/common.py`. Keep module-specific algorithms outside the route layer. To connect modules, provide a small composite adapter that delegates each method to its owner and change only the `get_services()` provider from `MockCampusPulseServices` to that adapter. Tests can replace the provider through FastAPI's `app.dependency_overrides[get_services]`. Keep `data_status="simulated"` for mocks; use `available` only for genuinely connected data.

## Integration checklist

- **Person 3:** supply importable weather/forecast/explanation adapters; confirm timestamp timezone, forecast uncertainty meaning, and model metric units. Coordinate before replacing dataset ground-truth anomaly labels with model detections.
- **Person 4:** confirm assumptions for class-essential loads, thermal feasibility, and how the API should expose solver status; provide approved tariff/currency and emissions factor values if financial/environmental results are needed. Current savings can use source-provided avoidable-energy estimates or scenario/optimization comparisons; these remain estimates.
- **Person 1:** confirm frontend origin for CORS; consume nullable/empty mock shapes and `data_status`; handle the common error shape; align UI fields with `/openapi.json`.
- **Backend owner:** compose the providers in `get_services()`, preserve route paths and schemas, and run the complete test suite after each adapter is wired.

## Decisions for team confirmation

1. Which currency and tariff basis apply to `energy_cost`, `money_saved`, and optimization cost constraints?
2. Are timestamps UTC, and must timezone offsets be required? Current schemas accept naive datetimes.
3. What do forecast `uncertainty_level` and signed scenario differences mean to clients? Model WAPE is returned as a percentage; forecast MAE and RMSE are in kWh.
4. Are the existing optimization status and message sufficient to communicate CP-SAT outcomes, or should a future API version add a structured solver status?
5. Should simulation responses expose modeled comfort violations as a structured field in a future API contract?
