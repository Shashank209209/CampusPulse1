# CampusPulse demo flow

Use the checked-in `demo_report.json` and the dashboard/API integration as one continuous story. The figures below are from this synthetic demonstration run and will change if the seed, sample period, or weather archive is regenerated.

1. **Set the scope:** CampusPulse helps facilities staff identify avoidable room energy use and choose a schedule. This 90-day example has 50 virtual rooms across 3 buildings. The energy readings and timetables are simulated; hourly weather is historical Open-Meteo data. No IoT hardware is needed for this prototype.
2. **Show the alert:** Room R045 is flagged at the local timestamp shown in `demo_report.json`. The room used 1.3435 kWh against a 0.1924 kWh schedule/physics estimate. The interface should show the measured-versus-estimated evidence and the schedule/runtime signal. Keep the injected `ac_left_on` label out of the live alert UI; it is ground truth for evaluation only.
3. **Show the recommendation:** CP-SAT returned `optimal` for the example room-day. The current simulated AC schedule is estimated at 24.0 kWh and the proposed schedule at 7.5 kWh: 16.5 kWh lower for that room-day. At the illustrative ₹8/kWh tariff this is ₹132; CO2 is calculated using the configurable illustrative 0.716 kg/kWh factor. Show the modeled comfort check and state that these are assumptions, not verified campus savings.
4. **Show the evidence limits:** On the held-out synthetic period, the schedule/physics forecast baseline has MAE 0.0831 kWh and WAPE 19.83%, versus 0.0949 kWh and 22.64% for same-time-last-week. The schedule/runtime plus residual detector has precision 0.4239, recall 1.0, and F1 0.5954 against injected labels. These are simulator checks, not real-campus performance; Person 3's LightGBM and Isolation Forest results must be added separately.
5. **Close with feasibility:** The output is a recommendation for a facilities manager to review. The prototype does not switch equipment. A campus pilot could start with existing meter exports and timetable data; validate comfort and savings against measured data before operational use.

## Likely judge questions

- **Are these real campus savings?** No. Energy and savings are simulated estimates. The included weather is historical data and is attributed in the UI/README.
- **Why no IoT hardware?** The prototype demonstrates the decision workflow using existing or sample CSV data. A pilot can integrate available meter feeds later.
- **Does the model know which device is faulty?** The demo alert uses simulated runtime evidence. A real room meter alone cannot prove device-level cause.
- **What is validated?** The included report compares two simple forecast baselines and evaluates a rule detector on a held-out simulated period. No claim of LightGBM/Isolation Forest performance or ASHRAE benchmark is made here.
- **Why is the comfort result trustworthy?** It is not yet validated against a measured building. CP-SAT satisfies the configured simplified thermal model only; real comfort validation is a pilot requirement.
