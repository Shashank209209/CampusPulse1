# Unified Single-Web-Service Dockerfile for CampusPulse
# Builds both React frontends (Main Dashboard at "/" + CMRIT VTU Portal at "/vtu/")
# and serves them with the FastAPI + ML + CP-SAT backend on a single port ($PORT / 8000).

FROM node:22-alpine AS frontend-builder

WORKDIR /frontend

COPY frontend/package.json frontend/package-lock.json* ./
RUN if [ -f package-lock.json ]; then npm ci; else npm install; fi

COPY frontend/ ./

ENV VITE_API_BASE_URL=
ENV VITE_USE_MOCK_FALLBACK=false
ENV VITE_VTU_PORTAL_URL=/vtu/
ENV VITE_MAIN_APP_URL=/

RUN npm run build \
    && VITE_VTU_BASE=/vtu/ npm run build:vtu

FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    APP_ENV=production

# libgomp1 is required by LightGBM on Linux; tzdata provides Asia/Kolkata timezone data.
RUN apt-get update \
    && apt-get install -y --no-install-recommends libgomp1 tzdata \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY backend/requirements.txt ./requirements.txt
RUN pip install --upgrade pip && pip install -r requirements.txt

COPY backend/app ./app
COPY backend/data ./data
COPY backend/models ./models

COPY --from=frontend-builder /frontend/dist ./static/main
COPY --from=frontend-builder /frontend/dist-vtu ./static/vtu

# Pre-compute the dataset snapshot cache so /api/rooms & /api/campus/overview respond in <1s.
RUN python -c "from pathlib import Path; from app.services.dataset_adapter import DatasetCampusPulseServices; from app.services.dataset_repository import CampusDatasetRepository; DatasetCampusPulseServices(CampusDatasetRepository(Path('data/campus_dataset_merged.csv.gz')))._load_snapshot(); print('Snapshot cache baked into image')"

RUN useradd --create-home --shell /bin/bash appuser \
    && mkdir -p /app/vtu_data /app/data/weather_cache /app/data/student_uploads \
    && chown -R appuser:appuser /app

USER appuser

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import os, urllib.request; port = os.environ.get('PORT', '8000'); urllib.request.urlopen(f'http://127.0.0.1:{port}/health', timeout=3)"

CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips='*'"]
