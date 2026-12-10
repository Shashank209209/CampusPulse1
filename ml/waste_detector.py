import pandas as pd
import numpy as np
from .feature_engineering import timestamps
DEVICE_RUNTIME = {'lights':'light_runtime_minutes','fans':'fan_runtime_minutes','projector':'projector_runtime_minutes','computers':'computer_runtime_minutes','AC':'ac_runtime_minutes'}

def device_evidence(df, thresholds):
    """Optional device monitoring; missing readings are not evidence of operation."""
    empty=(df.actual_occupancy.to_numpy()==0)&(df.class_scheduled.to_numpy()==0)
    upcoming=df.get('minutes_to_next_class',pd.Series(0,index=df.index)).to_numpy()
    safe=empty & (upcoming>30)
    active=np.zeros(len(df),dtype=bool)
    for name in ('lights','fans','projector'):
        col=DEVICE_RUNTIME[name]
        if col in df: active |= df[col].fillna(0).to_numpy()>thresholds.get('device_runtime_minutes',15)
    return safe & active

def occupied_utilization_score(df,residual,thresholds):
    """High measured load relative to installed half-hour capacity; optional rule."""
    if 'occupied_utilization_min' not in thresholds:
        return np.full(len(df),-np.inf)
    occupied=(df.actual_occupancy.to_numpy()>0)&(df.class_scheduled.to_numpy()==1)
    capacity=df.installed_power_kw.to_numpy(dtype=float)*.5
    load=df.observed_energy_kwh.to_numpy(dtype=float)
    utilization=np.divide(load,capacity,out=np.zeros(len(df)),where=capacity>0)
    score=np.minimum(utilization/thresholds['occupied_utilization_min'],
                     residual/thresholds['occupied_utilization_residual_min'])
    return np.where(occupied & (capacity>0),score,-np.inf)

def flags(df,residual,scores,thresholds):
    r=residual>max(0,thresholds["residual_kwh"])
    i=scores>thresholds["isolation_score"]
    legitimate=(df.actual_occupancy.to_numpy()>0)&(df.class_scheduled.to_numpy()==0)
    occupied=(df.actual_occupancy.to_numpy()>0)&(df.class_scheduled.to_numpy()==1)
    extra=occupied & (residual>thresholds.get('occupied_residual_kwh',np.inf)) & (scores>thresholds.get('occupied_isolation_score',np.inf))
    if 'occupied_relative_residual' in thresholds:
        predicted=df.observed_energy_kwh.to_numpy()-residual
        extra |= occupied & (residual>thresholds['occupied_relative_min_kwh']) & (residual/np.maximum(predicted,.1)>thresholds['occupied_relative_residual'])
    extra |= occupied_utilization_score(df,residual,thresholds)>1
    return r,i,((r&i)|device_evidence(df,thresholds)|extra)&~legitimate

def combined_scores(df,residual,scores,thresholds):
    score=np.minimum(residual/max(.0001,thresholds['residual_kwh']),scores/thresholds['isolation_score'])
    score=np.maximum(score, np.where(device_evidence(df,thresholds),1.01,-np.inf))
    if 'occupied_residual_kwh' in thresholds:
        occupied=(df.actual_occupancy.to_numpy()>0)&(df.class_scheduled.to_numpy()==1)
        extra=np.minimum(residual/max(.0001,thresholds['occupied_residual_kwh']),scores/thresholds['occupied_isolation_score'])
        score=np.maximum(score,np.where(occupied,extra,-np.inf))
    if 'occupied_relative_residual' in thresholds:
        occupied=(df.actual_occupancy.to_numpy()>0)&(df.class_scheduled.to_numpy()==1)
        predicted=df.observed_energy_kwh.to_numpy()-residual
        extra=np.minimum(residual/thresholds['occupied_relative_min_kwh'],residual/np.maximum(predicted,.1)/thresholds['occupied_relative_residual'])
        score=np.maximum(score,np.where(occupied,extra,-np.inf))
    score=np.maximum(score,occupied_utilization_score(df,residual,thresholds))
    return np.where((df.actual_occupancy.to_numpy()>0)&(df.class_scheduled.to_numpy()==0),0.,score)
def incidents(df):
    d=df[df.detected].copy().sort_values(["room_id","timestamp"])
    d["timestamp"]=timestamps(d.timestamp)
    groups=(d.room_id.ne(d.room_id.shift())|d.timestamp.diff().ne(pd.Timedelta(minutes=30))).cumsum()
    out=[]
    for _,g in d.groupby(groups):
        row=g.iloc[0]; start=g.timestamp.iloc[0]; end=g.timestamp.iloc[-1]+pd.Timedelta(minutes=30)
        empty=bool((g.actual_occupancy==0).all()); evidence=["Flagged by combined ML or device-runtime evidence; inspection required"]
        cause="unexplained abnormal consumption"
        if empty and (g.minutes_to_next_class>30).all():
            active=[name for name,col in DEVICE_RUNTIME.items() if col in g and (g[col]>15).any()]
            if active: cause="suspected " + ", ".join(active) + " operation in empty room"
            evidence.extend(f"{name} runtime maximum: {g[DEVICE_RUNTIME[name]].max():.2f} min" for name in active)
        if 'is_weekend' in g and g.is_weekend.all(): evidence.append('Weekend interval')
        if 'is_holiday' in g and g.is_holiday.all(): evidence.append('Holiday interval')
        evidence.append(f"Empty throughout: {empty}; AC runtime mean: {g.ac_runtime_minutes.mean():.2f} min; computer runtime mean: {g.computer_runtime_minutes.mean():.2f} min")
        if 'detailed_device_evidence_available' in g and not g.detailed_device_evidence_available.all(): evidence.append('Detailed device readings incomplete; aggregate monitoring only where missing. Unknown device state is not zero.')
        excess=float(g.estimated_excess_energy_kwh.sum())
        out.append(dict(incident_id=f"{row.room_id}-{start.isoformat()}",room_id=str(row.room_id),building_id=str(row.building_id),start_timestamp=start.isoformat(),end_timestamp=end.isoformat(),duration_minutes=len(g)*30,predicted_energy_kwh=float(g.predicted_energy_kwh.sum()),observed_energy_kwh=float(g.observed_energy_kwh.sum()),estimated_excess_energy_kwh=excess,anomaly_score=float(g.anomaly_score.max()),severity="high" if excess>=5 else "medium" if excess>=1 else "low",suspected_cause=cause,supporting_evidence=evidence,is_synthetic=bool(row.get("is_synthetic",True))))
    return out

