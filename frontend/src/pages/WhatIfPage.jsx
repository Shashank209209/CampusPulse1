import React, { useCallback, useEffect, useState } from "react";
import { IndianRupee, Leaf, Pin, RotateCcw, SlidersHorizontal, Zap } from "lucide-react";
import { getRooms, getSavings, postSimulate } from "../api/endpoints";
import KpiCard from "../components/common/KpiCard";
import LoadingSpinner from "../components/common/LoadingSpinner";
import ErrorBanner from "../components/common/ErrorBanner";
import Plot, { BASE_PLOT_CONFIG, BASE_PLOT_LAYOUT } from "../components/charts/PlotlyPlot";

const PRESETS = [
  {
    id: "off-unoccupied",
    label: "Off When Unoccupied",
    values: {
      occupancyMult: 1.0,
      tempOffset: 0.0,
      acMode: "off_when_unoccupied",
      eqMode: "occupied_only",
      useOperatingHours: false,
      operatingHours: 8,
    },
  },
  {
    id: "class-only",
    label: "Strict Class-Only HVAC",
    values: {
      occupancyMult: 0.9,
      tempOffset: 0.0,
      acMode: "class_only",
      eqMode: "occupied_only",
      useOperatingHours: false,
      operatingHours: 8,
    },
  },
  {
    id: "heatwave",
    label: "Summer Heatwave (+3°C)",
    values: {
      occupancyMult: 1.0,
      tempOffset: 3.0,
      acMode: "off_when_unoccupied",
      eqMode: "baseline",
      useOperatingHours: false,
      operatingHours: 10,
    },
  },
  {
    id: "exam",
    label: "Exam Week (60% Occ · 6h)",
    values: {
      occupancyMult: 0.6,
      tempOffset: 0.0,
      acMode: "class_only",
      eqMode: "occupied_only",
      useOperatingHours: true,
      operatingHours: 6,
    },
  },
];

