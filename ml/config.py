from pathlib import Path
import json
ML_ROOT = Path(__file__).resolve().parent
REPO_ROOT = ML_ROOT.parent
DATASET_PATH = REPO_ROOT / "data/campus_dataset_merged.csv.gz"
MODEL_DIR = ML_ROOT / "models"
REPORT_DIR = ML_ROOT / "reports"
CACHE_DIR = ML_ROOT / "cache/weather"
SEED = 42
def output(path):
    p = Path(path).resolve()
    if not p.is_relative_to(ML_ROOT): raise ValueError("Output must stay inside ml")
    p.parent.mkdir(parents=True, exist_ok=True)
    return p
def save_json(path, value):
    output(path).write_text(json.dumps(value, indent=2, allow_nan=False), encoding="utf-8")
def read_json(path):
    return Path(path).read_text(encoding="utf-8") and json.loads(Path(path).read_text(encoding="utf-8"))

