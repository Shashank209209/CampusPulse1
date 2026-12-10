"""Interactive, read-only testing of CampusPulse's selected saved models."""
import sys
from pathlib import Path
import subprocess

# The system interpreter may lack ML dependencies; prefer the project's existing
# interpreter for the CLI, without installing anything or retraining.
if __name__ == "__main__":
    venv = Path(__file__).resolve().parent / ".venv" / "Scripts" / "python.exe"
    if venv.is_file() and Path(sys.executable).resolve() != venv.resolve():
        raise SystemExit(subprocess.call([str(venv), "-B", "-m", "ml.test_models_interactive", *sys.argv[1:]]))

import json
import tempfile
from functools import lru_cache
import pandas as pd
from . import inference as inf
from .config import MODEL_DIR, REPORT_DIR, CACHE_DIR, ML_ROOT, read_json
from .data_loader import load_dataset
from .feature_engineering import RAW

MENU = [
    "Display trained model inventory", "Display LightGBM hyperparameters",
    "Display Isolation Forest hyperparameters", "Display forecasting evaluation metrics",
    "Display standalone Isolation Forest evaluation metrics", "Display combined anomaly detection metrics",
    "Compare original and retrained models", "Display independent synthetic evaluation results",
    "Test room-level energy forecasting", "Test building-level energy forecasting",
    "Test campus-level energy forecasting", "Test normal electricity consumption",
    "Test abnormal electricity consumption", "Generate SHAP explanations",
    "Display calibrated prediction intervals", "Verify live Open-Meteo Weather API", "Exit",
]
EQUIPMENT = [
    ("AC", "num_ac", "ac_power_watts", "ac_runtime_minutes", "ac_units_on"),
    ("Fans", "num_fans", "fan_power_watts", "fan_runtime_minutes", "fans_on"),
    ("Lights", "num_lights", "light_power_watts", "light_runtime_minutes", "lights_on"),
    ("Computers", "num_computers", "computer_power_watts", "computer_runtime_minutes", "computers_on"),
    ("Projectors", "num_projectors", "projector_power_watts", "projector_runtime_minutes", "projectors_on"),
]

def show(value):
    print(json.dumps(value, indent=2, default=str, ensure_ascii=True, allow_nan=False))

def clean(value):
    return None if pd.isna(value) else value.item() if hasattr(value, "item") else value

def selected_models():
    return inf.load_models()

@lru_cache(maxsize=1)
def dataset():
    return load_dataset()

def file_list(path):
    return [{"name": str(p.relative_to(ML_ROOT)), "bytes": p.stat().st_size}
            for p in sorted(path.iterdir()) if p.is_file()] if path.is_dir() else []

def inventory():
    m = selected_models()
    originals = file_list(MODEL_DIR)
    candidates = file_list(CACHE_DIR.parent / "retraining_challenger")
    backups = [x for x in originals if "original" in x["name"].lower() or "backup" in x["name"].lower()]
    for base in (MODEL_DIR, CACHE_DIR.parent):
        for folder in base.iterdir() if base.exists() else []:
            if folder.is_dir() and ("backup" in folder.name.lower() or "original" in folder.name.lower()):
                backups.extend(file_list(folder))
    primary = m["lightgbm_model"]
    detector = m["isolation_forest"]
    return {
        "primary_trained_models": 2, "deployment_version": m["metadata"]["version"],
        "trained_at": m["metadata"]["trained_at"],
        "original_deployment_artifacts_excluding_backups": len(originals)-sum(x in backups for x in originals),
        "all_files_in_models_directory": len(originals),
        "candidate_artifacts": len(candidates), "backup_artifacts": len(backups),
        "inventory_note": "Preprocessor and configuration files are artifacts, not trained ML models. Original threshold JSON is a backup configuration, not a backup model.",
        "deployment_files": originals, "candidate_files": candidates, "backup_files": backups,
        "LightGBM": {"trees": primary.booster_.num_trees(), "input_features": primary.n_features_in_,
                     "best_iteration": primary.best_iteration_, "hyperparameters": primary.get_params()},
        "Isolation Forest": {"trees": len(detector.estimators_), "input_features": detector.n_features_in_,
                             "hyperparameters": detector.get_params()},
    }

