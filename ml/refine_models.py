"""Calibrate a candidate using validation only; evaluate it once on new synthetic data."""
import hashlib
import numpy as np
import pandas as pd
from .config import MODEL_DIR, REPORT_DIR, save_json, read_json
from .data_loader import load_dataset
from .data_split import chronological_split
from .model_loader import load_models
from .train_isolation_forest import monitoring_features, anomaly_scores
from .waste_detector import flags, combined_scores
from .evaluate_anomalies import evaluate
from .evaluate_forecast import metrics
from .uncertainty import calibrate, evaluate as interval_evaluate

def predictions(d,m):
    p=m['lightgbm_model'].predict(m['forecast_preprocessor'].transform(d)).clip(min=0)
    z=monitoring_features(d,p)
    return p,z.residual.to_numpy(),anomaly_scores(m['isolation_forest'],z)

def assess(d,r,s,t):
    f=flags(d,r,s,t)[2]
    result=evaluate(d.is_anomaly,f,combined_scores(d,r,s,t))
    result['category_recall']={str(k):float(f[d.anomaly_type.to_numpy()==k].mean()) for k in d.anomaly_type.unique() if k!='NORMAL'}
    result['category_counts']={str(k):int(v) for k,v in d.anomaly_type.value_counts().items()}
    return result

def fresh_data(seed=91371, injection_seed=91372, start_date="2027-01-04"):
    # Fixed protocol, not fitted to the evaluation outcomes. New simulator seed and dates.
    from simulation.campus_simulator import simulate_campus
    from simulation.campus_config import CampusConfig
    d=simulate_campus(CampusConfig(start_date=start_date,days=21,seed=seed,anomaly_rate=.035))
    d=d.rename(columns={'capacity':'room_capacity','occupancy':'actual_occupancy','outdoor_temperature':'outdoor_temperature_c','humidity':'relative_humidity_percent'})
    d['timestamp']=pd.to_datetime(d.timestamp,utc=True).dt.tz_convert('Asia/Kolkata')
    d['ac_runtime_minutes']=d.ac_runtime_hours*60; d['computer_runtime_minutes']=d.computer_runtime_hours*60
    d['anomaly_type']=d.anomaly_type.str.upper().replace({'NONE':'NORMAL'})
    # Independently injected occupied anomalies: extra load 0.15–1.0 kWh, no target used as input.
    rng=np.random.default_rng(injection_seed)
    eligible=d.index[(d.class_scheduled==1)&(d.actual_occupancy>0)&(d.is_anomaly==0)]
    idx=rng.choice(eligible,size=240,replace=False)
    d.loc[idx,'observed_energy_kwh']+=rng.uniform(.15,1.,len(idx))
    d.loc[idx,'is_anomaly']=1; d.loc[idx,'anomaly_type']='UNUSUAL_CONSUMPTION'
    return d.sort_values(['timestamp','room_id']).reset_index(drop=True)

