# CampusPulse REST API Contracts

> **Owners:** Person 1 (Frontend) & Person 2 (Backend)  
> **Base URL (local dev):** `http://localhost:8000`  
> **Content-Type:** `application/json`  
> **Prototype Disclosure:** All endpoints return simulated estimates and model outputs (`is_simulated: true`), not live campus meter measurements.

---

## Health Check
### `GET /health`
Returns service availability.
```json
{
  "status": "ok",
  "service": "campuspulse-api",
  "is_simulated": true
}
```

---

## 1. `GET /api/campus/overview`
Returns campus-level KPIs, building totals, and energy time-series trends.

**Query Params (optional):** `range=7d` (`24h` | `7d` | `30d` | `90d`)

**Response (`200 OK`):**
```json
{
  "is_simulated": true,
  "disclosure": "Simulated campus readings and estimated savings; not measured utility bills.",
  "kpis": {
    "total_observed_kwh": 18420.5,
    "total_normal_kwh": 16180.0,
    "excess_kwh": 2240.5,
    "potential_savings_inr": 17924.0,
    "avoidable_co2_kg": 1613.16,
    "active_anomalies_count": 14,
    "tariff_inr_per_kwh": 8.0,
    "emission_factor_kg_per_kwh": 0.72
  },
  "buildings": [
    {
      "building_id": "BLD_A",
      "name": "Academic Block A",
      "rooms_count": 20,
      "observed_kwh": 7850.2,
      "normal_kwh": 6920.0,
      "excess_kwh": 930.2
    }
  ],
  "trend": [
    {
      "timestamp": "2026-09-01T09:00:00+05:30",
      "observed_kwh": 142.4,
      "normal_kwh": 124.8
    }
  ]
}
```

---

## 2. `GET /api/rooms`
Returns room metadata, current schedule state, equipment inventory, and simulated consumption.

**Query Params (optional):** `building_id`, `room_type` (`classroom` | `laboratory` | `seminar_hall`), `room_id`

**Response (`200 OK`):**
```json
{
  "is_simulated": true,
  "rooms": [
    {
      "room_id": "LAB_201",
      "building_id": "BLD_A",
      "room_type": "laboratory",
      "capacity": 60,
      "area_sqft": 950.0,
      "installed_power_kw": 14.5,
      "equipment": {
        "num_ac": 2,
        "num_fans": 6,
        "num_lights": 10,
        "num_computers": 40,
        "num_projectors": 1
      },
      "class_scheduled": false,
      "expected_occupancy": 0,
      "indoor_temperature": 23.8,
      "latest_normal_kwh": 0.3,
      "latest_observed_kwh": 3.3,
      "excess_kwh": 3.0,
      "timetable_slots": [
        {
          "start_time": "09:00",
          "end_time": "12:00",
          "course": "CS Lab",
          "expected_occupancy": 45
        }
      ]
    }
  ]
}
```

---

## 3. `GET /api/weather`
Returns Bengaluru weather aligned in `Asia/Kolkata` from Open-Meteo (or local cache).

**Query Params (optional):** `days=7`

**Response (`200 OK`):**
```json
{
  "location": "Bengaluru, IN",
  "timezone": "Asia/Kolkata",
  "source": "open-meteo",
  "is_cached": false,
  "current": {
    "timestamp": "2026-09-01T12:00:00+05:30",
    "outdoor_temperature": 28.6,
    "humidity": 61.0
  },
  "series": [
    {
      "timestamp": "2026-09-01T12:00:00+05:30",
      "outdoor_temperature": 28.6,
      "humidity": 61.0
    }
  ]
}
```

---

## 4. `GET /api/forecast`
Returns future LightGBM load predictions with uncertainty bands and weather overlay.

**Query Params (optional):** `horizon_hours=24` (`24` | `168`), `building_id`, `room_id`

**Response (`200 OK`):**
```json
{
  "is_simulated": true,
  "scope": "campus",
  "horizon_hours": 24,
  "points": [
    {
      "timestamp": "2026-09-02T09:00:00+05:30",
      "predicted_kwh": 128.5,
      "lower_bound_kwh": 118.2,
      "upper_bound_kwh": 139.0,
      "baseline_kwh": 135.0,
      "outdoor_temperature": 27.4
    }
  ]
}
```

---

## 5. `GET /api/anomalies`
Returns detected wastage incidents combining schedule rules, prediction residuals, and Isolation Forest scores.

**Query Params (optional):** `building_id`, `severity` (`high` | `medium` | `low`), `limit=50`

**Response (`200 OK`):**
```json
{
  "is_simulated": true,
  "incidents": [
    {
      "id": "INC-20260901-LAB201-1200",
      "room_id": "LAB_201",
      "building_id": "BLD_A",
      "room_type": "laboratory",
      "start_timestamp": "2026-09-01T12:00:00+05:30",
      "end_timestamp": "2026-09-01T14:30:00+05:30",
      "anomaly_type": "ac_left_on",
      "severity": "high",
      "expected_kwh": 0.9,
      "observed_kwh": 8.4,
      "estimated_avoidable_kwh": 7.5,
      "estimated_cost_inr": 60.0,
      "isolation_forest_score": -0.18,
      "evidence": [
        "No class scheduled between 12:00 and 14:30",
        "Observed draw exceeded LightGBM prediction by +7.5 kWh"
      ]
    }
  ]
}
```

---

## 6. `GET /api/explanations/{id}`
Returns SHAP feature contributions paired with schedule and residual evidence for an incident.  
*Note:* SHAP explains the prediction model, not physical hardware proof.

