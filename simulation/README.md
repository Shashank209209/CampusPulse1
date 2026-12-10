# CampusPulse | Energy Simulation & Optimization

Task 4 implementation for the CampusPulse software-only prototype. It generates a reproducible synthetic campus, exports a unified half-hour room dataset, models indoor temperature, recommends AC schedules with OR-Tools CP-SAT, and calculates transparent what-if savings estimates.

## Scope and ownership

- The CSV is the main custom campus dataset. It contains 50 virtual rooms in 3 buildings: 30 classrooms, 15 laboratories, and 5 seminar halls.
- The default demo produces 90 days at 30-minute resolution (216,000 room-interval records), giving chronological train/validation/test periods with multiple weekdays and weekends. Change the duration with `--days`.
- Weather is context data, not a meter reading. The merged dataset is at `../data/campus_dataset_merged.csv.gz`; it includes Open-Meteo historical hourly weather aligned with the 2026 rows. The simulator also has a synthetic fallback for offline use. API results are cached in `../data/weather_cache/`.
- No IoT equipment is needed: all electricity readings are generated in software and carry `data_kind=simulated`.
- ASHRAE is not the primary dataset. It can be used later as an optional, separate benchmark; this generated CSV is not ASHRAE validation.
- Optimization returns recommendations only. It never controls campus devices.

## Generate a dataset

Run these commands from the repository root:

```powershell
python -m pip install -r simulation/requirements.txt
python -m simulation.generate_dataset --output data/campus_dataset.csv
```

To use historical Open-Meteo weather for a campus location:

```powershell
python -m simulation.generate_dataset --output data/campus_dataset.csv --open-meteo --latitude 12.9716 --longitude 77.5946 --start-date 2025-01-01 --days 14
```

The unified merged dataset is committed as `data/campus_dataset_merged.csv.gz`; the raw CSV is intentionally compressed for repository size. pandas can read it directly with `pd.read_csv("data/campus_dataset_merged.csv.gz")`.

Or provide an hourly CSV with `timestamp,outdoor_temperature,humidity`. Open-Meteo hourly temperature and relative humidity are aligned onto half-hour slots by forward filling. Requests are cached locally so a later run can work without another request.

## Modules

| File | Purpose / integration point |
|---|---|
| `campus_simulator.py` | Campus inventory, recurring schedule/occupancy, normal and observed kWh, equipment runtime, anomaly labels, unified schema |
| `generate_dataset.py` | CLI to write `campus_dataset.csv`; accepts synthetic, CSV, or Open-Meteo weather |
| `weather_service.py` | Optional Open-Meteo historical hourly temperature/humidity adapter and cache; Person 3 can reuse it |
| `thermal_simulator.py` | Transparent discrete indoor-temperature estimate; parameters are assumptions, not calibrated values |
| `energy_optimizer.py` | Preferred OR-Tools CP-SAT optimizer; safe deterministic fallback if OR-Tools is absent |
| `scenario_simulator.py` | Occupancy/weather what-if inputs, optimized schedule, baseline comparison and savings object |
| `savings_calculator.py` | Energy, configurable tariff, configurable CO2 factor and optional uncertainty range |
| `demo_pipeline.py` | End-to-end evaluation report: forecast baselines, held-out detector metrics, alert evidence, CP-SAT schedule and scenario savings |
| `demo_report.json` | Reproducible structured report for API/dashboard handoff |
| [`../docs/energy_simulation_demo.md`](../docs/energy_simulation_demo.md) | Judge-facing narrative, result caveats, and concise answers to likely questions |

## Dataset handoff to Person 3

Forecasting target: `normal_energy_kwh`. Forecast features can include room/equipment metadata, schedule, expected occupancy, calendar fields, and weather known at prediction time. Do not use `observed_energy_kwh`, `is_anomaly`, `anomaly_type`, `device`, or device-runtime fields as forecasting inputs. Those columns are outcomes/evaluation labels or post-event evidence. `occupancy` is realized simulated occupancy; use `expected_occupancy` for a strictly prospective forecast.

Each record is one room × timestamp; timestamps are ISO-8601 with the `Asia/Kolkata` offset. The data currently includes all-weather fields directly in the one CSV, avoiding joins for the first demo.

### Merged 2025 + 2026 dataset

`../data/campus_dataset_merged.csv.gz` combines the existing 2025 records with the supplied 2026 campus records. It contains 432,000 half-hour room records, 50 matched room IDs, and 86 columns. The JSON hourly weather file was aligned to the 2026 rows; it was not appended as separate weather-only records. The two campus CSV periods do not overlap, and the JSON's extra December 2 weather day has no campus energy rows, so none were fabricated.

