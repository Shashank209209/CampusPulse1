# CampusPulse ML (Person 3)
Read-only input: data/campus_dataset_merged.csv.gz. Two 90-day simulated datasets (2025 and 2026), not continuous real meter history. The equipment configurations differ. Use actual future room inventory, timetable and weather for inference. No actual future occupancy or runtime belongs in forecasting.
## Setup (Python 3.12 or 3.13 recommended)
From repository root:
```powershell
python -m venv ml/.venv
ml/.venv/Scripts/python -m pip install -r ml/requirements.txt
ml/.venv/Scripts/python -m ml.train_pipeline
ml/.venv/Scripts/python -m ml.refine_models
ml/.venv/Scripts/python -m ml.verify_weather
ml/.venv/Scripts/python -m ml.verify_models
ml/.venv/Scripts/python -m pytest ml/tests -o cache_dir=ml/.pytest_cache
```
Training and verification completed on Python 3.14.3 using the existing ml/.venv. Models are in models/ and actual evaluation metrics in reports/. Tested direct dependency pins are in requirements-tested.txt. The refinement command preserves the trained model binaries and calibrates aggregate intervals and anomaly rules; an independent synthetic scenario tests generalization. See reports/HACKATHON_ML_REPORT.md for actual results and limitations.
See docs/ML_INTEGRATION_GUIDE.md and docs/ML_FEATURE_GUIDE.md. ASHRAE GEPIII external evaluation not performed.


## Independent evaluation and handoff
```cmd
ml\.venv\Scripts\python.exe -B -m ml.evaluate_locked_synthetic
ml\.venv\Scripts\python.exe -B -m ml.generate_hackathon_report
```
The second synthetic evaluation uses a locked seed and writes only the evaluation report.
For inference-only installation, use the tested Python 3.14.3 environment and
`requirements-tested.txt` with saved artifacts; do not retrain at backend startup.

## Challenger retraining (December 11)
Run from the repository root: `ml\.venv\Scripts\python.exe -B -m ml.retrain_challenger`.
This trains both estimators against a new synthetic augmentation protocol and stores experimental binaries in ignored `ml/cache/retraining_challenger/`. The report `ml/reports/retraining_comparison.json` records historical and new locked synthetic evaluations. The candidate improved forecast MAE and synthetic F1, but reduced historical F1 and unusual-consumption recall. The original deployed bundle remains unchanged.

## Robust multi-seed simulation profile
The robust challenger trains across three additional simulator seeds, omits room ID (the simulator changes equipment inventory while reusing room IDs), calibrates anomaly thresholds on historical plus three simulator validation seeds, and evaluates against three locked simulator seeds. Reproduce it with:

```powershell
ml\.venv\Scripts\python.exe -B -m ml.robust_challenger
ml\.venv\Scripts\python.exe -B -m ml.publish_robust_profile
```

This creates `ml/models/robust_candidate/` and profile-specific reports under `ml/reports/robust_candidate/`. The current production profile remains the default. To try the candidate in the backend, set `CAMPUSPULSE_ML_PROFILE=robust_candidate` before starting the backend; restart the process after changing it. In PowerShell: `$env:CAMPUSPULSE_ML_PROFILE = 'robust_candidate'`. Use `production` to return to the baseline. Metrics and SHAP importance follow the selected profile. The candidate passed the documented locked synthetic gates, but all scenarios still use the same simulator family; real-campus data and ASHRAE evaluation remain necessary before changing the production default.

## Interactive ML testing (Windows PowerShell)

From the CampusPulse1 repository root, run:

```powershell
python -m ml.test_models_interactive
```

If the system Python lacks ML packages, the module automatically launches the existing
`ml/.venv/Scripts/python.exe` interpreter. You can also explicitly use:

```powershell
.\ml\.venv\Scripts\python.exe -m ml.test_models_interactive
```

Choose 1-17 to inspect model artifacts and hyperparameters, evaluate the saved metrics,
compare the rejected challenger with deployed models, replay historical synthetic
records, create hypothetical device scenarios, view SHAP and intervals, or test weather.
Enter an available room/building, a date in YYYY-MM-DD or DD/MM/YYYY format and a 30-minute local
IST time in HH:MM format. Press Enter to accept a printed valid default; type ? at
the date prompt to list all available dates by number; enter a number or press Enter for the latest valid date. Invalid dates prompt again. Dataset periods: 2025-01-01 to 2025-03-31 and 2026-09-03 to 2026-12-01; individual scenarios may restrict these further. All historical records and hypothetical
scenarios are synthetic. Hypothetical anomaly results are not guaranteed detections.
The CLI uses saved model artifacts only and does not retrain or alter saved metrics.
Weather option 16 attempts direct requests with a temporary isolated cache and
labels any cached fallback. Choose 17 or press Ctrl+C to exit.

## Latest occupied-hour refinement
The selected threshold rule is evaluated in reports/occupied_utilization_evaluation.json.
The old deployed metrics are preserved in reports/anomaly_metrics_before_occupied_utilization.json.
Use `python -m ml.verify_weather --live` in the ML environment to force actual
weather requests and label fallback explicitly. Real campus validation is pending.
