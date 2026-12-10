import numpy as np
import pandas as pd
def metrics(y,p):
    y,p=np.asarray(y),np.asarray(p)
    ok=np.isfinite(y)&np.isfinite(p)
    coverage=float(ok.mean())
    y,p=y[ok],p[ok]
    if not len(y): return {"coverage":coverage,"n":0}
    e=y-p; eligible=abs(y)>=.1
    return {"n":len(y),"coverage":coverage,"mae":float(abs(e).mean()),"rmse":float(np.sqrt((e**2).mean())),"wape":float(100*abs(e).sum()/abs(y).sum()) if abs(y).sum() else None,"r2":float(1-(e**2).sum()/((y-y.mean())**2).sum()) if y.var()>0 else None,"mape":float(100*np.mean(abs(e[eligible]/y[eligible]))) if eligible.any() else None,"mape_coverage":float(eligible.mean()),"mape_min_kwh":.1}
def grouped_metrics(df,p):
    d=df.assign(prediction=p)
    def calc(g): return metrics(g.normal_energy_kwh,g.prediction)
    result={"interval":calc(d)}
    for c in ["room_id","room_type","building_id","class_scheduled","is_weekend","source_dataset"]:
        result[c]={str(k):calc(g) for k,g in d.groupby(c)}
    for name,keys in [("building_total",["timestamp","building_id"]),("campus_total",["timestamp"])]:
        result[name]=calc(d.groupby(keys)[["normal_energy_kwh","prediction"]].sum())
    return result

