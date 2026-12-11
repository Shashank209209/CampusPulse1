import React, { useCallback, useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import {
  AlertTriangle,
  CalendarClock,
  CheckCircle2,
  Sparkles,
  Zap,
} from "lucide-react";
import { getRecommendations, getRooms, postOptimize } from "../api/endpoints";
import KpiCard from "../components/common/KpiCard";
import LoadingSpinner from "../components/common/LoadingSpinner";
import ErrorBanner from "../components/common/ErrorBanner";
import ScheduleComparisonChart from "../components/charts/ScheduleComparisonChart";

const OBJECTIVES = [
  { key: "energy_savings", label: "Minimize Energy (kWh)" },
  { key: "cost_savings", label: "Minimize Cost (₹)" },
  { key: "carbon_reduction", label: "Minimize Carbon (CO₂)" },
];

export default function OptimizationPage({ onSourceChange }) {
  const [searchParams] = useSearchParams();
  const initialRoom = searchParams.get("room") || "";

  const [rooms, setRooms] = useState([]);
  const [roomId, setRoomId] = useState(initialRoom);
  const [objective, setObjective] = useState("energy_savings");
  const [dayOffset, setDayOffset] = useState(0);
  const [useCustomComfort, setUseCustomComfort] = useState(false);
  const [comfortMin, setComfortMin] = useState(21.0);
  const [comfortMax, setComfortMax] = useState(26.0);
  const [tariff, setTariff] = useState("");
  const [emissionFactor, setEmissionFactor] = useState("");

  const [result, setResult] = useState(null);
  const [recs, setRecs] = useState(null);
  const [warning, setWarning] = useState(null);
  const [error, setError] = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    getRooms()
      .then((res) => {
        const list = res.data?.rooms || [];
        setRooms(list);
        if (!roomId && list.length) {
          setRoomId(list[0].room_id);
        }
      })
      .catch(() => {});
  }, [roomId]);

  const runOptimization = useCallback(async () => {
    if (!roomId) return;
    setLoading(true);
    setError(null);
    try {
      const constraints = {
        day_offset: Number(dayOffset),
        max_runtime_seconds: 5.0,
      };
      if (useCustomComfort) {
        constraints.comfort_min_c = Number(comfortMin);
        constraints.comfort_max_c = Number(comfortMax);
      }
      if (objective === "cost_savings" && tariff !== "") {
        constraints.tariff_inr_per_kwh = Number(tariff);
      }
      if (objective === "carbon_reduction" && emissionFactor !== "") {
        constraints.emission_factor_kg_per_kwh = Number(emissionFactor);
      }

      const [optRes, recRes] = await Promise.all([
        postOptimize({
          room_ids: [roomId],
          objective,
          constraints,
        }),
        getRecommendations({ room_id: roomId }),
      ]);
      setResult(optRes.data);
      setRecs(recRes.data);
      setWarning(optRes.warning || recRes.warning);
      onSourceChange?.(optRes.source);
    } catch (err) {
      setError(err.message || "Failed to compute optimized schedule.");
    } finally {
      setLoading(false);
    }
  }, [
    roomId,
    objective,
    dayOffset,
    useCustomComfort,
    comfortMin,
    comfortMax,
    tariff,
    emissionFactor,
    onSourceChange,
  ]);

  useEffect(() => {
    if (roomId) runOptimization();
  }, [roomId, runOptimization]);

  if (loading && !result) {
    return <LoadingSpinner label="Running OR-Tools CP-SAT schedule optimizer..." />;
  }

  const statusTone =
    result?.optimization_status === "completed"
      ? "green"
      : result?.optimization_status === "infeasible"
        ? "red"
        : "amber";

  return (
    <>
      <ErrorBanner message={error} onRetry={runOptimization} />
      {!error && warning && (
        <ErrorBanner message={warning} variant="warn" onRetry={runOptimization} />
      )}

      <div className="card">
        <div className="toolbar" style={{ justifyContent: "space-between", marginBottom: "10px" }}>
          <div className="toolbar">
            <label>
              <span className="card-desc" style={{ marginRight: "6px" }}>Room:</span>
              <select value={roomId} onChange={(e) => setRoomId(e.target.value)}>
                {rooms.map((r) => (
                  <option key={r.room_id} value={r.room_id}>
                    {r.room_id} ({r.building_id} · {r.room_type})
                  </option>
                ))}
              </select>
            </label>

            <label>
              <span className="card-desc" style={{ marginRight: "6px" }}>Objective:</span>
              <select value={objective} onChange={(e) => setObjective(e.target.value)}>
                {OBJECTIVES.map((o) => (
                  <option key={o.key} value={o.key}>
                    {o.label}
                  </option>
                ))}
              </select>
            </label>

            <label>
              <span className="card-desc" style={{ marginRight: "6px" }}>Day Offset (0–60):</span>
              <input
                type="number"
                min="0"
                max="60"
                value={dayOffset}
                onChange={(e) => setDayOffset(Math.max(0, Math.min(60, Number(e.target.value))))}
                style={{ width: "76px" }}
              />
            </label>
          </div>

          <button type="button" className="btn-sih-primary" onClick={runOptimization}>
            <CalendarClock size={16} />
            <span>Run CP-SAT Optimizer</span>
          </button>
        </div>

        <div className="chart-subbar" style={{ marginBottom: 0, fontSize: "0.82rem" }}>
          <div className="toolbar">
            <label style={{ display: "flex", alignItems: "center", gap: "6px", cursor: "pointer" }}>
              <input
                type="checkbox"
                checked={useCustomComfort}
                onChange={(e) => setUseCustomComfort(e.target.checked)}
              />
              <span>Override Dataset Comfort Pair (°C):</span>
            </label>

            {useCustomComfort && (
              <>
                <input
                  type="number"
                  step="0.5"
                  min="18"
                  max="25"
                  value={comfortMin}
                  onChange={(e) => setComfortMin(e.target.value)}
                  style={{ width: "74px", padding: "5px 9px" }}
                />
                <span>to</span>
                <input
                  type="number"
                  step="0.5"
                  min="23"
                  max="28"
                  value={comfortMax}
                  onChange={(e) => setComfortMax(e.target.value)}
                  style={{ width: "74px", padding: "5px 9px" }}
                />
              </>
            )}

            {objective === "cost_savings" && (
              <label style={{ display: "flex", alignItems: "center", gap: "6px" }}>
                <span>Tariff (₹/kWh):</span>
                <input
                  type="number"
                  step="0.01"
                  min="0"
                  value={tariff}
                  onChange={(e) => setTariff(e.target.value)}
                  style={{ width: "76px", padding: "5px 9px" }}
                />
              </label>
            )}

            {objective === "carbon_reduction" && (
              <label style={{ display: "flex", alignItems: "center", gap: "6px" }}>
                <span>Grid Factor (kg/kWh):</span>
                <input
                  type="number"
                  step="0.01"
                  min="0"
                  value={emissionFactor}
                  onChange={(e) => setEmissionFactor(e.target.value)}
                  style={{ width: "76px", padding: "5px 9px" }}
                />
              </label>
            )}
          </div>
          <span className="card-desc">
            Uses dataset comfort bounds when override is unchecked.
          </span>
        </div>
      </div>

      {result && (
        <>
          {result.optimization_status === "infeasible" && (
            <div className="error-banner" role="alert">
              <div style={{ display: "flex", alignItems: "center", gap: "8px" }}>
                <AlertTriangle size={18} />
                <span>
                  <strong>CP-SAT Status: Infeasible.</strong> {result.message}
                </span>
              </div>
            </div>
          )}

          <div className="grid-kpi">
            <KpiCard
              label="Solver Status"
              value={result.optimization_status}
              subtitle="OR-Tools CP-SAT result"
              icon={CheckCircle2}
              tone={statusTone}
            />
            <KpiCard
              label="Baseline Energy"
              value={
                result.baseline_energy_kwh !== null && result.baseline_energy_kwh !== undefined
                  ? `${result.baseline_energy_kwh.toFixed(2)} kWh`
                  : "Unavailable"
              }
              subtitle={`Room ${roomId} (day offset ${dayOffset})`}
              icon={Zap}
              tone="blue"
            />
            <KpiCard
              label="Optimized Energy"
              value={
                result.optimized_energy_kwh !== null && result.optimized_energy_kwh !== undefined
                  ? `${result.optimized_energy_kwh.toFixed(2)} kWh`
                  : "Infeasible / Null"
              }
              subtitle="Protects class-essential loads"
              icon={CalendarClock}
              tone="teal"
            />
            <KpiCard
              label="Modeled Savings"
              value={
                result.energy_saved_kwh !== null && result.energy_saved_kwh !== undefined
                  ? `${result.energy_saved_kwh.toFixed(2)} kWh`
                  : "—"
              }
              subtitle={
                result.savings_percentage !== null && result.savings_percentage !== undefined
                  ? `${result.savings_percentage}% reduction`
                  : "Requires completed schedule"
              }
              icon={Sparkles}
              tone="green"
            />
          </div>

          <div className="card">
            <div className="card-header">
              <div>
                <h2 className="card-title">
                  Recommended 30-Minute Equipment Schedules ({roomId})
                </h2>
                <p className="card-desc">{result.message}</p>
              </div>
            </div>
            <ScheduleComparisonChart schedules={result.recommended_schedules || []} />
          </div>

          <div className="card">
            <div className="card-header">
              <div>
                <h2 className="card-title">Advisory Recommendations ({roomId})</h2>
                <p className="card-desc">{recs?.message}</p>
              </div>
              <span className="badge badge-ok" style={{ display: "inline-flex", alignItems: "center", gap: "6px" }}>
                <Sparkles size={14} />
                <span>
                  {(recs?.message || "").includes("DeepSeek")
                    ? "DeepSeek AI Advisor"
                    : "Template Advisor Fallback"}
                </span>
              </span>
            </div>

            <div style={{ display: "flex", flexDirection: "column", gap: "12px" }}>
              {(recs?.recommendations || []).map((rec) => (
                <div
                  key={rec.recommendation_id}
                  style={{
                    padding: "14px 16px",
                    borderRadius: "12px",
                    background: "#f3faf6",
                    border: "1px solid #cfe8da",
                  }}
                >
                  <div
                    style={{
                      display: "flex",
                      justifyContent: "space-between",
                      alignItems: "center",
                      gap: "8px",
                      flexWrap: "wrap",
                    }}
                  >
                    <strong>Room {rec.room_id || roomId}</strong>
                    {rec.estimated_impact?.energy_saved_kwh !== null &&
                      rec.estimated_impact?.energy_saved_kwh !== undefined && (
                        <span className="badge badge-ok">
                          Est. {rec.estimated_impact.energy_saved_kwh.toFixed(2)} kWh
                          {rec.estimated_impact.savings_percentage !== null &&
                          rec.estimated_impact.savings_percentage !== undefined
                            ? ` (${rec.estimated_impact.savings_percentage}%)`
                            : ""}
                        </span>
                      )}
                  </div>
                  <p style={{ margin: "6px 0 4px", fontSize: "0.88rem", color: "#133a2b" }}>
                    {rec.recommendation_text}
                  </p>
                  {rec.reason && <p className="card-desc">{rec.reason}</p>}
                </div>
              ))}
              {recs && !recs.recommendations?.length && (
                <p className="card-desc" role="status">
                  {recs.message || "No recommendations are available for this room."}
                </p>
              )}
            </div>
          </div>
        </>
      )}
    </>
  );
}
