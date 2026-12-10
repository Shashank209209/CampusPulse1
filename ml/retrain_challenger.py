"""Retrain a challenger with synthetic domain augmentation, without replacing production."""
import hashlib
import joblib
import numpy as np
import pandas as pd
from .config import MODEL_DIR,REPORT_DIR,CACHE_DIR,save_json,output
from .data_loader import load_dataset
from .data_split import chronological_split
from .model_loader import load_models
from .refine_models import fresh_data,predictions,assess
from .train_lightgbm import train_forecast
from .train_isolation_forest import train_detector
from .evaluate_forecast import metrics
from .waste_detector import flags

def main():
    old=load_models()
    hashes={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in MODEL_DIR.glob('*.joblib')}
    tr,v,t=chronological_split(load_dataset())
    # Distinct seeds and dates for augmented training, detector fitting, validation, final evaluation.
    aug=fresh_data(72011,72012,'2026-04-06')
    mon=fresh_data(72021,72022,'2026-05-04')
    val=fresh_data(72031,72032,'2026-06-01')
    boundary=tr.timestamp.drop_duplicates().iloc[int(tr.timestamp.nunique()*.8)]
    early=tr[tr.timestamp<boundary]; histmon=tr[tr.timestamp>=boundary]
    fit=pd.concat([early,aug],ignore_index=True)
    valid=pd.concat([v,val],ignore_index=True)
    model,prep=train_forecast(fit,valid)
    monitor=pd.concat([histmon,mon],ignore_index=True)
    detector=train_detector(monitor,model.predict(prep.transform(monitor)).clip(min=0))
    candidate={'lightgbm_model':model,'forecast_preprocessor':prep,'isolation_forest':detector}
    validation=[]
    for d in (v,val):
        p,r,s=predictions(d,candidate); validation.append((d,r,s))
    best=None
    for residual in [.05,.12,.25,.5,.83]:
        for score in [.42,.5,.56,.60,.64]:
            for ratio in [.3,.7,1.2]:
                threshold={'residual_kwh':residual,'isolation_score':score,'device_runtime_minutes':15,'occupied_relative_min_kwh':.05,'occupied_relative_residual':ratio}
                results=[]
                for d,r,s in validation:
                    f=flags(d,r,s,threshold)[2]; y=d.is_anomaly.to_numpy()==1
                    tp=(f&y).sum(); precision=tp/max(1,f.sum()); recall=tp/max(1,y.sum()); f1=2*precision*recall/max(1e-9,precision+recall)
                    results.append((precision,f1))
                if results[0][0]<.85: continue
                objective=.5*(results[0][1]+results[1][1])
                if best is None or objective>best[0]: best=(objective,threshold)
    threshold=best[1] if best else old['thresholds']
    candidate['thresholds']=threshold
    hold=fresh_data(72041,72042,'2027-03-01')
    report={'protocol':{'augmentation_seed':72011,'monitor_seed':72021,'validation_seed':72031,'locked_test_seed':72041,'training_rows':len(fit),'detector_rows':len(monitor),'validation_rows':len(valid),'synthetic_test_rows':len(hold),'note':'Synthetic data only. Original historic test already inspected; new simulator test seed locked before evaluation.'},'thresholds':threshold,'evaluations':{},'original_model_hashes':hashes}
    for name,d in [('historical_validation',v),('synthetic_validation',val),('historical_test',t),('locked_synthetic_test',hold)]:
        result={}
        for key,m in [('original',old),('challenger',candidate)]:
            p,r,s=predictions(d,m)
            result[key]={'forecast':metrics(d.normal_energy_kwh,p),'anomaly':assess(d,r,s,m['thresholds'])}
        report['evaluations'][name]=result
        print(name,[(k,round(z['forecast']['mae'],4),round(z['anomaly']['f1'],4)) for k,z in result.items()],flush=True)
    # Never overwrite the deployed bundles from this experiment. A strict gate indicates whether
    # further release verification is justified; reports and interval calibration must also match.
    gates={}
    for name in ['historical_test','locked_synthetic_test']:
        a=report['evaluations'][name]['original']; b=report['evaluations'][name]['challenger']
        gates[name]=b['forecast']['mae']<=a['forecast']['mae'] and b['anomaly']['f1']>=a['anomaly']['f1'] and b['anomaly']['precision']>=a['anomaly']['precision']-.01
    report['gates']=gates; report['decision']='candidate eligible for release verification' if all(gates.values()) else 'retain original models'
    dest=CACHE_DIR.parent/'retraining_challenger'
    for k in ('lightgbm_model','forecast_preprocessor','isolation_forest'):
        path=output(dest/(k+'.joblib')); joblib.dump(candidate[k],path)
        loaded=joblib.load(path)
        if k=='lightgbm_model': np.testing.assert_allclose(loaded.predict(prep.transform(v.head(50))),model.predict(prep.transform(v.head(50))))
    save_json(dest/'thresholds.json',threshold)
    assert all(hashlib.sha256((MODEL_DIR/k).read_bytes()).hexdigest()==h for k,h in hashes.items())
    save_json(REPORT_DIR/'retraining_comparison.json',report)
    print(report['decision'],flush=True)
if __name__=='__main__': main()
