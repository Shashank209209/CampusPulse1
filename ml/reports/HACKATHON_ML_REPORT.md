# CampusPulse | ML performance and handoff
Team GLITCH — Person 3 — 10 December 2026
**All campus energy and occupancy values are synthetic.** The original models are preserved; only detection thresholds and interval calibration were refined.
## Presentation summary
- 432,000 records, 50 rooms, 3 buildings; 302,400 train / 64,800 validation / 64,800 test.
- LightGBM room MAE **0.0760 kWh**, campus R² **0.9420**.
- Combined retrospective F1 **0.9489**; unusual-consumption recall 31.03% → 66.67%.
- Fresh synthetic stress evaluation: 50,400 rows, F1 0.4844; distribution shift remains severe.
- Weather verification: historical cached fallback, forecast cached fallback; next day generated from cached weather.
## Forecast results
|Level|MAE kWh|RMSE kWh|WAPE %|R²|MAPE %|MAPE coverage|
|---|---:|---:|---:|---:|---:|---:|
|Room|0.0760|0.2379|44.43|0.8566|41.50|13.40%|
|Building|0.8345|1.4510|29.26|0.9278|119.39|100.00%|
|Campus|2.2570|3.8110|26.38|0.9420|113.69|100.00%|
MAPE excludes targets below 0.1 kWh. R² is explained variation, not accuracy.
|Baseline|MAE kWh|RMSE kWh|WAPE %|R²|
|---|---:|---:|---:|---:|
|mean|0.4173|0.6393|243.89|-0.0350|
|previous_day|0.2694|1.0056|157.45|-1.5611|
|previous_week|0.2407|0.9609|140.66|-1.3384|
![Baseline comparison](figures/baseline_comparison.png)
## Anomaly detection
|Evaluation|Precision|Recall|F1|ROC-AUC|PR-AUC|
|---|---:|---:|---:|---:|---:|
|Isolation Forest (historical test)|57.06%|40.14%|0.4713|0.9042|0.5363|
|Combined before refinement|92.77%|96.54%|0.9462|0.9906|0.9408|
|Combined after refinement|92.65%|97.23%|0.9489|0.9903|0.9184|
|Fresh simulator|54.68%|43.47%|0.4844|0.9382|0.4024|
|2025 descriptive, not holdout|39.26%|44.98%|0.4192|0.9785|0.3069|
|Category|Before recall|After recall|
|---|---:|---:|
|MULTIPLE_EQUIPMENT_WASTE|98.74%|98.74%|
|LIGHTS_LEFT_ON|96.19%|96.19%|
|PROJECTOR_LEFT_ON|95.54%|95.54%|
|FANS_LEFT_ON|97.70%|97.70%|
|UNUSUAL_CONSUMPTION|31.03%|66.67%|
|OVERNIGHT_COMPUTERS|96.49%|96.49%|
|EXCESSIVE_AC_USAGE|79.17%|85.42%|
|AC_LEFT_ON|87.84%|87.84%|
|WEEKEND_WASTE|99.64%|99.64%|
|HOLIDAY_WASTE|100.00%|100.00%|
![Category recall comparison](figures/refinement_comparison.png)
![Confusion matrix](figures/confusion_matrix.png)
## Prediction intervals
Nominal 90%; validation-calibrated half-hour absolute residual quantiles at each level.
|Scope|Empirical coverage|Average width kWh|
|---|---:|---:|
|Room|89.06%|0.1677|
|campus|88.19%|7.3483|
|B01|88.04%|3.2626|
|B02|88.12%|2.7662|
|B03|86.81%|2.6731|
![Interval coverage](figures/aggregate_interval_coverage.png)
## SHAP
![SHAP importance](figures/shap_importance.png)
Top features: class_scheduled (0.2140), num_computers (0.0817), installed_power_kw (0.0621), outdoor_temperature_c (0.0402), minutes_to_next_class (0.0380)
Local example: expected 0.03983 kWh, observed 0.11600 kWh. SHAP reconciliation error 8.33e-17 kWh. SHAP explains expected consumption, not physical causality.
## Weather verification
Historical: cached fallback; forecast: cached fallback; next day: generated from cached weather. Cache, alignment and offline behavior verified with fixtures, not live API.
## Architecture
Dataset → validation → chronological split → preprocessing → LightGBM → residual + Isolation Forest + device/timetable/relative-residual evidence → incidents. Forecasts → calibrated intervals + SHAP → JSON inference → teammate FastAPI integration.
## Limitations
- New synthetic scenario uses a different seed and dates, not real data. Candidate frozen before that run; acceptance uses its F1, so a later revision requires a new seed. Historical test is retrospective.
- Missing device telemetry cannot establish individual device causes; legacy descriptive results include training records.
- The fresh simulator has lower detection performance; occupied unusual recall remains incomplete.
- No ASHRAE or real-campus validation. See the weather verification section for current connectivity.
- Half-hour aggregate bounds only; no calibrated hourly/daily/weekly bounds.
## Reproduce
From repository root: `ml\.venv\Scripts\python.exe -m ml.refine_models`, `-m ml.verify_weather`, `-m ml.verify_models`, `-m pytest ml/tests -o cache_dir=ml/.pytest_cache`. See ../docs/ML_INTEGRATION_GUIDE.md for exact API signatures.
## Locked second synthetic evaluation
Independent simulator seed 18473, February 2027, 50,400 records. Thresholds frozen; no tuning or model changes after evaluation.
|Metric|Original|Refined|
|---|---:|---:|
|precision|0.5315|0.5315|
|recall|0.3735|0.3735|
|f1|0.4387|0.4387|
|Category|Rows|Recall before|Recall after|
|---|---:|---:|---:|
|UNUSUAL_READING|122|10.66%|10.66%|
|UNUSUAL_CONSUMPTION|240|36.25%|36.25%|
|AC_LEFT_ON|409|100.00%|100.00%|
|OVERNIGHT_COMPUTERS|392|30.10%|30.10%|
|WEEKEND_WASTE|553|2.53%|2.53%|
This is a more demanding synthetic distribution, not validation on physical campus meters.
## Cached-weather demonstration
Predicted campus energy: 417.24 kWh across 48 intervals and 2400 room intervals.
Repeat latest matching weekday 2026-11-28; not confirmed future timetable
Cached payload; not freshly retrieved in this attempt.
## Challenger retraining
Both estimators retrained on augmented synthetic data; original deployment protected by a non-regression gate.
|Evaluation|Model|MAE kWh|Precision|Recall|F1|Unusual recall|
|---|---|---:|---:|---:|---:|---:|
|historical_validation|original|0.0744|90.96%|97.31%|0.9403|49.11%|
|historical_validation|challenger|0.0691|89.17%|96.83%|0.9284|26.79%|
|synthetic_validation|original|0.0842|52.38%|38.43%|0.4433|41.25%|
|synthetic_validation|challenger|0.0725|57.83%|43.73%|0.4980|23.75%|
|historical_test|original|0.0760|92.63%|96.91%|0.9472|48.28%|
|historical_test|challenger|0.0671|89.92%|96.52%|0.9310|24.14%|
|locked_synthetic_test|original|0.0831|55.28%|41.51%|0.4742|42.08%|
|locked_synthetic_test|challenger|0.0713|61.54%|48.08%|0.5398|28.75%|
Release decision: retain original models. Challenger binaries are isolated from production; see retraining_comparison.json.
## Occupied-hour utilization refinement
Selected on validation only; independent locked test seed 85221 (50,400 synthetic records). High utilization may exploit simulator saturation patterns. Original trained binaries unchanged.
|Evaluation|Stage|Unusual recall|Precision|Recall|F1|
|---|---|---:|---:|---:|---:|
|historical_test|before|48.28%|92.63%|96.91%|0.9472|
|historical_test|after|66.67%|92.65%|97.23%|0.9489|
|locked_synthetic_test|before|37.08%|54.80%|39.22%|0.4572|
|locked_synthetic_test|after|68.33%|54.68%|43.47%|0.4844|
## Automated verification
```
============================= test session starts =============================
platform win32 -- Python 3.14.3, pytest-9.2.0, pluggy-1.7.0
cachedir: ml\.pytest_cache
rootdir: C:\Users\Sbi Csp\Desktop\Project\CampusPulse1
collected 39 items

ml\tests\test_core.py ...........                                        [ 28%]
ml\tests\test_interactive.py ...........                                 [ 56%]
ml\tests\test_refinement.py ........                                     [ 76%]
ml\tests\test_trained_models.py ......                                   [ 92%]
ml\tests\test_weather.py ...                                             [100%]

============================== warnings summary ===============================
ml/tests/test_core.py: 4 warnings
ml/tests/test_interactive.py: 35 warnings
ml/tests/test_refinement.py: 5 warnings
ml/tests/test_trained_models.py: 11 warnings
  C:\Users\Sbi Csp\Desktop\Project\CampusPulse1\ml\feature_engineering.py:24: Pandas4Warning: Series.dt.dayofweek is deprecated and will be removed in a future version. Use Series.dt.day_of_week instead.
    x["hour"], x["minute"], x["day_of_week"], x["month"] = t.dt.hour, t.dt.minute, t.dt.dayofweek, t.dt.month

ml/tests/test_core.py: 4 warnings
ml/tests/test_interactive.py: 35 warnings
ml/tests/test_refinement.py: 5 warnings
ml/tests/test_trained_models.py: 11 warnings
  C:\Users\Sbi Csp\Desktop\Project\CampusPulse1\ml\feature_engineering.py:25: Pandas4Warning: Series.dt.dayofweek is deprecated and will be removed in a future version. Use Series.dt.day_of_week instead.
    x["is_weekend"] = (t.dt.dayofweek >= 5).astype(int)

-- Docs: https://docs.pytest.org/en/stable/how-to/capture-warnings.html
====================== 39 passed, 110 warnings in 19.45s ======================
```
