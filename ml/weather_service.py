import hashlib
import time
import pandas as pd
import requests
from .config import CACHE_DIR, save_json, read_json
def _fetch(start,end,historical,force_refresh=False):
    start,end=pd.Timestamp(start).date(),pd.Timestamp(end).date()
    today=pd.Timestamp.now(tz="Asia/Kolkata").date()
    if end<start or (not historical and (start<today or (end-today).days>15)): raise ValueError("Unsupported date range")
    host="https://archive-api.open-meteo.com/v1/archive" if historical else "https://api.open-meteo.com/v1/forecast"
    params=dict(latitude=12.9716,longitude=77.5946,start_date=str(start),end_date=str(end),hourly="temperature_2m,relative_humidity_2m",timezone="Asia/Kolkata")
    path=CACHE_DIR/(hashlib.sha256(str((host,params)).encode()).hexdigest()+".json")
    def parse(payload):
        h=payload["hourly"]
        d=pd.DataFrame({"timestamp":pd.to_datetime(h["time"]).tz_localize("Asia/Kolkata"),"outdoor_temperature_c":h["temperature_2m"],"relative_humidity_percent":h["relative_humidity_2m"]}).set_index("timestamp")
        if d.empty or d.isna().any().any() or not d.index.is_unique or not d.relative_humidity_percent.between(0,100).all(): raise ValueError("Incomplete weather")
        idx=pd.date_range(pd.Timestamp(start,tz="Asia/Kolkata"),pd.Timestamp(end,tz="Asia/Kolkata")+pd.Timedelta(hours=23,minutes=30),freq="30min")
        d=d.reindex(idx).interpolate(method="time",limit=1)
        if d.isna().any().any(): raise ValueError("Incomplete weather range")
        return d.rename_axis("timestamp").reset_index()
    if not force_refresh and path.exists() and (historical or time.time()-path.stat().st_mtime<3600):
        try:
            d=parse(read_json(path)); d.attrs.update(source='open_meteo_cache',historical=historical); return d
        except (ValueError,KeyError,TypeError,OSError):
            pass  # corrupt/incomplete cache must not prevent a fresh request
    for attempt in range(3):
        try:
            r=requests.get(host,params=params,timeout=15); r.raise_for_status(); payload=r.json(); d=parse(payload); save_json(path,payload); d.attrs.update(source='open_meteo_live',historical=historical); return d
        except (requests.RequestException,ValueError,KeyError) as e: error=e
    raise RuntimeError(f"Weather unavailable (no fresh cache): {error}")
def fetch_historical_weather(start,end,*,force_refresh=False): return _fetch(start,end,True,force_refresh)
def fetch_weather_forecast(start,end,*,force_refresh=False): return _fetch(start,end,False,force_refresh)

