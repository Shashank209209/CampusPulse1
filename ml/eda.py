import pandas as pd
from .config import REPORT_DIR,output
def run_eda(d):
    sections={"Dimensions":str(d.shape),"Data types":d.dtypes.to_string(),"Missing values":d.isna().sum().to_string(),"Energy distribution":d[["normal_energy_kwh","observed_energy_kwh"]].describe().to_string(),"Consumption by room type":d.groupby("room_type")[["normal_energy_kwh","observed_energy_kwh"]].sum().to_string(),"Building totals":d.groupby("building_id").observed_energy_kwh.sum().to_string(),"Hourly mean":d.groupby("hour").observed_energy_kwh.mean().to_string(),"Daily totals":d.groupby(d.timestamp.dt.date).observed_energy_kwh.sum().to_string(),"Weekly totals":d.groupby(d.timestamp.dt.strftime("%G-%V")).observed_energy_kwh.sum().to_string(),"Weekend and holiday":d.groupby(["is_weekend","is_holiday"]).observed_energy_kwh.mean().to_string(),"Anomaly categories":d.anomaly_type.value_counts().to_string(),"Normal vs abnormal":d.groupby("is_anomaly").observed_energy_kwh.describe().to_string(),"Indoor temperature":d.indoor_temperature_c.describe().to_string(),"Equipment energy (detailed source only)":d.filter(regex="^(ac|fan|lighting|computer|projector|standby)_energy_kwh$").sum(min_count=1).to_string(),"Potential excess by room (simulated, not guaranteed savings)":d.groupby("room_id").excess_energy_kwh.sum().to_string(),"Correlations":d[["outdoor_temperature_c","relative_humidity_percent","actual_occupancy","indoor_temperature_c","observed_energy_kwh"]].corr().to_string()}
    output(REPORT_DIR/"eda_report.md").write_text("# Synthetic campus EDA\nTwo non-contiguous periods with different simulator configurations. Device breakdown absent for 2025.\n"+"\n".join(f"## {k}\n```\n{v}\n```" for k,v in sections.items()),encoding="utf-8")
    # Plotly is available in this environment; standalone HTML retains real data.
    import plotly.express as px
    daily=d.groupby(d.timestamp.dt.date).observed_energy_kwh.sum().reset_index(name="kwh")
    plots={"daily":px.line(daily,x="timestamp",y="kwh"),"room_type":px.box(d.iloc[::40],x="room_type",y="observed_energy_kwh"),"hourly":px.line(d.groupby("hour").observed_energy_kwh.mean().reset_index(),x="hour",y="observed_energy_kwh"),"anomaly_categories":px.bar(d.anomaly_type.value_counts().rename_axis("category").reset_index(name="count"),x="category",y="count")}
    for k,c in [("temperature","outdoor_temperature_c"),("humidity","relative_humidity_percent"),("occupancy","actual_occupancy")]: plots[k]=px.scatter(d.iloc[::100],x=c,y="observed_energy_kwh",color="room_type")
    for k,fig in plots.items(): fig.write_html(output(REPORT_DIR/f"figures/{k}.html"),include_plotlyjs="directory")
if __name__=="__main__":
    from .data_loader import load_dataset
    run_eda(load_dataset())

