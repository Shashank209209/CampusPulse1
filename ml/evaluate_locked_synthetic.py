"""Locked second synthetic evaluation; no threshold selection or model writes."""
from .refine_models import fresh_data,predictions,assess
from .model_loader import load_models
from .config import REPORT_DIR,MODEL_DIR,read_json,save_json
from .evaluate_forecast import metrics

def main():
    m=load_models()
    d=fresh_data(seed=18473,injection_seed=18474,start_date='2027-02-01')
    p,r,s=predictions(d,m)
    original=read_json(MODEL_DIR/'anomaly_thresholds_original.json')
    result={'protocol':{'seed':18473,'injection_seed':18474,'start_date':'2027-02-01','rows':len(d),'occupied_injections':240,'note':'Locked post-selection evaluation. No tuning or model changes from these results. Synthetic simulator, not real data.'},
            'before':assess(d,r,s,original),'after':assess(d,r,s,m['thresholds']),'forecast':metrics(d.normal_energy_kwh,p)}
    save_json(REPORT_DIR/'locked_synthetic_evaluation.json',result)
    print('Locked evaluation:',result['after']['precision'],result['after']['recall'],result['after']['f1'],result['after']['category_recall'])

if __name__=='__main__': main()
