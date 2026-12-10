import numpy as np
from .config import REPORT_DIR, save_json
from .feature_engineering import prepare_forecast_features
def validate_dataset(df, report=True):
    issues = {}
    def count(k,mask): issues[k]=int(mask.sum())
    count("duplicate_room_timestamp",df.duplicated(["room_id","timestamp"]))
    count("negative_energy",(df[["normal_energy_kwh","observed_energy_kwh"]]<0).any(axis=1))
    count("invalid_occupancy",((df.actual_occupancy<0)|(df.actual_occupancy>df.room_capacity)|(df.expected_occupancy<0)|(df.expected_occupancy>df.room_capacity)))
    count("invalid_runtime",((df.filter(regex="_runtime_minutes$")<0)|(df.filter(regex="_runtime_minutes$")>30)).any(axis=1))
    count("invalid_equipment_count",((df[["ac_units_on","fans_on","lights_on","computers_on","projectors_on"]].to_numpy()>df[["num_ac","num_fans","num_lights","num_computers","num_projectors"]].to_numpy())).any(axis=1))
    count("invalid_label",~df.is_anomaly.isin([0,1])|((df.anomaly_type=="NORMAL")!=(df.is_anomaly==0)))
    weather=df.groupby("timestamp")[["outdoor_temperature_c","relative_humidity_percent"]].nunique()
    count("weather_inconsistent_timestamps",(weather>1).any(axis=1))
    components=df[["ac_energy_kwh","fan_energy_kwh","lighting_energy_kwh","computer_energy_kwh","projector_energy_kwh","standby_energy_kwh"]]
    count("component_mismatch", (components.sum(axis=1,min_count=6)-df.observed_energy_kwh).abs()>.01)
    ordered=df.sort_values(["room_id","timestamp"])
    prev=ordered.groupby("room_id").indoor_temperature_end_c.shift()
    delta=ordered.groupby("room_id").timestamp.diff().dt.total_seconds()
    count("temperature_discontinuity",(delta==1800)&((ordered.indoor_temperature_start_c-prev).abs()>.1))
    result={"rows":len(df),"columns":len(df.columns),"buildings":df.building_id.nunique(),"rooms":df.room_id.nunique(),"start":str(df.timestamp.min()),"end":str(df.timestamp.max()),"missing":{k:int(v) for k,v in df.isna().sum().items()},"checks":issues,"timestamp_gaps_seconds":{str(k):int(v) for k,v in df.timestamp.drop_duplicates().sort_values().diff().dt.total_seconds().value_counts().items()},"anomaly_categories":df.anomaly_type.value_counts().to_dict(),"unscheduled":int(df.is_unscheduled_usage.sum()),"energy_summary":df[["normal_energy_kwh","observed_energy_kwh"]].describe().to_dict(),"source_counts":df.source_dataset.value_counts().to_dict()}
    try: prepare_forecast_features(df); result["forecast_inputs_valid"]=True
    except ValueError as e: result["forecast_inputs_valid"]=False; result["feature_error"]=str(e)
    if report: save_json(REPORT_DIR/"dataset_quality.json",result)
    return result

