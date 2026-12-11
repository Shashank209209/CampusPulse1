import Plotly from "plotly.js-dist-min";
import factoryModule from "react-plotly.js/factory";

const createPlotlyComponent =
  typeof factoryModule === "function" ? factoryModule : factoryModule.default;

const Plot = createPlotlyComponent(Plotly);

export const BASE_PLOT_LAYOUT = {
  autosize: true,
  paper_bgcolor: "rgba(0,0,0,0)",
  plot_bgcolor: "rgba(248, 253, 250, 0.7)",
  font: {
    family: "Inter, system-ui, sans-serif",
    size: 12,
    color: "#122b21",
  },
  margin: { t: 28, r: 24, b: 48, l: 58 },
  hovermode: "x unified",
  hoverlabel: {
    bgcolor: "#ffffff",
    bordercolor: "#4ade80",
    font: { family: "Inter, system-ui, sans-serif", size: 12, color: "#133a2b" },
  },
};

export const BASE_PLOT_CONFIG = {
  responsive: true,
  displaylogo: false,
  modeBarButtonsToRemove: ["lasso2d", "select2d", "autoScale2d"],
};

export default Plot;
