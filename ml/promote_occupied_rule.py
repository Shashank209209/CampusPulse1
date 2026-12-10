"""Apply an already evaluated occupied-rule candidate, preserving prior metrics."""
from .config import MODEL_DIR,REPORT_DIR,read_json,save_json
import hashlib

def main():
    r=read_json(REPORT_DIR/'occupied_utilization_evaluation.json')
    if not r['accepted'] or not all(r['gates'].values()):
        raise RuntimeError('Candidate failed acceptance gate')
    for k,v in r['model_hashes'].items():
        if hashlib.sha256((MODEL_DIR/k).read_bytes()).hexdigest()!=v:
            raise RuntimeError('Model bundle changed after evaluation')
    current=read_json(MODEL_DIR/'anomaly_thresholds.json')
    if current not in (r['original_thresholds'],r['candidate']):
        raise RuntimeError('Current thresholds differ from evaluated baseline')
    a=read_json(REPORT_DIR/'anomaly_metrics.json')
    b=r['evaluations']['historical_test']['after']
    backup=REPORT_DIR/'anomaly_metrics_before_occupied_utilization.json'
    if not backup.exists(): save_json(backup,a)
    a['combined']={k:v for k,v in b.items() if k not in ('category_recall','category_counts')}
    a['category_recall']=b['category_recall']
    a['evaluation_note']='Retrospective historical synthetic test; occupied utilization rule selected on validation and gated on new independent synthetic scenario.'
    save_json(MODEL_DIR/'anomaly_thresholds.json',r['candidate'])
    save_json(REPORT_DIR/'anomaly_metrics.json',a)
    r['deployed']=True; save_json(REPORT_DIR/'occupied_utilization_evaluation.json',r)
    print('Occupied rule deployed; trained model binaries unchanged.')
if __name__=='__main__': main()
