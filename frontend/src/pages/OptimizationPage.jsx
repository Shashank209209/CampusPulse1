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
  const [dayOffset, setDayOffset] = useState(55);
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
        <div className="toolbar" style={{ justifyContent: "space-between", alignItems: "flex-end" }}>
          <div className="toolbar" style={{ gap: "14px", alignItems: "flex-end" }}>
            <label className="control-field">
              <span>Target Room</span>
              <select value={roomId} onChange={(e) => setRoomId(e.target.value)}>
                {rooms.map((r) => (
                  <option key={r.room_id} value={r.room_id}>
                    {r.room_id} ({r.building_id} · {r.room_type})
                  </option>
                ))}
              </select>
            </label>

            <label className="control-field">
              <span>Optimization Objective</span>
              <select value={objective} onChange={(e) => setObjective(e.target.value)}>
                {OBJECTIVES.map((o) => (
                  <option key={o.key} value={o.key}>
                    {o.label}
                  </option>
                ))}
              </select>
            </label>

            <label className="control-field">
              <span>Day Offset (0–60)</span>
              <input
                type="number"
                min="0"
                max="60"
                value={dayOffset}
                onChange={(e) => setDayOffset(Math.max(0, Math.min(60, Number(e.target.value))))}
                style={{ width: "92px" }}
              />
            </label>
          </div>

          <button type="button" className="btn-sih-primary" onClick={runOptimization}>
            <CalendarClock size={15} />
            <span>Run CP-SAT Optimizer</span>
          </button>
        </div>

        <div className="section-divider toolbar" style={{ justifyContent: "space-between" }}>
          <div className="toolbar" style={{ gap: "14px" }}>
            <label className="control-inline" style={{ cursor: "pointer" }}>
              <input
                type="checkbox"
                checked={useCustomComfort}
                onChange={(e) => setUseCustomComfort(e.target.checked)}
              />
              <span>Override Comfort Range (°C)</span>
            </label>

            {useCustomComfort && (
              <div className="toolbar" style={{ gap: "8px" }}>
                <input
                  type="number"
                  step="0.5"
                  min="18"
                  max="25"
                  value={comfortMin}
                  onChange={(e) => setComfortMin(e.target.value)}
                  style={{ width: "74px", height: "32px" }}
                />
                <span className="card-desc">to</span>
                <input
                  type="number"
                  step="0.5"
                  min="23"
                  max="28"
                  value={comfortMax}
                  onChange={(e) => setComfortMax(e.target.value)}
                  style={{ width: "74px", height: "32px" }}
                />
              </div>
            )}

            {objective === "cost_savings" && (
              <label className="control-inline">
                <span>Tariff (₹/kWh):</span>
                <input
                  type="number"
                  step="0.01"
                  min="0"
                  value={tariff}
                  onChange={(e) => setTariff(e.target.value)}
                  style={{ width: "78px", height: "32px" }}
                />
              </label>
            )}

            {objective === "carbon_reduction" && (
              <label className="control-inline">
                <span>Grid Factor (kg/kWh):</span>
                <input
                  type="number"
                  step="0.01"
                  min="0"
                  value={emissionFactor}
                  onChange={(e) => setEmissionFactor(e.target.value)}
                  style={{ width: "78px", height: "32px" }}
                />
              </label>
            )}
          </div>

          <span className="card-desc">
            Uses dataset comfort bounds unless custom override is checked.
          </span>
        </div>
      </div>

      {result && (
        <>
          {result.optimization_status === "infeasible" && (
            <div className="error-banner" role="alert">
              <div style={{ display: "flex", alignItems: "flex-start", gap: "10px", width: "100%" }}>
                <AlertTriangle size={18} style={{ flexShrink: 0, marginTop: "2px" }} />
                <div style={{ flex: 1 }}>
                  <div>
                    <strong>CP-SAT Status: Infeasible for {roomId} (Day Offset {dayOffset}).</strong>{" "}
                    Indoor temperature drops below the comfort minimum (e.g. cool Bengaluru mornings
                    with no heater in the AC-only model), and constraints were kept strict rather than
                    relaxed.
                  </div>
                  <div className="toolbar" style={{ marginTop: "8px" }}>
                    {dayOffset !== 55 && (
                      <button
                        type="button"
                        className="btn btn-sm"
                        onClick={() => setDayOffset(55)}
                      >
                        Try Warm Day (Offset 55)
                      </button>
                    )}
                    <button
                      type="button"
                      className="btn btn-sm"
                      onClick={() => {
                        setComfortMin(20.0);
                        setComfortMax(26.0);
                        setUseCustomComfort(true);
                      }}
                    >
                      Apply 20–26°C Comfort Range
                    </button>
                  </div>
                  {result.message && (
                    <details style={{ marginTop: "6px", fontSize: "0.79rem", cursor: "pointer" }}>
                      <summary>Solver details</summary>
                      <p style={{ margin: "6px 0 0", opacity: 0.92 }}>{result.message}</p>
                    </details>
                  )}
                </div>
              </div>
            </div>
          )}

          <div className="grid-kpi">
            <KpiCard
              label="Solver Status"
              value={result.optimization_status}
              subtitle="OR-Tools CP-SAT verdict"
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
                <p className="card-desc">
                  Click any heatmap slot or use the selector to inspect ON/OFF device states.
                </p>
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
              <span className="badge badge-ok">
                <Sparkles size={13} />
                <span>
                  {(recs?.message || "").includes("DeepSeek")
                    ? "DeepSeek AI Advisor"
                    : "Template Advisor Fallback"}
                </span>
              </span>
            </div>

            <div style={{ display: "flex", flexDirection: "column", gap: "10px" }}>
              {(recs?.recommendations || []).map((rec) => (
                <div key={rec.recommendation_id} className="sub-tile">
                  <div
                    style={{
                      display: "flex",
                      justifyContent: "space-between",
                      alignItems: "center",
                      gap: "8px",
                      flexWrap: "wrap",
                    }}
                  >
                    <strong style={{ color: "#133a2b" }}>Room {rec.room_id || roomId}</strong>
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
                  <p style={{ margin: "6px 0 4px", fontSize: "0.86rem", color: "#133a2b", lineHeight: 1.5 }}>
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
