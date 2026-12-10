# Model card

## December 10 refinement (supersedes older combined-detector figures below)
Original model binaries are preserved. Relative residual rule selected on chronological validation (0.05 kWh minimum, 70% of forecast with 0.1 kWh denominator floor). Historical occupied anomaly recall 31.03% to 48.28%; combined precision 92.63%, recall 96.91%, F1 0.9472. Fresh 50,400-row simulator evaluation uses seed 91371 and independent injection seed 91372; F1 0.4615 both before and after, indicating substantial distribution shift. It is an independent synthetic scenario but used as an acceptance gate, not evidence of real-world performance. Legacy missing readings remain unknown and the output flags incomplete telemetry. Building/campus half-hour intervals are now independently calibrated, but hourly/daily/weekly bounds are not. Live Open-Meteo endpoints failed DNS. 25 tests passed; see reports/refinement_metrics.json and reports/HACKATHON_ML_REPORT.md.
Trained LightGBM shared room regression and Isolation Forest trained on normal records with temporally separated auxiliary forecasts. Chronological 70/15/15 split over full timestamps. Validation selects model and ML thresholds. The original test summary was inspected before adding a conservative device-runtime rule, confirmed against validation records; the improved detector's held-out results are therefore retrospective, not a fresh blind benchmark. Absolute validation residual 90th percentile gives a room-level empirical interval (89.06% test coverage, 0.16769 kWh average width); not a guarantee under shift. Aggregate point forecasts sum room kWh, no aggregate uncertainty. High scores are not probabilities. Synthetic labels cannot establish real campus performance. ASHRAE external benchmark not performed. Both models were trained, reloaded and verified; 20 tests passed. The combined detector catches 96.54% of test anomalies, but unusual occupied-hour consumption recall is just 31.03%. Detailed device evidence is unavailable for the older 2025 schema, so performance on that schema may differ.


## December 11 occupied utilization refinement (current deployment)
Original binaries retained; validation-selected 93% installed half-hour capacity
and residual above 0.005 kWh rule only applies to scheduled occupied intervals.
Retrospective unusual recall 66.67%; locked synthetic unusual recall 68.33%.
See occupied_utilization_evaluation.json. Synthetic saturation may inflate this
rule's apparent value; physical campus validation remains pending.
