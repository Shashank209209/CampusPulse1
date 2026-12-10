# Features and leakage
Forecast whitelist is defined in feature_engineering.py; room identity, installed equipment, schedule/expected occupancy, calendar and weather only. No actual runtime, actual occupancy, target labels, observed energy or target components. Room configurations vary by source; inventory is explicit and categories fitted on training only. Unseen categories become missing native categorical values; unknown room/building IDs are rejected at inference. Actual historical weather evaluation does not measure operational forecast accuracy.
Monitoring uses observed energy, forecast residual, actual occupancy and common AC/computer runtime. Ground truth is only used to select normal training examples and calibrate/evaluate detection.

