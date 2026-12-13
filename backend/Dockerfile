FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

# libgomp1 is required by LightGBM; tzdata provides Asia/Kolkata timezone data.
RUN apt-get update \
    && apt-get install -y --no-install-recommends libgomp1 tzdata \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt ./
RUN pip install --upgrade pip && pip install -r requirements.txt

COPY app ./app
COPY data ./data
COPY models ./models

RUN python -c "from pathlib import Path; from app.services.dataset_adapter import DatasetCampusPulseServices; from app.services.dataset_repository import CampusDatasetRepository; DatasetCampusPulseServices(CampusDatasetRepository(Path('data/campus_dataset_merged.csv.gz')))._load_snapshot()"

RUN useradd --create-home --shell /bin/bash appuser \
    && mkdir -p /app/vtu_data /app/data/weather_cache /app/data/student_uploads \
    && chown -R appuser:appuser /app

USER appuser

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import os, urllib.request; port = os.environ.get('PORT', '8000'); urllib.request.urlopen(f'http://127.0.0.1:{port}/health', timeout=3)"

CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips='*'"]