def forecast_metrics(m):
    out = {k:m[k] for k in ("mae","rmse","wape","mape","mape_coverage","mape_min_kwh","r2","n") if k in m}
    if "rmse" in out:
        out["mse_kwh_squared_derived_from_saved_rmse"] = out["rmse"]**2
    return out

def classification(m):
    out = dict(m)
    if "confusion_matrix" in m:
        (tn,fp),(fn,tp) = m["confusion_matrix"]
        n=tn+fp+fn+tp
        out["classification_accuracy"] = (tn+tp)/n if n else None
        out["balanced_accuracy"] = (tn/(tn+fp)+tp/(tp+fn))/2 if tn+fp and tp+fn else None
    return out

def forecast_report():
    f=inf.get_model_metrics()["forecasting"]
    return {part:{scope:forecast_metrics(f[part][scope]) for scope in ("interval","building_total","campus_total")}
            for part in ("validation","test")}

def comparison():
    r=read_json(REPORT_DIR/"retraining_comparison.json")
    return {"protocol":r["protocol"],"decision":r["decision"],"gates":r["gates"],
            "evaluations":{name:{k:{"forecast":forecast_metrics(v["forecast"]),"anomaly":classification(v["anomaly"])}
                                 for k,v in pair.items()} for name,pair in r["evaluations"].items()}}

def independent():
    r=read_json(REPORT_DIR/"refinement_metrics.json")
    locked=read_json(REPORT_DIR/"locked_synthetic_evaluation.json")
    return {"first_scenario":{"protocol":r["fresh_protocol"],"deployed":classification(r["fresh_deployed"]),
                              "forecast":forecast_metrics(r["fresh_forecast"])},
            "locked_second":{"protocol":locked["protocol"],"before":classification(locked["before"]),
                             "after":classification(locked["after"]),"forecast":forecast_metrics(locked["forecast"])},
            "retraining_locked_test":comparison()["evaluations"]["locked_synthetic_test"],
            "occupied_utilization_locked_test":{k:classification(v) for k,v in read_json(REPORT_DIR/"occupied_utilization_evaluation.json")["evaluations"]["locked_synthetic_test"].items()} if (REPORT_DIR/"occupied_utilization_evaluation.json").exists() else None}

def choose(prompt, valid, default):
    print("Available:", ", ".join(map(str,valid)))
    value=input(f"{prompt} [{default}]: ").strip().upper() or str(default)
    if value not in valid: raise ValueError(f"Invalid {prompt}: {value}")
    return value

