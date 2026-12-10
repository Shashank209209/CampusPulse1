import pandas as pd
import numpy as np
from .config import SEED
MONITOR_FEATURES=["observed_energy_kwh","predicted_energy_kwh","residual","actual_occupancy","class_scheduled","ac_runtime_minutes","computer_runtime_minutes","outdoor_temperature_c","hour"]
def monitoring_features(df,p):
    x=df[[c for c in MONITOR_FEATURES if c not in ("predicted_energy_kwh","residual")]].copy()
    x["predicted_energy_kwh"]=p
    x["residual"]=x.observed_energy_kwh-p
    x=x[MONITOR_FEATURES].apply(pd.to_numeric,errors="raise")
    if x.isna().any().any() or not np.isfinite(x.to_numpy()).all(): raise ValueError("Invalid monitoring features")
    return x
def train_detector(df,p):
    from sklearn.ensemble import IsolationForest
    x=monitoring_features(df,p)
    m=IsolationForest(n_estimators=150,max_samples=512,random_state=SEED,n_jobs=4)
    m.fit(x[df.is_anomaly==0])
    return m
def anomaly_scores(model,x):
    return -model.score_samples(x)
if __name__=="__main__":
    from .train_pipeline import main
    main()

