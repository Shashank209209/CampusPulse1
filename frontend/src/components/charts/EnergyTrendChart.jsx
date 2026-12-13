import React, { useState } from "react";
import Plot, { BASE_PLOT_CONFIG, BASE_PLOT_LAYOUT } from "./PlotlyPlot";

export default function EnergyTrendChart({ trend = [], buildings = [] }) {
  const [viewMode, setViewMode] = useState("trend");
  const [showPeakLine, setShowPeakLine] = useState(true);

  if (!trend.length) {
    return <p className="card-desc">No trend data available for the latest dataset period.</p>;
  }

  const isDaily = trend.every((pt) => (pt.timestamp || "").includes("T00:00:00"));
  const labels = trend.map((pt) =>
    isDaily ? (pt.timestamp || "").slice(0, 10) : (pt.timestamp || "").slice(11, 16)
  );
  const observed = trend.map((pt) => Number((pt.observed_kwh ?? 0).toFixed(2)));
  const hasNormal = trend.some((pt) => pt.normal_kwh !== null && pt.normal_kwh !== undefined);
  const normal = trend.map((pt) =>
    pt.normal_kwh !== null && pt.normal_kwh !== undefined ? Number(pt.normal_kwh.toFixed(2)) : null
  );
  const maxObs = observed.length ? Math.max(...observed) : 0;

  return (
    <div>
      <div className="inline-controls-strip">
        <div className="btn-group" role="group" aria-label="Trend Chart View">
          <button
            type="button"
            className={viewMode === "trend" ? "active" : ""}
            onClick={() => setViewMode("trend")}
          >
            {isDaily ? "Daily Energy Trend" : "Energy Trend"}
          </button>
          <button
            type="button"
            className={viewMode === "bars" ? "active" : ""}
            onClick={() => setViewMode("bars")}
          >
            Period Bars
          </button>
          {buildings.length > 0 && (
            <button
              type="button"
              className={viewMode === "buildings" ? "active" : ""}
              onClick={() => setViewMode("buildings")}
            >
              Building Breakdown
            </button>
          )}
        </div>

        {viewMode === "trend" && (
          <label className="control-inline" style={{ cursor: "pointer", fontWeight: 500 }}>
            <input
              type="checkbox"
              checked={showPeakLine}
              onChange={(e) => setShowPeakLine(e.target.checked)}
            />
            <span>Peak Reference ({maxObs.toLocaleString()} kWh)</span>
          </label>
        )}
      </div>

      {viewMode === "trend" && (
        <Plot
          data={[
            ...(hasNormal
              ? [
                  {
                    x: labels,
                    y: normal,
                    type: "scatter",
                    mode: "lines",
                    name: "Predicted Normal (kWh)",
                    line: { color: "#16a34a", width: 2.4 },
                    fill: "tozeroy",
                    fillcolor: "rgba(34, 197, 94, 0.1)",
                  },
                ]
              : []),
            {
              x: labels,
              y: observed,
              type: "scatter",
              mode: "lines+markers",
              name: "Simulated Observed (kWh)",
              line: { color: "#15803d", width: 2.5 },
              marker: { size: 5, color: "#15803d" },
              fill: hasNormal ? "tonexty" : "tozeroy",
              fillcolor: hasNormal ? "rgba(217, 119, 6, 0.12)" : "rgba(34, 197, 94, 0.12)",
              hovertemplate: "%{y:,.1f} kWh<extra>Observed</extra>",
            },
            ...(showPeakLine
              ? [
                  {
                    x: [labels[0], labels[labels.length - 1]],
                    y: [maxObs, maxObs],
                    type: "scatter",
                    mode: "lines",
                    name: `Peak (${maxObs.toLocaleString()} kWh)`,
                    line: { color: "#0d9488", width: 1.5, dash: "dot" },
                    hovertemplate: "%{y:,.1f} kWh<extra>Peak</extra>",
                  },
                ]
              : []),
          ]}
          layout={{
            ...BASE_PLOT_LAYOUT,
            height: 330,
            margin: { t: 42, r: 20, b: 48, l: 58 },
            legend: { orientation: "h", y: 1.15, x: 0 },
            xaxis: {
              title: isDaily ? "Date (Asia/Kolkata)" : "Time (Asia/Kolkata)",
              gridcolor: "#eaf4ef",
              nticks: 10,
              showspikes: true,
              spikemode: "across",
              spikecolor: "#22c55e",
              spikethickness: 1.2,
              spikedash: "dot",
            },
            yaxis: { title: "Campus Energy (kWh)", gridcolor: "#e2f0e8", rangemode: "tozero" },
          }}
          config={BASE_PLOT_CONFIG}
          useResizeHandler
          style={{ width: "100%", height: "330px" }}
        />
      )}

      {viewMode === "bars" && (
        <Plot
          data={[
            {
              type: "bar",
              x: labels,
              y: observed,
              name: "Simulated Observed (kWh)",
              marker: {
                color: "#4ade80",
                line: { color: "#15803d", width: 0.7 },
              },
              hovertemplate: "%{x}<br>%{y:,.1f} kWh<extra></extra>",
            },
          ]}
          layout={{
            ...BASE_PLOT_LAYOUT,
            height: 330,
            margin: { t: 24, r: 20, b: 48, l: 58 },
            hovermode: "closest",
            xaxis: { title: isDaily ? "Date (Asia/Kolkata)" : "Time (Asia/Kolkata)", gridcolor: "#eaf4ef" },
            yaxis: { title: "Observed Energy (kWh)", gridcolor: "#e2f0e8", rangemode: "tozero" },
          }}
          config={BASE_PLOT_CONFIG}
          useResizeHandler
          style={{ width: "100%", height: "330px" }}
        />
      )}

      {viewMode === "buildings" && (
        <Plot
          data={[
            {
              type: "bar",
              name: "Total Observed Energy (kWh)",
              x: buildings.map((b) => b.building_id),
              y: buildings.map((b) => b.observed_kwh),
              text: buildings.map((b) => `${b.observed_kwh.toLocaleString()} kWh`),
              textposition: "outside",
              cliponaxis: false,
              marker: {
                color: ["#16a34a", "#22c55e", "#0d9488"],
                line: { color: "#133a2b", width: 0.7 },
              },
            },
          ]}
          layout={{
            ...BASE_PLOT_LAYOUT,
            height: 330,
            margin: { t: 32, r: 20, b: 48, l: 58 },
            hovermode: "closest",
            xaxis: { title: "Campus Building" },
            yaxis: { title: "Energy (kWh)", gridcolor: "#e2f0e8", rangemode: "tozero" },
          }}
          config={BASE_PLOT_CONFIG}
          useResizeHandler
          style={{ width: "100%", height: "330px" }}
        />
      )}
    </div>
  );
}
