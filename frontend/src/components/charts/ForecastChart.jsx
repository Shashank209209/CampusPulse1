import React from "react";
import Plot, { BASE_PLOT_CONFIG, BASE_PLOT_LAYOUT } from "./PlotlyPlot";

export default function ForecastChart({
  points = [],
  showWeather = true,
  showBand = true,
  showBaseline = true,
}) {
  if (!points.length) {
    return <p className="card-desc">No forecast series available.</p>;
  }

  const x = points.map((pt) => pt.timestamp.slice(0, 16).replace("T", " "));
  const predicted = points.map((pt) => pt.predicted_kwh);

  const hasBounds = points.some(
    (pt) =>
      pt.lower_bound_kwh !== null &&
      pt.lower_bound_kwh !== undefined &&
      pt.upper_bound_kwh !== null &&
      pt.upper_bound_kwh !== undefined
  );
  const hasBaseline = points.some(
    (pt) => pt.baseline_kwh !== null && pt.baseline_kwh !== undefined
  );
  const hasWeather = points.some(
    (pt) => pt.outdoor_temperature !== null && pt.outdoor_temperature !== undefined
  );

  const traces = [];

  if (showBand && hasBounds) {
    traces.push(
      {
        x,
        y: points.map((pt) => pt.upper_bound_kwh),
        type: "scatter",
        mode: "lines",
        line: { width: 0 },
        showlegend: false,
        hoverinfo: "skip",
      },
      {
        x,
        y: points.map((pt) => pt.lower_bound_kwh),
        type: "scatter",
        mode: "lines",
        fill: "tonexty",
        fillcolor: "rgba(74, 222, 128, 0.24)",
        line: { width: 0 },
        name: "Uncertainty Band",
        hoverinfo: "skip",
      }
    );
  }

  traces.push({
    x,
    y: predicted,
    type: "scatter",
    mode: "lines+markers",
    name: "LightGBM Forecast (kWh)",
    line: { color: "#16a34a", width: 2.8 },
    marker: { size: 4, color: "#15803d" },
    fill: showBand && hasBounds ? "none" : "tozeroy",
    fillcolor: "rgba(34, 197, 94, 0.12)",
    hovertemplate: "%{y:.2f} kWh<extra>LightGBM Forecast</extra>",
  });

  if (showBaseline && hasBaseline) {
    traces.push({
      x,
      y: points.map((pt) => pt.baseline_kwh),
      type: "scatter",
      mode: "lines",
      name: "Naive Baseline (kWh)",
      line: { color: "#64748b", width: 2, dash: "dash" },
      hovertemplate: "%{y:.2f} kWh<extra>Naive Baseline</extra>",
    });
  }

  if (showWeather && hasWeather) {
    traces.push({
      x,
      y: points.map((pt) => pt.outdoor_temperature),
      type: "scatter",
      mode: "lines",
      name: "Outdoor Temp (°C)",
      yaxis: "y2",
      line: { color: "#0284c7", width: 2, dash: "dot" },
      hovertemplate: "%{y:.1f} °C<extra>Outdoor Temp</extra>",
    });
  }

  return (
    <Plot
      data={traces}
      layout={{
        ...BASE_PLOT_LAYOUT,
        height: 390,
        margin: { t: 28, r: showWeather && hasWeather ? 58 : 24, b: 64, l: 58 },
        legend: { orientation: "h", y: 1.13, x: 0 },
        xaxis: {
          title: "Timestamp (Asia/Kolkata)",
          gridcolor: "#e6f2ec",
          tickangle: -18,
          nticks: 10,
          showspikes: true,
          spikemode: "across",
          spikecolor: "#4ade80",
          rangeslider: {
            visible: points.length > 48,
            bgcolor: "#f3faf6",
            bordercolor: "#cfe8da",
          },
        },
        yaxis: {
          title: "Predicted Normal Energy (kWh)",
          gridcolor: "#dcece3",
          rangemode: "tozero",
        },
        ...(showWeather && hasWeather
          ? {
              yaxis2: {
                title: "Outdoor Temp (°C)",
                overlaying: "y",
                side: "right",
                showgrid: false,
              },
            }
          : {}),
      }}
      config={BASE_PLOT_CONFIG}
      useResizeHandler
      style={{ width: "100%", height: "390px" }}
    />
  );
}
