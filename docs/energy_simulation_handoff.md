# Task 4: Energy Simulation & Optimization

Person 4's software-only implementation is in [`simulation/`](../simulation/README.md). It provides the reproducible campus simulator, timetable, thermal model, anomaly labels, OR-Tools CP-SAT schedule optimizer, scenario interface, and transparent savings calculator. No IoT hardware is required, and recommendations do not actuate equipment.

## Merged campus dataset

The unified custom dataset is [`data/campus_dataset_merged.csv.gz`](../data/campus_dataset_merged.csv.gz) (432,000 rows, 86 columns). It combines the existing 2025 simulated campus data and the supplied 2026 simulated data, with the supplied Open-Meteo weather JSON aligned to 2026 half-hour rows. It is compressed for repository size; pandas can read it directly with `pd.read_csv("data/campus_dataset_merged.csv.gz")`, or decompress it with Python's `gzip` module. Provenance and crosswalk details are in [`energy_dataset_merge_notes.md`](energy_dataset_merge_notes.md) and [`merge_manifest.json`](merge_manifest.json).

All campus electricity, room schedules, occupancy, anomaly labels, and savings are simulated estimates. Open-Meteo supplies historical weather context and is attributed in the dataset notes. ASHRAE GEPIII remains an optional external benchmark, not the primary dataset. The two source periods have a long gap and differing simulator configurations; retain `source_dataset` and `configuration_version`, and do not describe the records as continuous measured history.

## Run from repository root

```powershell
python -m pip install -r simulation/requirements.txt
python -m simulation.generate_dataset --output data/campus_dataset.csv
python -m simulation.demo_pipeline --dataset data/campus_dataset_merged.csv.gz --output simulation/demo_report_merged.json
```

For historical weather, add `--open-meteo --latitude 12.9716 --longitude 77.5946` and set the desired date range. Weather requests cache under `data/weather_cache/`. See the simulation README for API details, module roles, optimizer input shape, and leakage-safe forecasting guidance.