Room IDs are retained across the two source periods because the building and room-type mappings match. Use `configuration_version` and `source_dataset` to account for the changed simulated capacity/equipment values. Blank fields mean unavailable in that source schema, not zero. See [the merge notes](../docs/energy_dataset_merge_notes.md) and [merge manifest](../docs/merge_manifest.json) for the exact crosswalk and checks.

For the combined dataset, the simple demo pipeline can be pointed at the merged file:

```powershell
python -m simulation.demo_pipeline --dataset data/campus_dataset_merged.csv.gz --output simulation/demo_report_merged.json
```

Forecast with the canonical aliases `capacity`, `expected_occupancy`, `class_scheduled`, `outdoor_temperature`, `humidity`, and equipment counts. Don't feed both an alias and its matching source-specific counterpart (for example, `capacity` and `room_capacity`) as separate features. Keep `configuration_version`/`source_dataset` as provenance indicators and use chronological complete-timestamp splits; the gap between the two source periods is not continuous operating history.

## Optimizer call shape

```python
from energy_optimizer import optimize_schedule

slots = [
    {"outdoor_temperature_c": 31, "occupancy_fraction": 0.0,
     "class_scheduled": False, "ac_available": True},
    {"outdoor_temperature_c": 30, "occupancy_fraction": 0.75,
     "class_scheduled": True, "ac_available": True},
]
result = optimize_schedule(slots, ac_power_kw=3.0)
```

The returned object has `status`, `engine`, a binary half-hour `schedule`, `energy_kwh`, `cost`, and modeled `indoor_temperature_c`. Occupied class slots receive comfort constraints; the AC compressor is not forced on if the room already meets comfort. Set `require_ac_for_class=True` only when the scenario requires it, or mark other `required_on` slots. Keep essential non-AC loads outside the controllable AC circuit. OR-Tools is used when installed. The fallback keeps a local demo runnable, but the project submission should install the declared dependency and use CP-SAT.

## Assumptions and limits

- Equipment ratings, schedules, occupancy, thermal parameters, readings, and injected anomalies are synthetic assumptions.
- Anomaly types include AC left on, overnight computers, weekend waste, and unusual readings. A room-level high reading does not identify a physical appliance fault.
- The thermal model is intentionally simplified and unvalidated; its comfort check is a simulated estimate.
- Tariff defaults to ₹8/kWh and the grid emission factor defaults to 0.716 kg CO2/kWh as configurable illustrative inputs. Replace both with documented project-approved values before making operational claims.
- Savings are estimates based on schedule energy differences. They are not measured or verified outcomes.
- LightGBM and Isolation Forest are consumed downstream by Person 3; this Task 4 package provides labels and leakage-aware feature boundaries, not those models.

## Team handoff

Person 2 can call `simulate_scenario()` or `optimize_schedule()` behind `/api/optimize` and `/api/simulate`. Person 3 can consume the merged dataset at `data/campus_dataset_merged.csv.gz` and reuse `simulation.weather_service`. Coordinate any schema changes with both before changing the CSV contract.

## Run the evaluation demo

```powershell
python -m simulation.demo_pipeline --output simulation/demo_report.json
```

This writes `demo_report.json`, which can be used as a backend/frontend contract for the alert, held-out simple-baseline metrics, optimizer schedule, and savings estimate. The script evaluates forecast baselines and a residual/runtime-rule detector only; it does not claim LightGBM or Isolation Forest results. The validation threshold uses simulator labels only to isolate known-normal validation rows, then freezes the threshold before the test period. Show the synthetic label separately from the alert evidence.

The current 90-day sample's held-out schedule/physics baseline reports MAE 0.0831 kWh, RMSE 0.21 kWh, WAPE 19.83%, and R² 0.9133; same-time-last-week reports MAE 0.0949 kWh, RMSE 0.2606 kWh, WAPE 22.64%, and R² 0.8665. The schedule/runtime plus residual rule reports precision 0.4239, recall 1.0, F1 0.5954, and false-positive rate 0.0166 on injected anomalies. These figures characterize this simulator only. The runtime detector is recall-oriented and still produces false alerts; Person 3 should compare/tune Isolation Forest against this baseline.

The included weather sample is from Open-Meteo and its values were aligned to half-hour slots; simulated energy rows remain synthetic. Give weather attribution in the UI/presentation: [Weather data by Open-Meteo.com](https://open-meteo.com/), under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Indicate that the data was aligned/resampled. The simulator source labels this weather `open_meteo_archive`.