def select_rows(frame, scope="room"):
    if frame.empty: raise ValueError("No eligible records for this scenario")
    if scope=="room":
        ids=sorted(frame.room_id.unique().tolist())
        room=choose("Room ID",ids,ids[0]); frame=frame[frame.room_id==room]
    elif scope=="building":
        ids=sorted(frame.building_id.unique().tolist())
        building=choose("Building ID",ids,ids[0]); frame=frame[frame.building_id==building]
    days=sorted(frame.timestamp.dt.strftime("%Y-%m-%d").unique().tolist())
    # Show exact ranges, not the misleading overall min/max across gaps.
    ranges=[]
    for value in days:
        if ranges and (pd.Timestamp(value)-pd.Timestamp(ranges[-1][-1])).days==1:
            ranges[-1].append(value)
        else:
            ranges.append([value])
    print(f"Available dates for this room/building/scenario ({len(days)}):")
    print("; ".join(r[0] if len(r)==1 else f"{r[0]} to {r[-1]}" for r in ranges))
    default=days[-1]
    while True:
        day=input(f"Date YYYY-MM-DD or DD/MM/YYYY [Enter = {default}, ? = numbered list, q = cancel]: ").strip()
        if day.lower()=="q": raise ValueError("Date selection cancelled")
        if day=="?":
            print(", ".join(f"{i}. {d}" for i,d in enumerate(days,1)))
            continue
        if not day:
            day=default
        elif day.isdigit():
            number=int(day)
            day=days[number-1] if 1<=number<=len(days) else ""
        else:
            from datetime import datetime
            for fmt in ("%Y-%m-%d","%d/%m/%Y","%d-%m-%Y","%Y/%m/%d"):
                try:
                    day=datetime.strptime(day,fmt).strftime("%Y-%m-%d")
                    break
                except ValueError:
                    pass
        if day in days: break
        print("Date unavailable for this selection. Choose a listed date, type ? for numbered options, or press Enter for the latest available date.")
    frame=frame[frame.timestamp.dt.strftime("%Y-%m-%d")==day]
    times=sorted(frame.timestamp.dt.strftime("%H:%M").unique().tolist())
    slot=choose("Time IST (HH:MM)",times,times[0])
    return frame[frame.timestamp.dt.strftime("%H:%M")==slot].copy()

def monitoring_fields(row):
    # Only forecast features and monitoring inputs are passed; never evaluation labels.
    keys=set(RAW+["timestamp","actual_occupancy","observed_energy_kwh","hour","is_weekend","is_synthetic"])
    keys.update(item[3] for item in EQUIPMENT)
    return {k:clean(row[k]) for k in keys if k in row}

def room_details(row, hypothetical=False):
    payload=monitoring_fields(row)
    prediction=inf.predict_room_energy([payload],str(row["room_id"]))[0]
    result={"mode":"HYPOTHETICAL - not a dataset observation" if hypothetical else "HISTORICAL SYNTHETIC REPLAY",
            "room_id":str(row["room_id"]),"building_id":str(row["building_id"]),
            "room_type":str(row["room_type"]),"timestamp_ist":str(row["timestamp"]),
            "expected_occupancy":clean(row["expected_occupancy"]),"actual_occupancy":clean(row["actual_occupancy"]),
            "outdoor_temperature_c":clean(row["outdoor_temperature_c"]),
            "equipment":[{"device":name,"installed":clean(row.get(count)),"rated_watts_per_unit":clean(row.get(watts)),
                          "runtime_minutes":clean(row.get(runtime)),"units_on":clean(row.get(units))}
                         for name,count,watts,runtime,units in EQUIPMENT],
            **prediction,"observed_synthetic_kwh":clean(row["observed_energy_kwh"]),
            "residual_kwh":float(row["observed_energy_kwh"])-prediction["predicted_energy_kwh"]}
    if not hypothetical:
        result["dataset_label"]={"is_anomaly":clean(row["is_anomaly"]),"type":str(row["anomaly_type"])}
    try:
        detected=inf.detect_anomalies([payload])[0]
        incident=inf.get_anomaly_incidents([payload])
        result.update(anomaly_score=detected["anomaly_score"],detected=detected["detected"],
                      detailed_device_evidence_available=detected["detailed_device_evidence_available"],
                      suspected_cause=incident[0]["suspected_cause"] if incident else "No incident flagged",
                      supporting_evidence=incident[0]["supporting_evidence"] if incident else ["No flagged incident; not proof of normal operation."])
    except (ValueError, KeyError) as e:
        result["monitoring_unavailable"]=str(e)
    result["shap"]=inf.explain_prediction(payload)
    return result

def aggregate_details(frame,scope):
    if scope=="building":
        key=str(frame.building_id.iloc[0]); out=inf.predict_building_energy(frame,key)
    else:
        key="campus"; out=inf.predict_campus_energy(frame)
    return {"mode":"HISTORICAL SYNTHETIC REPLAY","scope":key,"timestamp_ist":str(frame.timestamp.iloc[0]),
            "rooms":len(frame),"expected_occupancy":int(frame.expected_occupancy.sum()),
            "actual_occupancy":int(frame.actual_occupancy.sum()),"observed_synthetic_kwh":float(frame.observed_energy_kwh.sum()),
            "residual_kwh":float(frame.observed_energy_kwh.sum())-out[0]["predicted_energy_kwh"],"forecast":out[0]}

