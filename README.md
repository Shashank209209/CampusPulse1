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

### 4. Run React + Plotly Frontends (Dev)
```bash
cd frontend
cp .env.example .env
npm install

# Terminal A — Main CampusPulse Dashboard (http://localhost:5173)
npm run dev -- --port 5173

# Terminal B — CMRIT VTU Student Activity Portal (http://localhost:5174)
npm run dev:vtu
```

---

## Production Deployment

### Option A: One-Command Docker Compose (Recommended for VM / Demo / Local Production)
Builds both the hardened Python 3.12 FastAPI backend (`libgomp1` + `tzdata`, non-root user, `/health` check, persistent VTU storage volume) and a multi-stage Node 22 → Nginx container serving:
* **Main CampusPulse Dashboard:** `http://localhost:5173` (and `/vtu/` subpath)
* **CMRIT VTU Student Portal:** `http://localhost:5174` (demo password in `backend/.env`: `cmrit@123`)
* **FastAPI Backend & Docs:** `http://localhost:8000` (`/health`, `/docs`)

```bash
# 1. Ensure backend/.env exists with your secrets/tariffs (never commit backend/.env)
cp backend/.env.example backend/.env

# 2. Build & start the full stack
docker compose up --build -d
```

### Option B: Deploy as ONE Single Web Service (Render / Cloud Run — No Blueprint Needed)
The repository root [Dockerfile](Dockerfile) compiles both the Main Dashboard (`/`) and VTU Student Portal (`/vtu/`) and serves them directly from FastAPI on a single `$PORT` (`8000`) alongside `/api/*`, `/health`, and `/docs`, with the dataset snapshot pre-cached for sub-second `/api/rooms` & `/api/campus/overview` responses.

* **Render Web Service:** Dashboard → **New +** → **Web Service** → select repo → **Language: `Docker`** (leave Root Directory blank so it picks up root [Dockerfile](Dockerfile)) → set `DEEPSEEK_API_KEY`, `VTU_PORTAL_PASSWORD` (`cmrit@123`), `ELECTRICITY_TARIFF_INR_PER_KWH=8.0`, `GRID_EMISSION_FACTOR_KG_PER_KWH=0.72` (set `USE_MOCK_SERVICES=true` if deploying on a 512 MB Free instance).
* **Google Cloud Run (`gcloud`):**
  ```bash
  gcloud run deploy campuspulse --source . --region asia-south1 --port 8080 --memory 1Gi --allow-unauthenticated
  ```

### Option C: Firebase Hosting
1. **Free Spark Plan (`$0`, with Render Web Service backend URL):**
   ```bash
   cp .firebaserc.example .firebaserc   # set your Firebase project ID
   cd frontend
   VITE_API_BASE_URL=https://<your-render-service>.onrender.com npm run build:firebase
   cd ..
   npx firebase-tools login
   npx firebase-tools deploy --only hosting
   ```
   *(Ensure `CORS_ORIGIN_REGEX='^https://.*\.(web\.app|firebaseapp\.com|onrender\.com)$'` is set on your backend.)*
2. **Blaze Plan (Firebase Hosting + Cloud Run `campuspulse` single container proxy):**
   Use [firebase.cloudrun.json](firebase.cloudrun.json):
   ```bash
   cd frontend && npm run build:firebase && cd ..
   npx firebase-tools deploy --only hosting --config firebase.cloudrun.json
   ```

> **Security Reminder:** Never commit `backend/.env` or API keys. Keep `APP_ENV=production`, rotate `VTU_PORTAL_PASSWORD` before public demos, and restrict `CORS_ORIGINS` / `CORS_ORIGIN_REGEX` to your deployed origins.
