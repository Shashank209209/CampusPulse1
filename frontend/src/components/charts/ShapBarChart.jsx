import React from "react";
import Plot, { BASE_PLOT_CONFIG, BASE_PLOT_LAYOUT } from "./PlotlyPlot";

const FEATURE_LABELS = {
  class_scheduled: "Class Scheduled",
  expected_occupancy: "Expected Occupancy",
  capacity: "Room Capacity",
  area_sqft: "Area (sq ft)",
  installed_power_kw: "Installed Power (kW)",
  num_ac: "AC Units",
  num_fans: "Ceiling Fans",
  num_lights: "Light Fixtures",
  num_computers: "Computers",
  num_projectors: "Projectors",
  outdoor_temperature_c: "Outdoor Temp (°C)",
  relative_humidity_percent: "Humidity (%)",
  is_weekend: "Weekend",
  is_holiday: "Holiday",
  hour_sin: "Time of Day (sin)",
  hour_cos: "Time of Day (cos)",
  weekday_sin: "Weekday (sin)",
  weekday_cos: "Weekday (cos)",
  building_id: "Building",
  room_id: "Room ID",
  room_type: "Room Type",
  source_dataset: "Dataset Period",
  source_schema_version: "Schema Version",
  configuration_version: "Config Version",
};

const BOOLEAN_FEATURES = new Set(["class_scheduled", "is_weekend", "is_holiday"]);

function formatFeatureValue(feature, value) {
  if (value === null || value === undefined || value === "") return "N/A";
  if (BOOLEAN_FEATURES.has(feature) && (value === 0 || value === 1 || value === 0.0 || value === 1.0)) {
    return Number(value) >= 0.5 ? "Yes" : "No";
  }
  if (typeof value === "number" && Number.isFinite(value)) {
    return Number.isInteger(value) ? String(value) : value.toFixed(2);
  }
  return String(value);
}

export default function ShapBarChart({ contributions = [] }) {
  if (!contributions.length) {
    return <p className="card-desc">Select an incident to inspect SHAP feature contributions.</p>;
  }

  const normalized = contributions.map((c) => ({
    feature: c.feature,
    value: c.value,
    impact: Number(c.contribution ?? c.shap_value ?? 0),
  }));

  const sorted = [...normalized].sort((a, b) => Math.abs(a.impact) - Math.abs(b.impact));
  const labels = sorted.map((c) => {
    const label = FEATURE_LABELS[c.feature] || c.feature;
    return `${label}: ${formatFeatureValue(c.feature, c.value)}`;
  });
  const values = sorted.map((c) => c.impact);
  const colors = values.map((v) => (v >= 0 ? "#f59e0b" : "#22c55e"));

  return (
    <div>
      <div className="chart-subbar" style={{ fontSize: "0.78rem" }}>
        <span>
          <strong style={{ color: "#15803d" }}>Green bars (-):</strong> Lowers predicted normal
          load
        </span>
        <span>
          <strong style={{ color: "#b45309" }}>Amber bars (+):</strong> Raises predicted normal
          load
        </span>
      </div>

      <Plot
        data={[
          {
            type: "bar",
            orientation: "h",
            x: values,
            y: labels,
            text: values.map((v) => `${v >= 0 ? "+" : ""}${v.toFixed(3)} kWh`),
            textposition: "outside",
            cliponaxis: false,
            marker: {
              color: colors,
              line: { color: "#133a2b", width: 0.6 },
            },
            hovertemplate: "%{y}<br>SHAP impact: %{x:+.4f} kWh<extra></extra>",
          },
        ]}
        layout={{
          ...BASE_PLOT_LAYOUT,
          height: Math.max(250, sorted.length * 42 + 75),
          margin: { t: 14, r: 78, b: 46, l: 195 },
          hovermode: "closest",
          xaxis: {
            title: "SHAP Contribution to Predicted Normal Energy (kWh)",
            zeroline: true,
            zerolinecolor: "#64748b",
            zerolinewidth: 1.5,
            gridcolor: "#e6f2ec",
          },
          yaxis: { automargin: true },
        }}
        config={BASE_PLOT_CONFIG}
        useResizeHandler
        style={{ width: "100%", height: `${Math.max(250, sorted.length * 42 + 75)}px` }}
      />
    </div>
  );
}
