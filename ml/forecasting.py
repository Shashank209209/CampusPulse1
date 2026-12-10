import pandas as pd
from .model_loader import load_models
from .uncertainty import bounds
from .feature_engineering import timestamps
def predict_frame(rows):
    d=pd.DataFrame(rows).copy()
    if d.empty: raise ValueError("No forecast rows")
    models=load_models()
    d["timestamp"]=timestamps(d.timestamp)
    if d.duplicated(["room_id","timestamp"]).any(): raise ValueError("Duplicate room interval")
    rooms=models["metadata"]["room_buildings"]
    if any(rooms.get(str(r))!=str(b) for r,b in zip(d.room_id,d.building_id)): raise ValueError("Unknown room/building combination")
    p=models["lightgbm_model"].predict(models["forecast_preprocessor"].transform(d)).clip(min=0)
    lo,hi=bounds(p,models["uncertainty"]["room_q"])
    return d.assign(predicted_energy_kwh=p,lower_prediction_bound_kwh=lo,upper_prediction_bound_kwh=hi)
def records(d):
    import json
    return json.loads(d.to_json(orient="records",date_format="iso"))
def predict_batch(rows):
    return records(predict_frame(rows)[["timestamp","room_id","building_id","predicted_energy_kwh","lower_prediction_bound_kwh","upper_prediction_bound_kwh"]])
def predict_room_energy(rows,room_id):
    d=pd.DataFrame(rows); return predict_batch(d[d.room_id==room_id])
def aggregate(rows,building_id=None,freq="30min"):
    d=predict_frame(rows)
    if freq not in ["30min","h","D","W"]: raise ValueError("Unsupported frequency")
    if building_id is not None:
        d=d[d.building_id==building_id]
        if d.empty: raise ValueError("Unknown building")
    expected={r for r,b in load_models()["metadata"]["room_buildings"].items() if building_id is None or b==building_id}
    if any(set(g.room_id)!=expected for _,g in d.groupby("timestamp")): raise ValueError("Incomplete room coverage for aggregate")
    result=d.groupby('timestamp',as_index=False).predicted_energy_kwh.sum()
    if freq!='30min':
        result=result.set_index('timestamp').resample(freq).predicted_energy_kwh.sum(min_count=1).dropna().reset_index()
    config=load_models()['uncertainty'].get('aggregate_q',{})
    key='campus' if building_id is None else str(building_id)
    if freq=='30min' and key in config:
        lo,hi=bounds(result.predicted_energy_kwh.to_numpy(),config[key]); result=result.assign(lower_prediction_bound_kwh=lo,upper_prediction_bound_kwh=hi)
    return records(result)
def predict_building_energy(rows,building_id,freq="30min"): return aggregate(rows,building_id,freq)
def predict_campus_energy(rows,freq="30min"): return aggregate(rows,None,freq)

