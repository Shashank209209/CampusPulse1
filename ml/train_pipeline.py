import hashlib
import sys
from datetime import datetime, timezone
import importlib.metadata as md
import numpy as np
from .config import *
from .data_loader import load_dataset
from .data_validation import validate_dataset
from .data_split import chronological_split
from .feature_engineering import FEATURES
from .train_lightgbm import train_forecast
from .train_isolation_forest import train_detector, monitoring_features, anomaly_scores, MONITOR_FEATURES
from .evaluate_forecast import metrics, grouped_metrics
from .evaluate_anomalies import evaluate, calibrate_thresholds
from .waste_detector import flags, combined_scores
from .baselines import mean_baseline, lag_baseline
from .uncertainty import calibrate, evaluate as coverage
def main():
    d=load_dataset()
    quality=validate_dataset(d)
    train,val,test=chronological_split(d,True)
    from .eda import run_eda
    run_eda(d)
    if not quality["forecast_inputs_valid"] or any(quality["checks"].values()): raise ValueError("Dataset validation failed")
    baseline_results={}
    for name,part in [("validation",val),("test",test)]:
        baseline_results[name]={k:metrics(part.normal_energy_kwh,p) for k,p in {"mean":mean_baseline(train,part),"previous_day":lag_baseline(d,part,1),"previous_week":lag_baseline(d,part,7)}.items()}
    save_json(REPORT_DIR/"baseline_metrics.json",baseline_results)
    import joblib
    import lightgbm
    import sklearn
    import shap
    # Separate chronological portion of training for residual detector.
    dates=train.timestamp.drop_duplicates()
    boundary=dates.iloc[int(len(dates)*.8)]
    early=train[train.timestamp<boundary]
    monitor=train[train.timestamp>=boundary]
    # Early stopping for auxiliary forecast must not see detector training targets.
    cut=early.timestamp.drop_duplicates().iloc[int(early.timestamp.nunique()*.85)]
    early_model,early_prep=train_forecast(early[early.timestamp<cut],early[early.timestamp>=cut])
    detector=train_detector(monitor,early_model.predict(early_prep.transform(monitor)).clip(min=0))
    model,prep=train_forecast(train,val)
    def predict(x): return model.predict(prep.transform(x)).clip(min=0)
    pv,pt=predict(val),predict(test)
    q=calibrate(val.normal_energy_kwh,pv)
    forecast={"validation":grouped_metrics(val,pv),"test":grouped_metrics(test,pt),"prediction_interval":coverage(test.normal_energy_kwh.to_numpy(),pt,q)}
    for name,part,pred in [("validation",val,pv),("test",test,pt)]:
        comparisons={"mean":mean_baseline(train,part),"previous_day":lag_baseline(d,part,1),"previous_week":lag_baseline(d,part,7)}
        forecast[name]["baselines"]={}
        for k,b in comparisons.items():
            ok=np.isfinite(b)
            forecast[name]["baselines"][k]={"baseline":metrics(part.normal_energy_kwh,b),"lightgbm_same_rows":metrics(part.normal_energy_kwh[ok],pred[ok]) if ok.any() else None}
    xv,xt=monitoring_features(val,pv),monitoring_features(test,pt)
    sv,st=anomaly_scores(detector,xv),anomaly_scores(detector,xt)
    thresholds=calibrate_thresholds(val,xv.residual.to_numpy(),sv)
    r,i,c=flags(test,xt.residual.to_numpy(),st,thresholds)
    anomaly={k:evaluate(test.is_anomaly,p,s) for k,p,s in [("residual",r,xt.residual),("isolation",i,st),("combined",c,combined_scores(test,xt.residual.to_numpy(),st,thresholds))]}
    anomaly["category_recall"]={k:float(c[g.to_numpy()].mean()) for k in test.anomaly_type.unique() if k!="NORMAL" for g in [test.anomaly_type==k]}
    valid_unscheduled=(test.is_unscheduled_usage==1)&(test.is_anomaly==0)
    anomaly["legitimate_unscheduled"]={"count":int(valid_unscheduled.sum()),"flagged":int(c[valid_unscheduled].sum())}
    x=prep.transform(test.sample(min(500,len(test)),random_state=SEED))
    values=np.asarray(shap.TreeExplainer(model).shap_values(x))
    importance={k:float(v) for k,v in zip(x.columns,np.abs(values).mean(axis=0))}
    for n,obj in [("lightgbm_model",model),("forecast_preprocessor",prep),("isolation_forest",detector)]:
        path=output(MODEL_DIR/(n+".joblib")); joblib.dump(obj,path)
        if n=="lightgbm_model": np.testing.assert_allclose(joblib.load(path).predict(x),model.predict(x))
    save_json(MODEL_DIR/"forecast_feature_schema.json",{"features":FEATURES,"categories":prep.categories})
    save_json(MODEL_DIR/"anomaly_feature_schema.json",{"features":MONITOR_FEATURES,"preprocessing":"numeric, no scaling"})
    save_json(MODEL_DIR/"anomaly_thresholds.json",thresholds)
    save_json(MODEL_DIR/"prediction_interval_config.json",{"room_q":q,"nominal":.9})
    save_json(REPORT_DIR/"forecast_metrics.json",forecast)
    save_json(REPORT_DIR/"anomaly_metrics.json",anomaly)
    save_json(MODEL_DIR/"model_metadata.json",{"version":"1","trained_at":datetime.now(timezone.utc).isoformat(),"dataset":str(DATASET_PATH.relative_to(REPO_ROOT)),"sha256":hashlib.sha256(DATASET_PATH.read_bytes()).hexdigest(),"schema":{k:str(v) for k,v in d.dtypes.items()},"features":FEATURES,"categories":prep.categories,"split":read_json(REPORT_DIR/"data_split.json"),"hyperparameters":model.get_params(),"python":sys.version,"libraries":{k:md.version(k) for k in ["numpy","pandas","lightgbm","scikit-learn","shap","joblib"]},"seed":SEED,"room_buildings":d.groupby("room_id").building_id.last().to_dict(),"global_shap":importance,"synthetic":True})
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig,ax=plt.subplots(); ax.scatter(test.normal_energy_kwh.iloc[::50],pt[::50],s=3); ax.set(xlabel="Actual kWh",ylabel="Predicted kWh"); fig.savefig(output(REPORT_DIR/"figures/actual_predicted.png")); plt.close(fig)
    fig,ax=plt.subplots(); ax.hist(test.normal_energy_kwh-pt,bins=60); ax.set(xlabel="Residual kWh"); fig.savefig(output(REPORT_DIR/"figures/residuals.png")); plt.close(fig)
    shap.summary_plot(values,x,show=False,plot_type="bar"); plt.savefig(output(REPORT_DIR/"figures/shap_importance.png"),bbox_inches="tight"); plt.close()
    # Numeric display encoding for categorical values; SHAP values remain unchanged.
    display=x.copy()
    for col in prep.categories: display[col]=display[col].cat.codes
    shap.summary_plot(values,display,show=False); plt.savefig(output(REPORT_DIR/"figures/shap_summary.png"),bbox_inches="tight"); plt.close()
    print("Training and evaluation complete")
if __name__=="__main__": main()