**Response (`200 OK`):**
```json
{
  "incident_id": "INC-20260901-LAB201-1200",
  "room_id": "LAB_201",
  "note": "SHAP values explain LightGBM model predictions; pair with schedule and residual evidence.",
  "base_value_kwh": 1.15,
  "predicted_kwh": 0.3,
  "observed_kwh": 3.3,
  "shap_contributions": [
    { "feature": "class_scheduled", "value": "false", "shap_value": -0.62 },
    { "feature": "expected_occupancy", "value": 0, "shap_value": -0.34 },
    { "feature": "outdoor_temperature", "value": 29.4, "shap_value": 0.14 },
    { "feature": "num_computers", "value": 40, "shap_value": 0.08 }
  ],
  "schedule_evidence": "Class ended at 12:00; next scheduled slot is 15:00."
}
```

---

## 7. `POST /api/optimize`
Runs OR-Tools CP-SAT ON/OFF schedule optimization for a room or building while respecting class and thermal comfort constraints.

**Request Body:**
```json
{
  "room_id": "LAB_201",
  "date": "2026-09-02",
  "comfort_min_c": 22.0,
  "comfort_max_c": 26.0,
  "min_switch_slots": 1
}
```

**Response (`200 OK`):**
```json
{
  "is_simulated": true,
  "room_id": "LAB_201",
  "date": "2026-09-02",
  "baseline_kwh": 16.5,
  "optimized_kwh": 9.0,
  "energy_saved_kwh": 7.5,
  "money_saved_inr": 60.0,
  "co2_avoided_kg": 5.4,
  "savings_pct": 45.45,
  "comfort_preserved": true,
  "slots": [
    {
      "time": "08:30",
      "class_scheduled": false,
      "current_ac_on": true,
      "optimized_ac_on": true,
      "mode": "pre_cool",
      "simulated_indoor_c": 24.8
    }
  ]
}
```

---

## 8. `POST /api/simulate`
Runs what-if policy/scenario simulations with configurable occupancy, temperature, shutdown rules, and tariff.

**Request Body:**
```json
{
  "occupancy_multiplier": 0.85,
  "outdoor_temp_offset_c": 1.5,
  "shutdown_grace_mins": 15,
  "pre_cool_enabled": true,
  "weekend_setback_enabled": true,
  "tariff_inr_per_kwh": 8.0,
  "emission_factor_kg_per_kwh": 0.72
}
```

**Response (`200 OK`):**
```json
{
  "is_simulated": true,
  "assumptions": {
    "tariff_inr_per_kwh": 8.0,
    "emission_factor_kg_per_kwh": 0.72,
    "note": "Configurable simulation assumptions; comfort constraints enforced."
  },
  "weekly_baseline_kwh": 18420.5,
  "weekly_projected_kwh": 15110.0,
  "energy_saved_kwh": 3310.5,
  "uncertainty_band_kwh": [2980.0, 3640.0],
  "money_saved_inr": 26484.0,
  "co2_avoided_kg": 2383.56,
  "savings_pct": 17.97
}
```

---

## 9. `GET /api/savings`
Returns aggregated kWh, ₹, and $\text{CO}_2$ savings estimates across the campus.

**Response (`200 OK`):**
```json
{
  "is_simulated": true,
  "period": "weekly",
  "baseline_kwh": 18420.5,
  "optimized_kwh": 15380.0,
  "energy_saved_kwh": 3040.5,
  "money_saved_inr": 24324.0,
  "co2_avoided_kg": 2189.16,
  "savings_pct": 16.51,
  "tariff_inr_per_kwh": 8.0,
  "emission_factor_kg_per_kwh": 0.72
}
```

---

## 10. `GET /api/recommendations`
Returns plain-language recommendations derived from already-calculated optimization/anomaly outputs (via LLM API or deterministic template fallback).

**Query Params (optional):** `room_id`, `building_id`

**Response (`200 OK`):**
```json
{
  "is_simulated": true,
  "generator": "template_fallback",
  "recommendations": [
    {
      "id": "REC-1",
      "room_id": "LAB_201",
      "title": "Shut down HVAC after 12:00 PM lab ends",
      "summary": "Observed power remained 3.0 kW above expected levels between 12:00 and 14:30. Switching HVAC off 15 minutes after class saves an estimated 7.5 kWh (₹60.0) per occurrence while keeping 09:00–12:00 comfort intact.",
      "estimated_savings_kwh": 7.5,
      "estimated_savings_inr": 60.0
    }
  ]
}
```

---

## 11. `GET /api/model/metrics`
Returns held-out forecast metrics (LightGBM vs. baselines), anomaly detection metrics, and ASHRAE benchmark disclosure.

**Response (`200 OK`):**
```json
{
  "split_policy": "chronological_70_15_15",
  "ashrae_disclosure": "Trained and evaluated on simulated campus data; ASHRAE GEPIII retained as optional external benchmark.",
  "forecasting": {
    "lightgbm": { "mae": 0.24, "rmse": 0.41, "wape": 6.8, "r2": 0.94 },
    "naive_last_week": { "mae": 0.68, "rmse": 1.05, "wape": 19.2, "r2": 0.71 },
    "schedule_physics_baseline": { "mae": 0.45, "rmse": 0.72, "wape": 12.7, "r2": 0.85 }
  },
  "anomaly_detection": {
    "precision": 0.89,
    "recall": 0.84,
    "f1": 0.86
  }
}
```
