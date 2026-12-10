# Merged CampusPulse dataset

`campus_dataset_merged.csv` combines the current 2025 Task 4 dataset with the supplied 2026 campus CSV. The supplied Open-Meteo JSON enriches/validates the 2026 weather fields; it is not appended as separate weather-only rows. The result has **432,000 records** and **86 columns**.

## Merge decisions

- The two CSV periods do not overlap: current source covers 2025-01-01 through 2025-03-31; supplied source covers 2026-09-03 through 2026-12-01. The JSON contains hourly weather through 2026-12-02 23:00, one day beyond the CSV. No 2026-12-02 campus rows were fabricated.
- Both datasets use room IDs R001-R050. Building IDs and room types agree after normalization (B1/B01 to B01; `computer_lab` to `laboratory`). The same canonical IDs are retained. `configuration_version` distinguishes the source configurations, because capacity and equipment ratings differ between versions.
- `source_dataset`, raw IDs/types/anomaly labels, weather provenance, and `has_detailed_device_data` preserve origin. Missing details are blank, never filled with zero.
- The JSON hourly temperatures and humidity are linearly interpolated onto half-hour records for the 2026 source. Those values match the supplied CSV at its original precision (max difference 0 °C and 0 humidity points).
- The 2025 source keeps its original hourly forward-fill convention so its simulated energy values remain paired with the weather inputs used when they were generated. `weather_alignment_method` makes this difference explicit.
- Common aliases are provided for the existing CampusPulse code: `capacity`, `occupancy`, `outdoor_temperature`, `humidity`, `ac_runtime_hours`, and `computer_runtime_hours`. Their richer-source counterparts are retained too. Use one canonical alias per feature in ML to avoid duplicate inputs.
- `room_type` and `anomaly_type` are normalized for cross-source consistency; original values remain in `source_room_type` and `source_anomaly_type`.
- Current-source `excess_energy_kwh` is calculated as max(observed minus normal, 0). `avoidable_energy_kwh` is derived only for known simulated waste types; it stays blank for unusual readings where avoidability is not established. The supplied source's existing excess/avoidable columns are preserved unchanged.

## Data limitations

The 432,000 energy rows are simulated, not campus meter readings. Open-Meteo weather is historical external data. A long date gap and simulator configuration change separate the two periods; retain `source_dataset` and `configuration_version` in modeling and evaluation. The data should not be presented as 180 continuous days of one measured operating history.

All 50 room IDs have a matched building/type identity, but equipment metadata is source-version-specific. For forecasts, use `normal_energy_kwh` as the target. Exclude observed/excess/avoidable energy, anomaly labels, runtime, and device energy breakdown from future prediction inputs. Use chronological splits on complete timestamps.

See `merge_manifest.json` for row counts, source coverage, and weather matching details. Open-Meteo attribution is required: [Weather data by Open-Meteo.com](https://open-meteo.com/), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