def main():
    m=load_models(); d=load_dataset(); train,val,test=chronological_split(d)
    original_path=MODEL_DIR/'anomaly_thresholds_original.json'
    old=read_json(original_path) if original_path.exists() else m['thresholds']
    if not original_path.exists(): save_json(original_path,old)
    pv,rv,sv=predictions(val,m); pt,rt,st=predictions(test,m)
    base=assess(val,rv,sv,old); candidate=old.copy(); best=base
    # Fixed grid; prioritize occupied recall subject to precision and F1 safeguards.
    for residual in [.05,.1,.15,.2,.3,.4,.5,.6,.7]:
        for score in [.45,.5,.55,.6,.65]:
            t={**old,'occupied_residual_kwh':residual,'occupied_isolation_score':score}
            f=flags(val,rv,sv,t)[2]; y=val.is_anomaly.to_numpy()==1
            tp=(f&y).sum(); precision=tp/max(1,f.sum()); recall=tp/y.sum(); f1=2*precision*recall/max(1e-9,precision+recall)
            unusual=float(f[val.anomaly_type.to_numpy()=='UNUSUAL_CONSUMPTION'].mean())
            if precision>=max(.85,base['precision']-.03) and f1>=base['f1'] and unusual>best['category_recall']['UNUSUAL_CONSUMPTION']:
                candidate=t; best=assess(val,rv,sv,t)
    for residual in [.05,.1,.15,.2,.25,.3,.4,.5,.6]:
        for ratio in [.05,.1,.2,.3,.4,.5,.7,1.]:
            t={**old,'occupied_relative_min_kwh':residual,'occupied_relative_residual':ratio}
            f=flags(val,rv,sv,t)[2]; y=val.is_anomaly.to_numpy()==1
            tp=(f&y).sum(); precision=tp/max(1,f.sum()); recall=tp/y.sum(); f1=2*precision*recall/max(1e-9,precision+recall)
            unusual=float(f[val.anomaly_type.to_numpy()=='UNUSUAL_CONSUMPTION'].mean())
            if precision>=max(.85,base['precision']-.03) and f1>=base['f1'] and unusual>best['category_recall']['UNUSUAL_CONSUMPTION']:
                candidate=t; best=assess(val,rv,sv,t)
    fresh=fresh_data(); pf,rf,sf=predictions(fresh,m)
    fresh_old=assess(fresh,rf,sf,old); fresh_new=assess(fresh,rf,sf,candidate)
    # Safety gate: no degradation in F1 on independent scenario. No retuning on it.
    accepted=candidate!=old and fresh_new['f1']>=fresh_old['f1'] and fresh_new['precision']>=fresh_old['precision']-.03
    selected=candidate if accepted else old
    historical=d[d.timestamp.dt.year==2025]; ph,rh,sh=predictions(historical,m)
    legacy=assess(historical,rh,sh,selected)
    config=m['uncertainty'].copy(); config['aggregate_q']={}; agg={}
    for key in ['campus']+sorted(val.building_id.unique()):
        def sums(frame,p):
            x=frame.assign(pred=p); x=x if key=='campus' else x[x.building_id==key]
            return x.groupby('timestamp')[['normal_energy_kwh','pred']].sum()
        v=sums(val,pv); t=sums(test,pt); q=calibrate(v.normal_energy_kwh,v.pred.to_numpy()); config['aggregate_q'][key]=q
        agg[key]=interval_evaluate(t.normal_energy_kwh.to_numpy(),t.pred.to_numpy(),q)
    report={'validation_before':base,'validation_candidate':best,'candidate_thresholds':candidate,'accepted':accepted,'selected_thresholds':selected,'historical_test_before':assess(test,rt,st,old),'historical_test_after':assess(test,rt,st,selected),'fresh_protocol':{'seed':91371,'injection_seed':91372,'dates':'2027-01-04 through 2027-01-24','rows':len(fresh),'occupied_injections':240,'warning':'Independent draws from existing simulator, not independent real-world data; safety gate uses this evaluation, so subsequent changes need another seed.'},'fresh_before':fresh_old,'fresh_candidate':fresh_new,'fresh_deployed':assess(fresh,rf,sf,selected),'fresh_forecast':metrics(fresh.normal_energy_kwh,pf),'legacy_2025_descriptive_not_holdout':legacy,'aggregate_intervals':agg,'model_hashes':{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in MODEL_DIR.glob('*.joblib')}}
    save_json(REPORT_DIR/'refinement_metrics.json',report)
    save_json(MODEL_DIR/'anomaly_thresholds.json',selected); save_json(MODEL_DIR/'prediction_interval_config.json',config)
    a=read_json(REPORT_DIR/'anomaly_metrics.json'); a['combined']={k:v for k,v in report['historical_test_after'].items() if k not in ['category_recall','category_counts']}; a['category_recall']=report['historical_test_after']['category_recall']; save_json(REPORT_DIR/'anomaly_metrics.json',a)
    f=read_json(REPORT_DIR/'forecast_metrics.json'); f['aggregate_prediction_intervals']=agg; save_json(REPORT_DIR/'forecast_metrics.json',f)
    print('Candidate accepted:',accepted,'validation',base['category_recall'].get('UNUSUAL_CONSUMPTION'),best['category_recall'].get('UNUSUAL_CONSUMPTION'),'fresh F1',fresh_old['f1'],fresh_new['f1'])

if __name__=='__main__': main()
