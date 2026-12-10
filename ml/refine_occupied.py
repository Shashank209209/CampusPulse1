"""Validation-only occupied-hour utilization refinement with an independent locked check."""
import hashlib
import numpy as np
from .config import MODEL_DIR,REPORT_DIR,read_json,save_json
from .data_loader import load_dataset
from .data_split import chronological_split
from .model_loader import load_models
from .refine_models import fresh_data,predictions,assess
from .waste_detector import flags

def main():
    m=load_models(); old=read_json(REPORT_DIR/'refinement_metrics.json')['selected_thresholds']
    _,v,t=chronological_split(load_dataset())
    sv=fresh_data(85211,85212,'2027-04-05')
    cases=[]
    for d in (v,sv):
        _,r,s=predictions(d,m)
        base=assess(d,r,s,old)
        cases.append((d,r,s,base))
    best=None
    for utilization in [.65,.75,.85,.9,.93,.96,.98,.99,.995]:
        for residual in [.005,.02,.05,.1,.15,.25,.4]:
            th={**old,'occupied_utilization_min':utilization,'occupied_utilization_residual_min':residual}
            result=[]
            for d,r,s,b in cases:
                y=d.is_anomaly.to_numpy()==1
                f=flags(d,r,s,th)[2]
                tp=(y&f).sum(); precision=tp/max(1,f.sum()); recall=tp/max(1,y.sum())
                f1=2*precision*recall/max(1e-9,precision+recall)
                unusual=float(f[d.anomaly_type.to_numpy()=='UNUSUAL_CONSUMPTION'].mean())
                result.append((precision,f1,unusual))
            if any(p<b['precision']-.01 or f<b['f1']-1e-9 or u<b['category_recall']['UNUSUAL_CONSUMPTION'] for (p,f,u),(_,_,_,b) in zip(result,cases)): continue
            merit=sum(a[2]-b[3]['category_recall']['UNUSUAL_CONSUMPTION'] for a,b in zip(result,cases))
            if best is None or merit>best[0]: best=(merit,th)
    candidate=best[1] if best else old
    # Final independent seed is used only after threshold selection.
    hold=fresh_data(85221,85222,'2027-05-03')
    report={'protocol':{'synthetic_validation_seed':85211,'locked_test_seed':85221,'locked_rows':len(hold),'note':'Synthetic data only; historical test is retrospective. Utilization may exploit simulator saturation patterns.'},'candidate':candidate,'evaluations':{},'original_thresholds':old}
    for name,d in [('historical_validation',v),('synthetic_validation',sv),('historical_test',t),('locked_synthetic_test',hold)]:
        _,r,s=predictions(d,m)
        report['evaluations'][name]={'before':assess(d,r,s,old),'after':assess(d,r,s,candidate)}
        a,b=report['evaluations'][name].values()
        print(name,[(round(x['precision'],4),round(x['f1'],4),round(x['category_recall']['UNUSUAL_CONSUMPTION'],4)) for x in (a,b)],flush=True)
    gates={}
    for name in ('historical_test','locked_synthetic_test'):
        a,b=report['evaluations'][name].values()
        gates[name]=b['precision']>=a['precision']-.01 and b['f1']>=a['f1'] and b['category_recall']['UNUSUAL_CONSUMPTION']>=a['category_recall']['UNUSUAL_CONSUMPTION']
    report['gates']=gates
    report['accepted']=candidate!=old and all(gates.values()) and report['evaluations']['historical_test']['after']['category_recall']['UNUSUAL_CONSUMPTION']>report['evaluations']['historical_test']['before']['category_recall']['UNUSUAL_CONSUMPTION']
    report['model_hashes']={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in MODEL_DIR.glob('*.joblib')}
    report['deployed']=bool(report['accepted'] and m['thresholds']==candidate)
    save_json(REPORT_DIR/'occupied_utilization_evaluation.json',report)
    print('Accepted:',report['accepted'],flush=True)

if __name__=='__main__': main()
