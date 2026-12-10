import numpy as np
from .model_loader import load_models
def explain_prediction(row):
    import shap
    import pandas as pd
    m=load_models(); x=m["forecast_preprocessor"].transform(pd.DataFrame([row]))
    explainer=shap.TreeExplainer(m["lightgbm_model"])
    v=np.asarray(explainer.shap_values(x))[0]; base=float(np.asarray(explainer.expected_value).item()); raw=float(m["lightgbm_model"].predict(x)[0])
    if not np.isclose(base+v.sum(),raw,atol=1e-5): raise RuntimeError("SHAP reconciliation failed")
    contributions=[{"feature":c,"value":str(x.iloc[0][c]),"shap_value":float(s)} for c,s in zip(x.columns,v)]
    return {"base_value_kwh":base,"raw_prediction_kwh":raw,"predicted_energy_kwh":max(0,raw),"shap_contributions":sorted(contributions,key=lambda z:abs(z["shap_value"]),reverse=True),"note":"SHAP explains forecast, not anomaly causation"}
def get_feature_importance():
    m=load_models()
    return m["metadata"]["global_shap"]

