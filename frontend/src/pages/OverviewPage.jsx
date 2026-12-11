import React, { useCallback, useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Zap, IndianRupee, Leaf, Building2, Activity, ArrowRight } from "lucide-react";
import {
  getCampusOverview,
  getModelMetrics,
  getRooms,
  getSavings,
} from "../api/endpoints";
import KpiCard from "../components/common/KpiCard";
import LoadingSpinner from "../components/common/LoadingSpinner";
import ErrorBanner from "../components/common/ErrorBanner";
import EnergyTrendChart from "../components/charts/EnergyTrendChart";

const PERIODS = [
  { key: "day", label: "Latest Day" },
  { key: "week", label: "7 Days" },
  { key: "month", label: "30 Days" },
];

export default function OverviewPage({ onSourceChange }) {
  const navigate = useNavigate();
  const [period, setPeriod] = useState("week");
  const [overview, setOverview] = useState(null);
  const [rooms, setRooms] = useState([]);
  const [savings, setSavings] = useState(null);
  const [metrics, setMetrics] = useState(null);
  const [warning, setWarning] = useState(null);
  const [error, setError] = useState(null);
  const [loading, setLoading] = useState(true);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [ovRes, rmRes, savRes, metRes] = await Promise.all([
        getCampusOverview(),
        getRooms(),
        getSavings({ period }),
        getModelMetrics(),
      ]);
      setOverview(ovRes.data);
      setRooms(rmRes.data?.rooms || []);
      setSavings(savRes.data);
      setMetrics(metRes.data);
      setWarning(ovRes.warning || savRes.warning || metRes.warning);
      onSourceChange?.(ovRes.source);
    } catch (err) {
      setError(err.message || "Failed to load campus overview.");
    } finally {
      setLoading(false);
    }
  }, [period, onSourceChange]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const buildings = useMemo(() => {
    const map = new Map();
    rooms.forEach((r) => {
      const id = r.building_id || "Unknown";
      const cur = map.get(id) || { building_id: id, rooms_count: 0, observed_kwh: 0 };
      cur.rooms_count += 1;
      if (typeof r.energy_consumption_kwh === "number") {
        cur.observed_kwh += r.energy_consumption_kwh;
      }
      map.set(id, cur);
    });
    return Array.from(map.values())
      .map((b) => ({ ...b, observed_kwh: Number(b.observed_kwh.toFixed(2)) }))
      .sort((a, b) => a.building_id.localeCompare(b.building_id));
  }, [rooms]);

  if (loading && !overview) {
    return <LoadingSpinner label="Loading campus overview & model metrics (cold load may take ~15s)..." />;
  }

  const anomMetrics = metrics?.anomaly_detection_metrics || {};

  return (
    <>
      <ErrorBanner message={error} onRetry={loadData} />
      {!error && warning && <ErrorBanner message={warning} variant="warn" onRetry={loadData} />}

      <div className="toolbar" style={{ justifyContent: "space-between" }}>
        <div className="btn-group" role="group" aria-label="Savings Period">
          {PERIODS.map((p) => (
            <button
              key={p.key}
              type="button"
              className={period === p.key ? "active" : ""}
              onClick={() => setPeriod(p.key)}
            >
              {p.label}
            </button>
          ))}
        </div>
        <div className="toolbar">
          <span className="card-desc">{overview?.message}</span>
          <button
            type="button"
            className="btn-sih-pill"
            style={{ padding: "7px 14px", fontSize: "0.8rem" }}
            onClick={() => navigate("/anomalies")}
          >
            <span>Inspect Anomalies</span>
            <ArrowRight size={14} />
          </button>
        </div>
      </div>

      <div className="grid-kpi">
        <KpiCard
          label="Period Observed Energy"
          value={
            overview?.total_energy_consumption_kwh !== null &&
            overview?.total_energy_consumption_kwh !== undefined
              ? `${Number(overview.total_energy_consumption_kwh).toLocaleString()} kWh`
              : "—"
          }
          subtitle="Latest source period total"
          icon={Zap}
          tone="blue"
        />
        <KpiCard
          label="Campus Topology"
          value={`${overview?.total_rooms ?? rooms.length} Rooms`}
          subtitle={`Across ${overview?.total_buildings ?? buildings.length} buildings`}
          icon={Building2}
          tone="teal"
        />
        <KpiCard
          label={`Avoidable Energy (${period})`}
          value={
            savings?.energy_saved_kwh !== null && savings?.energy_saved_kwh !== undefined
              ? `${Number(savings.energy_saved_kwh).toLocaleString()} kWh`
              : "Unavailable"
          }
          subtitle={
            savings?.savings_percentage !== null && savings?.savings_percentage !== undefined
              ? `${savings.savings_percentage}% of period baseline`
              : "Coverage check"
          }
          icon={Activity}
          tone="amber"
        />
        <KpiCard
          label="Money Saved"
          value={
            savings?.money_saved !== null && savings?.money_saved !== undefined
              ? `₹${Number(savings.money_saved).toLocaleString()}`
              : "Unconfigured Tariff"
          }
          subtitle={
            savings?.money_saved === null
              ? "Set ELECTRICITY_TARIFF_INR_PER_KWH in backend/.env"
              : "Estimated INR savings"
          }
          icon={IndianRupee}
          tone="teal"
        />
        <KpiCard
          label="CO₂ Avoided"
          value={
            savings?.co2_avoided_kg !== null && savings?.co2_avoided_kg !== undefined
              ? `${Number(savings.co2_avoided_kg).toLocaleString()} kg`
              : "Unconfigured Factor"
          }
          subtitle={
            savings?.co2_avoided_kg === null
              ? "Set GRID_EMISSION_FACTOR_KG_PER_KWH in backend/.env"
              : "Estimated emission reduction"
          }
          icon={Leaf}
          tone="green"
        />
      </div>

      <div className="card">
        <div className="card-header">
          <div>
            <h2 className="card-title">Campus Energy Analytics (Interactive Graph)</h2>
            <p className="card-desc">
              Switch between daily energy trend, period bar chart, or building breakdown.
            </p>
          </div>
          <button
            type="button"
            className="btn-sih-navy"
            style={{ padding: "7px 15px", fontSize: "0.8rem" }}
            onClick={() => navigate("/forecast")}
          >
            <span>Open LightGBM Forecast</span>
            <ArrowRight size={14} />
          </button>
        </div>
        <EnergyTrendChart trend={overview?.trend || []} buildings={buildings} />
      </div>

      <div className="grid-2">
        <div className="card">
          <div className="card-header">
            <div>
              <h2 className="card-title">Building Totals ({rooms.length} Rooms)</h2>
              <p className="card-desc">Aggregated from live /api/rooms responses</p>
            </div>
            <button
              type="button"
              className="btn-sih-pill"
              style={{ padding: "6px 14px", fontSize: "0.78rem" }}
              onClick={() => navigate("/rooms")}
            >
              <span>Room Monitor</span>
              <ArrowRight size={13} />
            </button>
          </div>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Building ID</th>
                  <th>Rooms</th>
                  <th>Latest Period Observed (kWh)</th>
                </tr>
              </thead>
              <tbody>
                {buildings.map((b) => (
                  <tr key={b.building_id}>
                    <td className="mono">
                      <strong>{b.building_id}</strong>
                    </td>
                    <td>{b.rooms_count}</td>
                    <td>{b.observed_kwh.toLocaleString()} kWh</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        <div className="card">
          <div className="card-header">
            <div>
              <h2 className="card-title">Model Evaluation Metrics</h2>
              <p className="card-desc">
                Model: <strong>{metrics?.model_name || "LightGBM"}</strong>
              </p>
            </div>
          </div>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Metric</th>
                  <th>Forecasting (LightGBM)</th>
                  <th>Anomaly Detection (IF)</th>
                </tr>
              </thead>
              <tbody>
                <tr>
                  <td>
                    <strong>MAE / Precision</strong>
                  </td>
                  <td>{metrics?.mae !== null && metrics?.mae !== undefined ? `${metrics.mae.toFixed(4)} kWh` : "—"}</td>
                  <td>{anomMetrics.precision !== undefined ? anomMetrics.precision.toFixed(3) : "—"}</td>
                </tr>
                <tr>
                  <td>
                    <strong>RMSE / Recall</strong>
                  </td>
                  <td>{metrics?.rmse !== null && metrics?.rmse !== undefined ? `${metrics.rmse.toFixed(4)} kWh` : "—"}</td>
                  <td>{anomMetrics.recall !== undefined ? anomMetrics.recall.toFixed(3) : "—"}</td>
                </tr>
                <tr>
                  <td>
                    <strong>WAPE / F1 Score</strong>
                  </td>
                  <td>{metrics?.wape !== null && metrics?.wape !== undefined ? `${metrics.wape.toFixed(2)}%` : "—"}</td>
                  <td>{anomMetrics.f1_score !== undefined ? anomMetrics.f1_score.toFixed(3) : "—"}</td>
                </tr>
                <tr>
                  <td>
                    <strong>R² / False Positive Rate</strong>
                  </td>
                  <td>{metrics?.r2 !== null && metrics?.r2 !== undefined ? metrics.r2.toFixed(4) : "—"}</td>
                  <td>{anomMetrics.false_positive_rate !== undefined ? anomMetrics.false_positive_rate.toFixed(3) : "—"}</td>
                </tr>
              </tbody>
            </table>
          </div>
          <p className="card-desc" style={{ marginTop: "12px" }}>
            {metrics?.baseline_metrics?.previous_week && (
              <>
                <strong>Baselines vs. LightGBM:</strong>{" "}
                Prev-Week MAE{" "}
                <span className="mono">
                  {metrics.baseline_metrics.previous_week.mae?.toFixed(4)} kWh
                </span>{" "}
                (R² {metrics.baseline_metrics.previous_week.r2?.toFixed(3)})
                {metrics.baseline_metrics.training_mean && (
                  <>
                    {" · "}Mean MAE{" "}
                    <span className="mono">
                      {metrics.baseline_metrics.training_mean.mae?.toFixed(4)} kWh
                    </span>
                  </>
                )}
                {metrics.prediction_interval_halfwidth_kwh !== null &&
                  metrics.prediction_interval_halfwidth_kwh !== undefined && (
                    <>
                      {" · "}
                      {Math.round((metrics.prediction_interval_level || 0.9) * 100)}% Room Interval{" "}
                      <span className="mono">
                        ±{metrics.prediction_interval_halfwidth_kwh} kWh
                      </span>
                    </>
                  )}
                <br />
              </>
            )}
            {metrics?.message}{" "}
            <strong>ASHRAE Disclosure:</strong> External ASHRAE GEPIII validation was not
            performed; dataset spans two non-overlapping simulated periods (2025 &amp; 2026).
          </p>
        </div>
      </div>
    </>
  );
}
