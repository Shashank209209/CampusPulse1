# Backend integration
Import from ml.inference. No training on import. Use the saved trained artifacts; training is not needed for inference.
- predict_batch(rows): list of dictionaries with timestamp (ISO-8601), room/building IDs and all RAW fields from ml.feature_engineering. Returns 30-minute kWh predictions and room-level intervals.
- predict_room_energy(rows, room_id): filters rows by room.
- predict_building_energy(rows, building_id, freq="30min"), predict_campus_energy(rows, freq="30min"): complete room coverage required; aggregates point predictions and calibrated 30-minute bounds; coarser frequencies return point totals only.
- fetch_weather_forecast(start,end), fetch_historical_weather(start,end): JSON objects with source and weather records (timestamps, temperature and humidity). Explicit errors on unavailable weather.
- detect_anomalies(rows): also requires observed_energy_kwh, actual_occupancy, ac_runtime_minutes, computer_runtime_minutes and hour. Returns scores (higher is more abnormal), flags and estimated excess; not guaranteed avoidable energy.
- get_anomaly_incidents(rows): grouped consecutive flagged room slots, evidence and suspected cause.
- explain_prediction(row): SHAP forecast contributions, raw and clipped predictions.
- get_feature_importance(), get_model_metrics(), load_models(): trained artifacts required.
Supply explicit future timetable and configuration, covering every requested interval. For next day or week use 48 or 336 consecutive slots per room. No automatic timetable extrapolation. Catch ValueError for invalid inputs, FileNotFoundError for missing artifacts, RuntimeError for weather and model issues.

## Verified model integration (December 10, 2026)
Both model artifacts were generated and reload equivalence was tested. Use the same environment as training; dependency versions are recorded in models/model_metadata.json. Restart the backend process after retraining to invalidate the cached model loader. Load trusted local artifacts only.

```python
from ml.inference import load_models, predict_batch, get_anomaly_incidents, explain_prediction, get_model_metrics
load_models()  # once during process startup
# rows: list of real input dictionaries; required fields in ml.feature_engineering.RAW plus timestamp
# result = predict_batch(rows)
```

For detection, optionally supply `light_runtime_minutes`, `fan_runtime_minutes`, `projector_runtime_minutes`, alongside the required monitoring inputs. A measured runtime above 15 minutes in an empty unscheduled room more than 30 minutes before its next class can trigger an inspection even below the ML residual threshold. Missing readings do not trigger that rule. The `anomaly_score` field is the Isolation Forest score, not a combined probability; a device-triggered incident can have a low score. The incident is a suspected issue, not a guaranteed saving. Date fields in batch predictions serialize in UTC; incidents preserve Asia/Kolkata offsets. Sample real held-out JSON outputs are in `reports/inference_examples.json`. No backend files were modified.

Run from repository root in Windows CMD:
```
ml\.venv\Scripts\python.exe -m ml.train_pipeline
ml\.venv\Scripts\python.exe -m ml.refine_models
ml\.venv\Scripts\python.exe -m ml.verify_models
ml\.venv\Scripts\python.exe -m pytest ml/tests -o cache_dir=ml/.pytest_cache
```

## Current public contracts (after refinement)

| Import from `ml.inference` | Signature | Return |
|---|---|---|
| load_models | `load_models()` | Internal dict of model objects/config; do not serialize or expose |
| prepare_forecast_features | `prepare_forecast_features(df)` | Internal pandas DataFrame; serialize with `records(frame)` if needed |
| predict_batch | `predict_batch(rows)` | JSON list, each room/slot with point prediction and bounds |
| predict_room_energy | `predict_room_energy(rows, room_id)` | JSON list for selected room |
| predict_building_energy | `predict_building_energy(rows, building_id, freq="30min")` | JSON list of building totals with calibrated half-hour bounds |
| predict_campus_energy | `predict_campus_energy(rows, freq="30min")` | JSON list of campus totals with calibrated half-hour bounds |
| detect_anomalies | `detect_anomalies(rows)` | JSON list with score, flag, excess and detailed-device availability |
| get_anomaly_incidents | `get_anomaly_incidents(rows)` | JSON list of grouped incidents |
| explain_prediction | `explain_prediction(row)` | JSON dict of SHAP contributions |
| get_feature_importance | `get_feature_importance()` | JSON dict of mean absolute SHAP values |
| get_model_metrics | `get_model_metrics()` | JSON dict of evaluation summaries |
| fetch_historical_weather | `fetch_historical_weather(start, end)` | JSON dict with source and records |
| fetch_weather_forecast | `fetch_weather_forecast(start, end)` | JSON dict with source and records |

Weather adapters in `ml.inference` now return JSON; direct `ml.weather_service` functions retain DataFrames with source metadata. Use the explicit `RAW` forecast whitelist and timestamp, not ground truth. Aggregated half-hour intervals are calibrated from simultaneous total residuals separately for every building and campus, not from sums of room intervals. Other frequencies return point sums only; missing time slots are not silently zero-filled. Occupied scheduled intervals may be flagged if residual exceeds 0.05 kWh and 70% of predicted energy (denominator floor 0.1 kWh). Missing device readings are not treated as active or zero; aggregate monitoring remains available and the response identifies missing detail. No ground-truth labels are returned by anomaly inference.

Run `ml\.venv\Scripts\python.exe -m ml.verify_weather` to attempt the real next-day forecast using the latest matching weekday schedule as explicitly assumed. The current host cannot resolve Open-Meteo hosts; do not label synthetic or stale weather as live. Reproducible backend examples are in `reports/inference_examples.json`.



### Copy-paste request example
Use `reports/backend_request_examples.json` for complete worked request payloads
(room, all 50 rooms at a common timestamp, and monitoring with optional runtime
fields). Responses are in `reports/inference_examples.json`; the monitoring
example includes its actual response. For a FastAPI handler, pass the decoded
list of dictionaries directly to the corresponding inference function.
`prepare_forecast_features` and `load_models` are internal helpers, not HTTP
response bodies. The fixture-based next-day workflow verifies 48 campus
intervals and 2,400 room intervals; it is not evidence of live API access.

## December 11 verification
The deployed models were retained after a challenger retraining experiment failed the historical non-regression gate. No changes to imports or startup are required. The December 12 forecast produced 417.24 kWh using the existing cached weather payload and an assumed Saturday schedule. Fresh API requests bypassing cache failed DNS; cached data provenance was not independently verified during this run. Do not label the cached forecast as a freshly retrieved live forecast.

## December 11 occupied-hour refinement
The selected model binaries are unchanged. The combined detector additionally flags
scheduled occupied intervals with measured consumption above 93% of installed
half-hour capacity and positive forecast residual above 0.005 kWh. This is a
suspected anomaly, not proof of waste; it may exploit synthetic saturation patterns.
Historical unusual recall 48.28% to 66.67%; locked synthetic unusual recall
37.08% to 68.33%. See reports/occupied_utilization_evaluation.json. Restart the
backend process to reload thresholds. Weather verification supports strict fresh
requests using `python -m ml.verify_weather --live` and public weather adapters
accept `force_refresh=True`. A strict refresh raises on network failure instead
of silently returning cached data; the verification CLI labels any cache fallback.

## Person 3 integration
The default ML provider now uses this module directly from the FastAPI backend.
The selected model binaries and evaluation reports are unchanged. Set backend
`ML_MODEL_SOURCE=backend` only to explicitly select the older backend implementation.
The new API parity tests exercise actual saved model inference, not training.
