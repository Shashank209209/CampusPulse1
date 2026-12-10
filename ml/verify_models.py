"""Reproduce backend examples and held-out verification, without retraining."""
import numpy as np
import pandas as pd
from .config import REPORT_DIR, MODEL_DIR, save_json, output
from .data_loader import load_dataset
from .data_split import chronological_split
from .inference import (load_models, predict_batch, predict_room_energy, predict_building_energy,
                        predict_campus_energy, detect_anomalies, get_anomaly_incidents,
                        explain_prediction, get_model_metrics, get_feature_importance)

def main():
    _,_,test=chronological_split(load_dataset())
    sample=test.head(100)
    m=load_models()
    batch=predict_batch(sample)
    flagged=pd.DataFrame(detect_anomalies(test))
    subset=test.loc[(test.anomaly_type=='LIGHTS_LEFT_ON') & flagged.detected.to_numpy()].head(1)
    row=subset.iloc[0].to_dict()
    incident=get_anomaly_incidents(subset)[0]
    local=explain_prediction(row)
    explanation_error=abs(local['base_value_kwh']+sum(c['shap_value'] for c in local['shap_contributions'])-local['raw_prediction_kwh'])
    save_json(REPORT_DIR/'inference_examples.json',{'room_forecast':predict_room_energy(sample,sample.room_id.iloc[0])[0],'building_forecast':predict_building_energy(sample,sample.building_id.iloc[0])[0],'campus_forecast':predict_campus_energy(sample)[0],'batch_size':len(batch),'anomaly_incident':incident,'forecast_explanation_for_incident':local,'shap_reconciliation_error_kwh':explanation_error,'model_files':{p.name:p.stat().st_size for p in MODEL_DIR.iterdir() if p.is_file()},'best_iteration':m['lightgbm_model'].best_iteration_,'top_shap_features':dict(sorted(get_feature_importance().items(),key=lambda p:-p[1])[:10])})
    metrics=get_model_metrics()
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    fig,ax=plt.subplots(); keys=list(metrics['anomaly_detection']['category_recall']); vals=list(metrics['anomaly_detection']['category_recall'].values()); ax.barh(keys,vals); ax.set(xlim=(0,1),xlabel='Held-out recall'); fig.tight_layout(); fig.savefig(output(REPORT_DIR/'figures/anomaly_category_recall.png')); plt.close(fig)
    fig,ax=plt.subplots(); labels=['LightGBM','Room mean','Previous day','Previous week']; f=metrics['forecasting']['test']; vals=[f['interval']['mae']]+[f['baselines'][k]['baseline']['mae'] for k in ['mean','previous_day','previous_week']]; ax.bar(labels,vals); ax.set(ylabel='MAE (kWh)'); fig.tight_layout(); fig.savefig(output(REPORT_DIR/'figures/baseline_comparison.png')); plt.close(fig)
    fig,ax=plt.subplots(); cm=np.asarray(metrics['anomaly_detection']['combined']['confusion_matrix']); ax.imshow(cm,cmap='Blues'); ax.set(xticks=[0,1],yticks=[0,1],xticklabels=['Normal','Anomaly'],yticklabels=['Normal','Anomaly'],xlabel='Predicted',ylabel='Actual');
    for i in range(2):
        for j in range(2): ax.text(j,i,str(cm[i,j]),ha='center',va='center',color='white' if cm[i,j]>cm.max()/2 else 'black')
    fig.tight_layout(); fig.savefig(output(REPORT_DIR/'figures/confusion_matrix.png')); plt.close(fig)
    print('Saved inference examples and verification plots')

if __name__=='__main__': main()