def eligible_hypothetical(frame, scenario):
    # Use detailed normal rows as physical baselines, never alter the saved dataset.
    rows=frame[(frame.is_anomaly==0)&(frame.has_detailed_device_data==1)]
    if scenario in ("normal","occupied"):
        rows=rows[(rows.class_scheduled==1)&(rows.actual_occupancy>0)]
        if scenario=="normal": return rows[rows.room_type=="classroom"]
        return rows[(rows.installed_power_kw*.5-rows.observed_energy_kwh)>.1]
    rows=rows[(rows.class_scheduled==0)&(rows.actual_occupancy==0)&(rows.minutes_to_next_class>30)]
    if scenario=="ac":
        return rows[(rows.num_ac>0)&(rows.ac_runtime_minutes==0)&(rows.minutes_since_last_class.between(0,180))]
    if scenario=="computer":
        return rows[(rows.num_computers>0)&(rows.computer_runtime_minutes==0)&((rows.hour<6)|(rows.hour>=22))]
    if scenario=="lights":
        return rows[(rows.room_type=="classroom")&(rows.num_lights>0)&(rows.light_runtime_minutes==0)]
    raise ValueError("Unknown scenario")

def hypothetical_row(row,scenario):
    r=row.copy()
    if scenario=="normal": return r
    if scenario=="occupied":
        # Add a hypothetical additional metered load within installed half-hour capacity.
        headroom=float(r.installed_power_kw)*.5-float(r.observed_energy_kwh)
        if headroom<=.1: raise ValueError("Insufficient installed-power headroom")
        r["observed_energy_kwh"]+=min(headroom*.8,1.0)
    else:
        item=next(v for v in EQUIPMENT if v[0]=={"ac":"AC","computer":"Computers","lights":"Lights"}[scenario])
        _,count,watts,runtime,units=item
        n=int(r[count]); power=float(r[watts]); headroom=float(r.installed_power_kw)*.5-float(r.observed_energy_kwh)
        n=min(n,int(headroom/(power*.5/1000))) if power>0 else 0
        if n<1: raise ValueError("No plausible equipment load fits installed power")
        r[runtime]=30.; r[units]=n
        r["observed_energy_kwh"]+=n*power*.5/1000
    return r

def consumption(normal):
    frame=dataset()
    mode=input("1 Historical replay, 2 Hypothetical scenario [1]: ").strip() or "1"
    if mode=="1":
        eligible=frame[frame.is_anomaly==int(not normal)]
        if not normal:
            cats=sorted(eligible.anomaly_type.unique().tolist())
            cat=choose("Anomaly category",cats,cats[0]); eligible=eligible[eligible.anomaly_type==cat]
        show(room_details(select_rows(eligible).iloc[0]))
    elif mode=="2":
        choices={"1":"ac","2":"computer","3":"lights","4":"occupied"}
        if normal: scenario="normal"
        else:
            print("1 AC after class; 2 Overnight computers; 3 Lights in empty classroom; 4 Excess occupied-hour load")
            choice=input("Scenario [1]: ").strip() or "1"
            if choice not in choices: raise ValueError("Invalid scenario")
            scenario=choices[choice]
        row=select_rows(eligible_hypothetical(frame,scenario)).iloc[0]
        result=room_details(hypothetical_row(row,scenario),True)
        result["hypothetical_scenario"]=scenario
        result["note"]="Scenario input is hypothetical; detector may or may not flag it. Occupied extra load is not attributed to a specific device."
        show(result)
    else: raise ValueError("Choose 1 or 2")

