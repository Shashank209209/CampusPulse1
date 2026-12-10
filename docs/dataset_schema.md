# Unified Campus Dataset Schema (`data/campus_dataset.csv`)

> **Owners:** Person 3 (Data & ML) & Person 4 (Simulation & Optimization)  
> **Granularity:** One room per 30-minute interval (`50 rooms × 90 days × 48 intervals/day = 216,000 rows`)  
> **Timezone:** `Asia/Kolkata` (ISO-8601 timestamps)

---

## 1. Campus Composition (Baseline Virtual Campus)
* **Buildings (`3`):** e.g., `BLD_A`, `BLD_B`, `BLD_C`
* **Rooms (`50` total):** `30` classrooms, `15` laboratories, `5` seminar halls

---

## 2. Agreed Column Definitions

### A. Identifiers
| Column | Type | Example | Notes |
| :--- | :--- | :--- | :--- |
| `timestamp` | `string` (ISO-8601) | `2026-09-01T09:00:00+05:30` | 30-minute boundary in `Asia/Kolkata` |
| `building_id` | `string` | `BLD_A` | One of 3 campus buildings |
| `room_id` | `string` | `LAB_201` | Unique identifier across 50 rooms |
| `room_type` | `string` (enum) | `laboratory` | `classroom` \| `laboratory` \| `seminar_hall` |

### B. Room & Calendar
| Column | Type | Example | Notes |
| :--- | :--- | :--- | :--- |
| `capacity` | `int` | `60` | Maximum room seating capacity |
| `area_sqft` | `float` | `950.0` | Room floor area |
| `hour` | `int` | `9` | Hour of day (`0`–`23`) |
| `day_of_week` | `int` | `1` | Monday=`0` … Sunday=`6` |
| `is_weekend` | `bool` | `false` | `true` for Saturday/Sunday |
| `is_holiday` | `bool` | `false` | Academic holiday flag |

### C. Schedule & Aggregate Occupancy
| Column | Type | Example | Notes |
| :--- | :--- | :--- | :--- |
| `class_scheduled` | `bool` | `true` | Whether timetable has an active class/lab |
| `expected_occupancy` | `int` | `42` | Aggregate headcount estimate (no individual tracking) |
| `minutes_to_next_class` | `int` | `30` | Minutes until next scheduled session (`-1` or `999` if none same day) |

### D. Equipment Inventory
| Column | Type | Example | Notes |
| :--- | :--- | :--- | :--- |
| `num_ac` | `int` | `2` | Installed AC units |
| `num_fans` | `int` | `6` | Installed ceiling/wall fans |
| `num_lights` | `int` | `10` | Installed lighting fixtures |
| `num_computers` | `int` | `40` | Installed lab/room PCs |
| `num_projectors` | `int` | `1` | Installed projectors |
| `installed_power_kw` | `float` | `14.5` | Total rated equipment capacity in kW |

### E. Environment (Weather & Thermal)
| Column | Type | Example | Notes |
| :--- | :--- | :--- | :--- |
| `outdoor_temperature` | `float` | `29.4` | Open-Meteo Bengaluru °C (hourly aligned to 30-min) |
| `humidity` | `float` | `64.0` | Open-Meteo relative humidity (%) |
| `indoor_temperature` | `float` | `24.5` | Simulated indoor °C from thermal model |

### F. Simulation Outputs & Anomaly Labels
| Column | Type | Example | Notes |
| :--- | :--- | :--- | :--- |
| `normal_energy_kwh` | `float` | `0.30` | Expected energy in kWh (`power_W * units * 0.5h / 1000`) |
| `observed_energy_kwh` | `float` | `3.30` | Simulated observed consumption (includes injected anomalies) |
| `is_anomaly` | `bool` | `true` | Ground-truth flag for injected waste/anomaly |
| `anomaly_type` | `string` | `ac_left_on` | `none` \| `ac_left_on` \| `overnight_computers` \| `weekend_waste` \| `unexplained_spike` \| `unscheduled_class` |
| `ac_runtime_mins` | `int` | `30` | Simulated AC active minutes in interval (`0`–`30`) |
| `lights_runtime_mins` | `int` | `30` | Simulated lighting active minutes (`0`–`30`) |
| `computers_runtime_mins` | `int` | `0` | Simulated computer active minutes (`0`–`30`) |

---

## 3. Data Leakage & ML Split Rules
* **Forecasting target (`y`):** `normal_energy_kwh`
* **Forbidden forecasting inputs (`X`):** `observed_energy_kwh`, `is_anomaly`, `anomaly_type`, and runtime fields (`*_runtime_mins`) MUST NOT be used as features when predicting `normal_energy_kwh`.
* **Chronological split:** Split at complete timestamp boundaries (`70%` train / `15%` validation / `15%` test) with zero future leakage.
* **Legitimate exceptions:** Simulated `unscheduled_class` intervals represent valid occupancy/usage outside the fixed timetable and should be handled cleanly without false wastage alerts where occupancy/essential loads apply.
