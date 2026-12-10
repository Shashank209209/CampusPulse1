# CampusPulse — Smart Campus Energy Management

> **CODERED’26 · Track 5 · PS9 (Sustainable Smart Campus Operations)**  
> **Team GLITCH:** Saumya Srivastava (Leader) · Naitik Raj · Shashank Kumar · Saksham Sharma

CampusPulse is a closed-loop smart campus energy prototype (`simulate → predict → detect → optimize → explain & what-if`) that forecasts electricity load, identifies avoidable schedule-driven waste, recommends comfort-preserving ON/OFF schedules, and translates structured outputs into plain-language facility recommendations.

---

## Prototype & Data Disclosures

1. **Simulated Data Disclosure:** All electricity consumption readings, baseline comparisons, indoor comfort estimates, and financial/carbon savings in this prototype are **simulated estimates** generated from a virtual campus model and configurable assumptions—not live campus meter measurements or verified utility savings.
2. **ASHRAE GEPIII Disclosure:** The original pitch references ASHRAE Great Energy Predictor III (GEPIII) for separate building-level forecast validation. In the prototype scope, ASHRAE GEPIII is an **optional external benchmark** (not required to run the core application); any omission or separate benchmark run must be explicitly reported alongside model metrics.
3. **Responsible AI & Privacy:** Occupancy modeling uses **aggregate scheduled/expected occupancy only**. There is **no individual tracking** and **no face or person identification**. Comfort-protection constraints and essential loads are enforced inside the optimizer.
4. **No Physical Hardware Control:** This prototype outputs **actionable schedule recommendations** rather than directly actuating physical campus equipment.

---

## Repository Structure & Ownership

```text
campuspulse/
├── README.md                    # [ALL] Setup, assumptions & disclosures
├── .gitignore                   # [P2]
├── docs/
│   ├── api_contracts.md         # [P1 & P2] Agreed JSON schemas for all 11 endpoints
│   └── dataset_schema.md        # [P3 & P4] Agreed unified CSV columns & types
├── data/                        # Generated CSVs (gitignored), weather cache, saved models
├── simulation/                  # [P4] Virtual campus, anomalies, thermal model, CP-SAT optimizer
├── ml/                          # [P3] Open-Meteo sync, LightGBM, Isolation Forest, SHAP
├── backend/                     # [P2] FastAPI REST API + LLM/template recommendation service
└── frontend/                    # [P1] React + Plotly 6-page dashboard
```

### Team Branching & Collaboration Rules
* **Person 1 (Frontend — `frontend/`):** `feat/frontend-p1`
* **Person 2 (Backend — `backend/`):** `feat/backend-p2`
* **Person 3 (Data & ML — `ml/`):** `feat/ml-p3`
* **Person 4 (Simulation & Optimization — `simulation/`):** `feat/sim-p4`
* **Rule:** Only modify files inside your assigned top-level directory (`docs/` changes are coordinated on Day 1).

---

## Core Prototype Assumptions (Baseline)

* **Virtual Campus:** 3 buildings, 50 rooms (`30` classrooms, `15` laboratories, `5` seminar halls).
* **Temporal Resolution:** 30-minute intervals over 90 days (`50 × 90 × 48 = 216,000` rows) in `Asia/Kolkata` timezone.
* **Weather:** Bengaluru historical/forecast hourly weather via **Open-Meteo API**, mapped consistently to 30-minute intervals and cached locally in `data/weather_cache/`.
* **Configurable Economic / Carbon Factors:** Illustrative prototype defaults (e.g., `₹8.0/kWh` tariff and documented grid emission factor) configured via environment/config—never presented as official utility tariffs.

---

## Setup Instructions (Once Modules Are Implemented)

### 1. Python Environment (`simulation/`, `ml/`, `backend/`)
```bash
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# macOS/Linux:
# source .venv/bin/activate

pip install -r backend/requirements.txt
cp backend/.env.example backend/.env
```

### 2. Generate Dataset & Train Models
```bash
python -m simulation.generate_dataset
python -m ml.train_lightgbm
python -m ml.train_isolation_forest
```

### 3. Run FastAPI Backend
```bash
cd backend
uvicorn main:app --reload --port 8000
```

### 4. Run React + Plotly Frontend
```bash
cd frontend
cp .env.example .env
npm install
npm run dev
```