export default function WhatIfPage({ onSourceChange }) {
  const [rooms, setRooms] = useState([]);
  const [roomId, setRoomId] = useState("ALL");
  const [dayOffset, setDayOffset] = useState(0);
  const [activePreset, setActivePreset] = useState("off-unoccupied");

  const [occupancyMult, setOccupancyMult] = useState(1.0);
  const [tempOffset, setTempOffset] = useState(0.0);
  const [acMode, setAcMode] = useState("off_when_unoccupied");
  const [eqMode, setEqMode] = useState("occupied_only");
  const [useOperatingHours, setUseOperatingHours] = useState(false);
  const [operatingHours, setOperatingHours] = useState(8);

  const [includeFactors, setIncludeFactors] = useState(false);
  const [tariff, setTariff] = useState("");
  const [emissionFactor, setEmissionFactor] = useState("");

  const [pinnedBaseline, setPinnedBaseline] = useState(null);
  const [simResult, setSimResult] = useState(null);
  const [savings, setSavings] = useState(null);
  const [warning, setWarning] = useState(null);
  const [error, setError] = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    getRooms()
      .then((res) => setRooms(res.data?.rooms || []))
      .catch(() => {});
  }, []);

  const applyPreset = (preset) => {
    setActivePreset(preset.id);
    const v = preset.values;
    setOccupancyMult(v.occupancyMult);
    setTempOffset(v.tempOffset);
    setAcMode(v.acMode);
    setEqMode(v.eqMode);
    setUseOperatingHours(v.useOperatingHours);
    setOperatingHours(v.operatingHours);
  };

  const runSimulation = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const parameters = {
        day_offset: Number(dayOffset),
        occupancy_multiplier: Number(occupancyMult),
        outdoor_temp_offset_c: Number(tempOffset),
        ac_scheduling: acMode,
        equipment_scheduling: eqMode,
      };
      if (roomId !== "ALL") parameters.room_id = roomId;
      if (useOperatingHours) parameters.operating_hours = Number(operatingHours);
      if (includeFactors) {
        if (tariff !== "") parameters.tariff_inr_per_kwh = Number(tariff);
        if (emissionFactor !== "") parameters.emission_factor_kg_per_kwh = Number(emissionFactor);
      }

      const simRes = await postSimulate({
        scenario_name: activePreset || "what-if-custom",
        parameters,
      });
      setSimResult(simRes.data);
      setWarning(simRes.warning);
      onSourceChange?.(simRes.source);

      if (simRes.source === "live") {
        const savRes = await getSavings({ period: "latest_scenario" });
        setSavings(savRes.data);
      } else {
        const saved = simRes.data?.energy_saved_kwh ?? 0;
        setSavings({
          energy_saved_kwh: saved,
          money_saved:
            includeFactors && tariff !== ""
              ? Number((saved * Number(tariff)).toFixed(2))
              : null,
          co2_avoided_kg:
            includeFactors && emissionFactor !== ""
              ? Number((saved * Number(emissionFactor)).toFixed(2))
              : null,
          savings_percentage: simRes.data?.savings_percentage,
        });
      }
    } catch (err) {
      setError(err.message || "Failed to run what-if simulation.");
    } finally {
      setLoading(false);
    }
  }, [
    roomId,
    dayOffset,
    activePreset,
    occupancyMult,
    tempOffset,
    acMode,
    eqMode,
    useOperatingHours,
    operatingHours,
    includeFactors,
    tariff,
    emissionFactor,
    onSourceChange,
  ]);

  useEffect(() => {
    const timer = setTimeout(runSimulation, 150);
    return () => clearTimeout(timer);
  }, [runSimulation]);

  const deltaVsPinned =
    pinnedBaseline && simResult && simResult.energy_saved_kwh !== null
      ? Number((simResult.energy_saved_kwh - (pinnedBaseline.energy_saved_kwh ?? 0)).toFixed(2))
      : null;

  return (
    <>
      <ErrorBanner message={error} onRetry={runSimulation} />
      {!error && warning && (
        <ErrorBanner message={warning} variant="warn" onRetry={runSimulation} />
      )}

      <div className="card">
        <div className="toolbar" style={{ justifyContent: "space-between" }}>
          <div className="toolbar">
            <span style={{ fontWeight: 700, fontSize: "0.86rem", color: "#133a2b" }}>
              Scenario Presets:
            </span>
            {PRESETS.map((preset) => (
              <button
                key={preset.id}
                type="button"
                className={`btn-filter-pill ${activePreset === preset.id ? "active" : ""}`}
                onClick={() => applyPreset(preset)}
              >
                {preset.label}
              </button>
            ))}
          </div>

          <div className="toolbar">
            {simResult && (
              <button
                type="button"
                className="btn-sih-navy"
                style={{ padding: "7px 14px", fontSize: "0.8rem" }}
                onClick={() => setPinnedBaseline(simResult)}
              >
                <Pin size={14} />
                <span>{pinnedBaseline ? "Update Pinned" : "Pin for Comparison"}</span>
              </button>
            )}
            <button
              type="button"
              className="btn-sih-pill"
              style={{ padding: "7px 14px", fontSize: "0.8rem" }}
              onClick={() => {
                setRoomId("ALL");
                setDayOffset(0);
                applyPreset(PRESETS[0]);
                setPinnedBaseline(null);
              }}
            >
              <RotateCcw size={14} />
              <span>Reset</span>
            </button>
          </div>
        </div>
      </div>

      <div className="grid-2">
        <div className="card">
          <div className="card-header">
            <div>
              <h2 className="card-title">Dataset-Backed What-If Parameters</h2>
              <p className="card-desc">
                Calls POST /api/simulate using actual dataset equipment watts, runtimes & thermal
                parameters.
              </p>
            </div>
            <SlidersHorizontal size={18} color="#16a34a" />
          </div>

          <div className="toolbar" style={{ marginBottom: "12px" }}>
            <label>
              <span className="card-desc" style={{ marginRight: "6px" }}>Scope:</span>
              <select value={roomId} onChange={(e) => setRoomId(e.target.value)}>
                <option value="ALL">Entire Campus (All Rooms)</option>
                {rooms.map((r) => (
                  <option key={r.room_id} value={r.room_id}>
                    {r.room_id} ({r.building_id})
                  </option>
                ))}
              </select>
            </label>

            <label>
              <span className="card-desc" style={{ marginRight: "6px" }}>Day Offset:</span>
              <input
                type="number"
                min="0"
                max="60"
                value={dayOffset}
                onChange={(e) => setDayOffset(Math.max(0, Math.min(60, Number(e.target.value))))}
                style={{ width: "74px" }}
              />
            </label>
          </div>

          <div className="slider-row">
            <div className="slider-label">
              <span>AC Scheduling Policy</span>
              <span className="badge badge-ok mono">{acMode}</span>
            </div>
            <div className="btn-group">
              {["baseline", "off_when_unoccupied", "class_only", "always_on"].map((m) => (
                <button
                  key={m}
                  type="button"
                  className={acMode === m ? "active" : ""}
                  onClick={() => {
                    setActivePreset("custom");
                    setAcMode(m);
                  }}
                >
                  {m.replaceAll("_", " ")}
                </button>
              ))}
            </div>
          </div>

          <div className="slider-row">
            <div className="slider-label">
              <span>Equipment Scheduling Policy</span>
              <span className="badge badge-ok mono">{eqMode}</span>
            </div>
            <div className="btn-group">
              {["baseline", "occupied_only", "all_on"].map((m) => (
                <button
                  key={m}
                  type="button"
                  className={eqMode === m ? "active" : ""}
                  onClick={() => {
                    setActivePreset("custom");
                    setEqMode(m);
                  }}
                >
                  {m.replaceAll("_", " ")}
                </button>
              ))}
            </div>
          </div>

          <div className="slider-row">
            <div className="slider-label">
              <span>Occupancy Multiplier</span>
              <span className="badge badge-ok mono">{Math.round(occupancyMult * 100)}%</span>
            </div>
            <input
              type="range"
              min="0.5"
              max="1.2"
              step="0.05"
              value={occupancyMult}
              onChange={(e) => {
                setActivePreset("custom");
                setOccupancyMult(Number(e.target.value));
              }}
            />
          </div>

          <div className="slider-row">
            <div className="slider-label">
              <span>Outdoor Temperature Offset</span>
              <span className="badge badge-low mono">
                {tempOffset >= 0 ? `+${tempOffset}` : tempOffset}°C
              </span>
            </div>
            <input
              type="range"
              min="-2"
              max="4"
              step="0.5"
              value={tempOffset}
              onChange={(e) => {
                setActivePreset("custom");
                setTempOffset(Number(e.target.value));
              }}
            />
          </div>

          <div className="slider-row">
            <div className="slider-label">
              <label style={{ display: "flex", alignItems: "center", gap: "8px", cursor: "pointer" }}>
                <input
                  type="checkbox"
                  checked={useOperatingHours}
                  onChange={(e) => setUseOperatingHours(e.target.checked)}
                />
                <span>Limit Operating Hours (0–24h)</span>
              </label>
              <span className="badge badge-ok mono">
                {useOperatingHours ? `${operatingHours}h` : "Dataset Schedule"}
              </span>
            </div>
            {useOperatingHours && (
              <input
                type="range"
                min="0"
                max="24"
                step="1"
                value={operatingHours}
                onChange={(e) => setOperatingHours(Number(e.target.value))}
              />
            )}
          </div>

          <div className="slider-row" style={{ marginBottom: 0 }}>
            <div className="slider-label">
              <label style={{ display: "flex", alignItems: "center", gap: "8px", cursor: "pointer" }}>
                <input
                  type="checkbox"
                  checked={includeFactors}
                  onChange={(e) => setIncludeFactors(e.target.checked)}
                />
                <span>Apply Scenario Tariff & Grid Factor</span>
              </label>
              <span className="mono" style={{ fontSize: "0.78rem" }}>
                {includeFactors
                  ? `${tariff === "" ? "No tariff override" : `₹${tariff}/kWh`} · ${
                      emissionFactor === "" ? "No grid factor override" : `${emissionFactor} kg CO₂/kWh`
                    }`
                  : "Use backend configuration; otherwise null"}
              </span>
            </div>
            {includeFactors && (
              <div className="grid-2" style={{ gap: "10px", marginTop: "6px" }}>
                <label style={{ fontSize: "0.78rem" }}>
                  Tariff (₹/kWh):
                  <input
                    type="number"
                    step="0.01"
                    min="0"
                    value={tariff}
                    onChange={(e) => setTariff(e.target.value)}
                    style={{ width: "100%", marginTop: "4px" }}
                  />
                </label>
                <label style={{ fontSize: "0.78rem" }}>
                  Grid CO₂ (kg/kWh):
                  <input
                    type="number"
                    step="0.01"
                    min="0"
                    value={emissionFactor}
                    onChange={(e) => setEmissionFactor(e.target.value)}
                    style={{ width: "100%", marginTop: "4px" }}
                  />
                </label>
              </div>
            )}
          </div>
        </div>

        <div style={{ display: "flex", flexDirection: "column", gap: "16px" }}>
          {deltaVsPinned !== null && (
            <div
              style={{
                padding: "12px 16px",
                borderRadius: "12px",
                background: "#eaf7f0",
                border: "1px solid #4ade80",
                fontSize: "0.85rem",
                display: "flex",
                justifyContent: "space-between",
                flexWrap: "wrap",
                gap: "8px",
              }}
            >
              <span>
                <strong>Pinned Baseline Saved:</strong>{" "}
                {pinnedBaseline.energy_saved_kwh ?? 0} kWh/day
              </span>
              <span>
                <strong>Delta vs Pinned:</strong>{" "}
                <span className="badge badge-ok">
                  {deltaVsPinned >= 0 ? `+${deltaVsPinned}` : deltaVsPinned} kWh/day
                </span>
              </span>
            </div>
          )}

          {loading && !simResult ? (
            <LoadingSpinner label="Simulating what-if scenario..." />
          ) : (
            simResult && (
              <>
                <div className="grid-2">
                  <KpiCard
                    label={
                      (simResult.energy_saved_kwh ?? 0) >= 0
                        ? "Modeled Daily Savings"
                        : "Modeled Load Increase"
                    }
                    value={
                      simResult.energy_saved_kwh !== null &&
                      simResult.energy_saved_kwh !== undefined
                        ? simResult.energy_saved_kwh >= 0
                          ? `${simResult.energy_saved_kwh.toLocaleString()} kWh`
                          : `+${Math.abs(simResult.energy_saved_kwh).toLocaleString()} kWh`
                        : "Unavailable"
                    }
                    subtitle={`Baseline ${simResult.baseline_energy_kwh?.toFixed(2) ?? "—"} → ${
                      simResult.simulated_energy_kwh?.toFixed(2) ?? "—"
                    } kWh`}
                    icon={Zap}
                    tone={(simResult.energy_saved_kwh ?? 0) >= 0 ? "teal" : "amber"}
                  />
                  <KpiCard
                    label="Energy Change vs Baseline"
                    value={
                      simResult.savings_percentage !== null &&
                      simResult.savings_percentage !== undefined
                        ? simResult.savings_percentage >= 0
                          ? `-${simResult.savings_percentage}%`
                          : `+${Math.abs(simResult.savings_percentage)}%`
                        : "—"
                    }
                    subtitle={`Scenario ID: ${simResult.scenario_id || "—"}`}
                    icon={SlidersHorizontal}
                    tone="blue"
                  />
                  <KpiCard
                    label="Estimated Money Saved"
                    value={
                      savings?.money_saved !== null && savings?.money_saved !== undefined
                        ? `₹${Number(savings.money_saved).toLocaleString()}`
                        : "Not Configured"
                    }
                    subtitle="From /api/savings?period=latest_scenario"
                    icon={IndianRupee}
                    tone="teal"
                  />
                  <KpiCard
                    label="Estimated CO₂ Avoided"
                    value={
                      savings?.co2_avoided_kg !== null && savings?.co2_avoided_kg !== undefined
                        ? `${Number(savings.co2_avoided_kg).toLocaleString()} kg`
                        : "Not Configured"
                    }
                    subtitle="Calculated from configured grid factor"
                    icon={Leaf}
                    tone="green"
                  />
                </div>

                <div className="card">
                  <div className="card-header">
                    <div>
                      <h2 className="card-title">Daily Baseline vs. Simulated Scenario</h2>
                      <p className="card-desc">{simResult.message}</p>
                    </div>
                  </div>
                  <Plot
                    data={[
                      {
                        type: "bar",
                        x: [
                          "Baseline Day Load",
                          "Simulated Scenario Load",
                          (simResult.energy_saved_kwh ?? 0) >= 0
                            ? "Net Energy Saved"
                            : "Net Load Increase",
                        ],
                        y: [
                          simResult.baseline_energy_kwh ?? 0,
                          simResult.simulated_energy_kwh ?? 0,
                          Math.abs(simResult.energy_saved_kwh ?? 0),
                        ],
                        text: [
                          `${(simResult.baseline_energy_kwh ?? 0).toFixed(1)} kWh`,
                          `${(simResult.simulated_energy_kwh ?? 0).toFixed(1)} kWh`,
                          `${(simResult.energy_saved_kwh ?? 0) >= 0 ? "-" : "+"}${Math.abs(
                            simResult.energy_saved_kwh ?? 0
                          ).toFixed(1)} kWh`,
                        ],
                        textposition: "outside",
                        marker: {
                          color: [
                            "#64748b",
                            "#0d9488",
                            (simResult.energy_saved_kwh ?? 0) >= 0 ? "#22c55e" : "#f59e0b",
                          ],
                        },
                      },
                    ]}
                    layout={{
                      ...BASE_PLOT_LAYOUT,
                      height: 290,
                      margin: { t: 24, r: 24, b: 48, l: 60 },
                      yaxis: { title: "Daily Energy (kWh)", gridcolor: "#dcece3" },
                    }}
                    config={BASE_PLOT_CONFIG}
                    useResizeHandler
                    style={{ width: "100%", height: "290px" }}
                  />
                </div>
              </>
            )
          )}
        </div>
      </div>
    </>
  );
}