def weather():
    """Force direct API requests in a new cache; report cached fallback separately."""
    from . import weather_service
    original=weather_service.CACHE_DIR
    original.mkdir(parents=True,exist_ok=True)
    tomorrow=str((pd.Timestamp.now(tz="Asia/Kolkata").normalize()+pd.Timedelta(days=1)).date())
    with tempfile.TemporaryDirectory(prefix="interactive_live_",dir=original) as path:
        for name,func,date in [("Historical",inf.fetch_historical_weather,"2025-03-01"),("Forecast",inf.fetch_weather_forecast,tomorrow)]:
            weather_service.CACHE_DIR=Path(path)
            try:
                actual=func(date,date)
                show({"endpoint":name,"date":date,"source":actual["source"],"rows":len(actual["records"]),"first":actual["records"][0]})
            except (RuntimeError,ValueError) as e:
                print(f"{name} direct request failed: {e}")
                weather_service.CACHE_DIR=original
                try:
                    actual=func(date,date)
                    show({"endpoint":name,"fallback_source":actual["source"],"rows":len(actual["records"])})
                except (RuntimeError,ValueError) as fallback:
                    print(f"No usable fallback: {fallback}")
            finally:
                weather_service.CACHE_DIR=original

def dispatch(option):
    if option==1: show(inventory())
    elif option in (2,3):
        m=selected_models(); model=m["lightgbm_model" if option==2 else "isolation_forest"]
        show({"hyperparameters":model.get_params(),"input_features":model.n_features_in_,
              "trees":model.booster_.num_trees() if option==2 else len(model.estimators_)})
    elif option==4:
        print("Historical validation/test synthetic data; retrospective. R2 is explained variation, not accuracy. WAPE/MAPE are percentages; MAPE coverage is a fraction.")
        show(forecast_report())
    elif option in (5,6):
        print("Retrospective historical synthetic evaluation. Classification metrics are fractions.")
        a=inf.get_model_metrics()["anomaly_detection"]
        show(classification(a["isolation" if option==5 else "combined"]))
        if option==6: show({"category_recall":a["category_recall"]})
    elif option==7: show(comparison())
    elif option==8: show(independent())
    elif option==9: show(room_details(select_rows(dataset()).iloc[0]))
    elif option in (10,11):
        scope="building" if option==10 else "campus"; show(aggregate_details(select_rows(dataset(),scope),scope))
    elif option in (12,13): consumption(option==12)
    elif option==14:
        row=select_rows(dataset()).iloc[0]; show(inf.explain_prediction(monitoring_fields(row)))
    elif option==15:
        show({"calibration":selected_models()["uncertainty"],"room_evaluation":inf.get_model_metrics()["forecasting"]["prediction_interval"],
              "aggregate_evaluation":inf.get_model_metrics()["forecasting"]["aggregate_prediction_intervals"],
              "note":"30-minute bounds only; nominal coverage is not guaranteed."})
    elif option==16: weather()

def main():
    print("CampusPulse interactive ML testing | Synthetic campus data | No retraining")
    try: selected_models()
    except (FileNotFoundError,ImportError,ValueError,OSError) as e:
        print(f"Cannot load deployment models: {e}. Verify ml/models and activate ml/.venv.")
        return 1
    while True:
        try:
            print("\n"+"\n".join(f"{i}. {name}" for i,name in enumerate(MENU,1)))
            raw=input("Select option (1-17): ").strip()
            if not raw.isdigit() or not 1<=int(raw)<=17:
                print("Invalid selection. Enter a number from 1 to 17."); continue
            option=int(raw)
            if option==17: print("Exiting CampusPulse."); return 0
            dispatch(option)
        except (EOFError,KeyboardInterrupt):
            print("\nExiting CampusPulse."); return 0
        except (ValueError,KeyError,FileNotFoundError,RuntimeError,OSError,ImportError) as e:
            print(f"Unable to complete selection: {e}. Returning to menu.")

if __name__=="__main__":
    raise SystemExit(main())
