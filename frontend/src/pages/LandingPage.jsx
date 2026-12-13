import React, { useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  ArrowRight,
  Brain,
  Building2,
  CheckCircle2,
  Search,
  ShieldCheck,
  Sparkles,
  Zap,
} from "lucide-react";
import {
  getAnomalies,
  getCampusOverview,
  getModelMetrics,
  getRooms,
  getSavings,
} from "../api/endpoints";

const PIPELINE_STAGES = [
  {
    id: "simulate",
    step: "01",
    title: "Virtual Campus Twin",
    tech: "Python · Open-Meteo · 50 Rooms",
    route: "/rooms",
    cta: "Open Room Monitoring",
    summary:
      "Aggregates room-level simulated consumption across 3 buildings and 50 virtual rooms using equipment counts, capacities, timetables, and Bengaluru Open-Meteo weather.",
    bullets: [
      "30-min interval dataset bundled in backend/data/campus_dataset_merged.csv.gz",
      "Hourly Open-Meteo weather aligned to Asia/Kolkata timestamps",
      "Separates simulated energy estimates from actual meter data",
    ],
  },
  {
    id: "predict",
    step: "02",
    title: "LightGBM Forecaster",
    tech: "LightGBM · Normal Demand Model",
    route: "/forecast",
    cta: "Open Load Forecast",
    summary:
      "Forecasts normal_energy_kwh per room across configurable horizons (24h–720h) from timetable, room equipment, calendar, and weather features.",
    bullets: [
      "Chronological held-out evaluation (MAE, RMSE, WAPE, R²)",
      "Weather-aware future slots with graceful fallback beyond weather window",
      "Live campus aggregation across all 50 rooms or single-room drilldown",
    ],
  },
  {
    id: "detect",
    step: "03",
    title: "Isolation Forest Detector",
    tech: "Isolation Forest · Dataset Evidence",
    route: "/anomalies",
    cta: "Inspect Wastage Alerts",
    summary:
      "Classifies unusual records using trained Isolation Forest models and pairs anomaly scores with observed vs. expected dataset energy evidence.",
    bullets: [
      "Computes per-record anomaly scores and surfaces evaluation labels separately",
      "Caches explanation inputs for instant TreeExplainer SHAP inspection",
      "Avoids causal fault claims without device-level sub-metering",
    ],
  },
  {
    id: "optimize",
    step: "04",
    title: "OR-Tools CP-SAT Optimizer",
    tech: "CP-SAT · Comfort & Class Constraints",
    route: "/optimization",
    cta: "Open Schedule Optimizer",
    summary:
      "Computes optimal 30-minute equipment ON/OFF schedules per room under energy, cost, or carbon objectives while respecting class schedules and thermal limits.",
    bullets: [
      "Protects class-essential loads (fans, lights, lab computers, classroom projectors)",
      "Transparently reports optimal, feasible, or infeasible status without relaxing rules",
      "Outputs advisory equipment schedules rather than physical actuation",
    ],
  },
  {
    id: "explain",
    step: "05",
    title: "SHAP & What-If Simulator",
    tech: "SHAP TreeExplainer + What-If Engine",
    route: "/what-if",
    cta: "Launch What-If Twin",
    summary:
      "Runs dataset-backed what-if simulations across occupancy, operating hours, outdoor temp offsets, and AC/equipment modes with SHAP model explainability.",
    bullets: [
      "SHAP explains LightGBM normal-energy predictions per incident or forecast",
      "Configurable tariff (₹/kWh) and emission factor (kg CO₂/kWh)",
      "Advisory recommendations paired with modeled schedule impacts",
    ],
  },
];

export default function LandingPage({ onSourceChange }) {
  const navigate = useNavigate();
  const [activeStageId, setActiveStageId] = useState("simulate");
  const [selectedBuilding, setSelectedBuilding] = useState(null);
  const [roomTypeFilter, setRoomTypeFilter] = useState("ALL");
  const [searchQuery, setSearchQuery] = useState("");

  const [overview, setOverview] = useState(null);
  const [rooms, setRooms] = useState([]);
  const [incidents, setIncidents] = useState([]);
  const [savings, setSavings] = useState(null);
  const [metrics, setMetrics] = useState(null);

  useEffect(() => {
    Promise.all([
      getCampusOverview(),
      getRooms(),
      getAnomalies(),
      getSavings({ period: "week" }),
      getModelMetrics(),
    ])
      .then(([ovRes, rmRes, anomRes, savRes, metRes]) => {
        setOverview(ovRes.data);
        setRooms(rmRes.data?.rooms || []);
        setIncidents(anomRes.data?.incidents || []);
        setSavings(savRes.data);
        setMetrics(metRes.data);
        onSourceChange?.(ovRes.source);
      })
      .catch(() => {});
  }, [onSourceChange]);

  const buildings = useMemo(() => {
    const map = new Map();
    rooms.forEach((r) => {
      const bId = r.building_id || "Unknown";
      const cur = map.get(bId) || { building_id: bId, rooms_count: 0, observed_kwh: 0 };
      cur.rooms_count += 1;
      if (typeof r.energy_consumption_kwh === "number") {
        cur.observed_kwh += r.energy_consumption_kwh;
      }
      map.set(bId, cur);
    });
    return Array.from(map.values())
      .map((b) => ({ ...b, observed_kwh: Number(b.observed_kwh.toFixed(1)) }))
      .sort((a, b) => a.building_id.localeCompare(b.building_id));
  }, [rooms]);

  const activeBuilding =
    buildings.find((b) => b.building_id === selectedBuilding) || buildings[0];

  const activeStage =
    PIPELINE_STAGES.find((s) => s.id === activeStageId) || PIPELINE_STAGES[0];

  const anomalyTypes = useMemo(() => {
    const unique = Array.from(new Set(incidents.map((i) => i.anomaly_type))).slice(0, 5);
    return ["ALL", ...unique];
  }, [incidents]);

  const filteredIncidents = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return incidents
      .filter((inc) => {
        const matchCat = roomTypeFilter === "ALL" || inc.anomaly_type === roomTypeFilter;
        const matchQ =
          !q ||
          inc.room_id.toLowerCase().includes(q) ||
          inc.anomaly_type.toLowerCase().includes(q) ||
          (inc.evidence_text || []).some((e) => e.toLowerCase().includes(q));
        return matchCat && matchQ;
      })
      .slice(0, 8);
  }, [incidents, roomTypeFilter, searchQuery]);

  return (
    <>
      <section className="landing-hero">
        <div className="hero-grid">
          <div>
            <div className="hero-kicker">
              <Sparkles size={13} />
              <span>CODERED’26 · Team GLITCH · Track 5 PS9</span>
            </div>
            <h2 className="hero-title">
              Smart Campus Energy Intelligence: <span>Forecast, Detect &amp; Optimize</span>
            </h2>
            <p className="hero-lead">
              CampusPulse turns campus timetables, room equipment inventories, and Bengaluru
              Open-Meteo weather into a closed-loop digital twin—pinpointing unusual energy draw
              while respecting academic schedules and comfort limits.
            </p>

            <div className="hero-actions">
              <button
                type="button"
                className="btn-sih-primary"
                onClick={() => navigate("/overview")}
              >
                <Zap size={16} />
                <span>Launch Campus Dashboard</span>
                <ArrowRight size={15} />
              </button>

              <button
                type="button"
                className="btn-sih-pill"
                onClick={() => navigate("/campus-3d")}
              >
                <Building2 size={15} />
                <span>Explore 3D Campus</span>
              </button>
            </div>
          </div>

          <div className="sih-statement-box">
            <div
              style={{
                display: "flex",
                justifyContent: "space-between",
                alignItems: "center",
                gap: "10px",
                flexWrap: "wrap",
              }}
            >
              <div>
                <div style={{ fontSize: "1rem", fontWeight: 700, color: "#133a2b" }}>
                  Virtual Campus Snapshot
                </div>
                <div className="card-desc">Simulated Dataset &amp; ML Artifact Metrics</div>
              </div>
              <span className="sih-ribbon">Closed-Loop AI</span>
            </div>

            <div className="sih-stat-grid">
              <div className="sih-stat-cell">
                <div className="sih-stat-num">{overview?.total_rooms ?? 50}</div>
                <div className="sih-stat-label">
                  Rooms across {overview?.total_buildings ?? 3} Buildings
                </div>
              </div>
              <div className="sih-stat-cell">
                <div className="sih-stat-num">
                  {savings?.energy_saved_kwh !== null && savings?.energy_saved_kwh !== undefined
                    ? `${Number(savings.energy_saved_kwh).toLocaleString()}`
                    : "—"}
                </div>
                <div className="sih-stat-label">Est. Weekly Avoidable kWh</div>
              </div>
              <div className="sih-stat-cell">
                <div className="sih-stat-num">
                  {overview?.total_energy_consumption_kwh !== null &&
                  overview?.total_energy_consumption_kwh !== undefined
                    ? `${Math.round(overview.total_energy_consumption_kwh).toLocaleString()}`
                    : "—"}
                </div>
                <div className="sih-stat-label">Latest Period Total kWh</div>
              </div>
              <div className="sih-stat-cell">
                <div className="sih-stat-num">
                  {metrics?.r2 !== null && metrics?.r2 !== undefined ? metrics.r2.toFixed(3) : "—"}
                </div>
                <div className="sih-stat-label">LightGBM Held-Out R²</div>
              </div>
            </div>
          </div>
        </div>
      </section>

      <section className="card">
        <div className="card-header">
          <div>
            <h2 className="card-title">System Architecture Explorer</h2>
            <p className="card-desc">
              Select a stage in the closed loop to inspect methods and open its workspace.
            </p>
          </div>
          <span className="badge badge-ok">
            <ShieldCheck size={13} />
            <span>Aggregate Occupancy Only</span>
          </span>
        </div>

        <div className="pipeline-grid">
          {PIPELINE_STAGES.map((stage) => (
            <button
              key={stage.id}
              type="button"
              className={`pipeline-card ${activeStageId === stage.id ? "active" : ""}`}
              onClick={() => setActiveStageId(stage.id)}
            >
              <div className="pipeline-num">{stage.step}</div>
              <div style={{ fontWeight: 700, fontSize: "0.88rem", color: "#133a2b" }}>
                {stage.title}
              </div>
              <div className="card-desc" style={{ fontSize: "0.74rem", marginTop: "3px" }}>
                {stage.tech}
              </div>
            </button>
          ))}
        </div>

        <div
          className="sub-tile"
          style={{
            marginTop: "14px",
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            gap: "18px",
            flexWrap: "wrap",
          }}
        >
          <div style={{ flex: "1 1 440px" }}>
            <div style={{ display: "flex", alignItems: "center", gap: "8px", marginBottom: "6px" }}>
              <Brain size={16} color="#16a34a" />
              <strong style={{ color: "#133a2b", fontSize: "0.95rem" }}>
                Stage {activeStage.step}: {activeStage.title}
              </strong>
            </div>
            <p style={{ margin: "0 0 8px", fontSize: "0.85rem", color: "var(--text-secondary)", lineHeight: 1.5 }}>
              {activeStage.summary}
            </p>
            <ul style={{ margin: 0, paddingLeft: "18px", fontSize: "0.81rem", color: "var(--text-muted)", lineHeight: 1.55 }}>
              {activeStage.bullets.map((b, i) => (
                <li key={i}>{b}</li>
              ))}
            </ul>
          </div>

          <button
            type="button"
            className="btn-sih-pill"
            onClick={() => navigate(activeStage.route)}
          >
            <span>{activeStage.cta}</span>
            <ArrowRight size={15} />
          </button>
        </div>
      </section>

      <div className="grid-2">
        <section className="card">
          <div className="card-header">
            <div>
              <h2 className="card-title">Campus Block Selector</h2>
              <p className="card-desc">Live summary aggregated by virtual campus building</p>
            </div>
            <Building2 size={17} color="#16a34a" />
          </div>

          <div className="toolbar" style={{ marginBottom: "14px" }}>
            {buildings.map((b) => (
              <button
                key={b.building_id}
                type="button"
                className={`btn-filter-pill ${
                  activeBuilding?.building_id === b.building_id ? "active" : ""
                }`}
                onClick={() => setSelectedBuilding(b.building_id)}
              >
                {b.building_id} · {b.rooms_count} Rooms
              </button>
            ))}
          </div>

          {activeBuilding && (
            <div className="sub-tile" style={{ marginTop: "auto" }}>
              <div
                style={{
                  display: "flex",
                  justifyContent: "space-between",
                  alignItems: "center",
                  marginBottom: "12px",
                  flexWrap: "wrap",
                  gap: "8px",
                }}
              >
                <div>
                  <div style={{ fontWeight: 700, color: "#133a2b", fontSize: "0.98rem" }}>
                    Building {activeBuilding.building_id}
                  </div>
                  <div className="card-desc">{activeBuilding.rooms_count} monitored virtual rooms</div>
                </div>
                <button
                  type="button"
                  className="btn btn-sm"
                  onClick={() => navigate("/rooms")}
                >
                  <span>Inspect Rooms</span>
                  <ArrowRight size={13} />
                </button>
              </div>

              <div className="grid-2" style={{ gap: "12px" }}>
                <div>
                  <div className="card-desc">Period Observed Energy</div>
                  <div className="num" style={{ fontWeight: 800, fontSize: "1.18rem", color: "#133a2b" }}>
                    {activeBuilding.observed_kwh.toLocaleString()} kWh
                  </div>
                </div>
                <div>
                  <div className="card-desc">Monitored Rooms</div>
                  <div className="num" style={{ fontWeight: 800, fontSize: "1.18rem", color: "#15803d" }}>
                    {activeBuilding.rooms_count} rooms
                  </div>
                </div>
              </div>
            </div>
          )}
        </section>

        <section className="card">
          <div className="card-header">
            <div>
              <h2 className="card-title">Responsible AI &amp; Guardrails</h2>
              <p className="card-desc">Built-in operational safety and transparency commitments</p>
            </div>
            <CheckCircle2 size={17} color="#16a34a" />
          </div>

          <div style={{ display: "flex", flexDirection: "column", gap: "10px", fontSize: "0.84rem" }}>
            <div className="sub-tile">
              <strong>Privacy First:</strong> Aggregate scheduled occupancy only — zero face
              recognition, Wi-Fi tracking, or individual identification.
            </div>
            <div className="sub-tile">
              <strong>Comfort Protection:</strong> OR-Tools CP-SAT rejects infeasible cuts rather
              than silently relaxing classroom comfort constraints.
            </div>
            <div className="sub-tile">
              <strong>Transparent Attribution:</strong> Readings are simulated estimates; SHAP
              explains LightGBM predictions rather than proving hardware faults.
            </div>
          </div>
        </section>
      </div>

      <section className="card">
        <div className="card-header">
          <div>
            <h2 className="card-title">Recent Flagged Anomalies</h2>
            <p className="card-desc">
              Top {filteredIncidents.length} recent records — inspect full logs and SHAP values in the Anomaly Centre.
            </p>
          </div>
          <div className="toolbar">
            <div className="search-field">
              <Search size={15} className="search-field-icon" />
              <input
                type="search"
                placeholder="Search room or type..."
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
              />
            </div>
            <button
              type="button"
              className="btn-sih-pill"
              onClick={() => navigate("/anomalies")}
            >
              <span>All Anomalies</span>
              <ArrowRight size={14} />
            </button>
          </div>
        </div>

        <div className="toolbar" style={{ marginBottom: "14px" }}>
          {anomalyTypes.map((cat) => (
            <button
              key={cat}
              type="button"
              className={`btn-filter-pill ${roomTypeFilter === cat ? "active" : ""}`}
              onClick={() => setRoomTypeFilter(cat)}
            >
              {cat === "ALL" ? "All Types" : cat}
            </button>
          ))}
        </div>

        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Room</th>
                <th>Timestamp</th>
                <th>Type</th>
                <th>Observed / Expected</th>
                <th>IF Score</th>
                <th>Severity</th>
                <th>Action</th>
              </tr>
            </thead>
            <tbody>
              {filteredIncidents.map((inc) => (
                <tr key={inc.incident_id}>
                  <td>
                    <strong className="mono">{inc.room_id}</strong>
                  </td>
                  <td className="mono">{String(inc.timestamp).slice(0, 16).replace("T", " ")}</td>
                  <td className="mono">{inc.anomaly_type}</td>
                  <td className="num">
                    {inc.observed_kwh ?? "—"} / {inc.expected_kwh ?? "—"} kWh
                  </td>
                  <td className="mono">{inc.isolation_forest_score ?? "—"}</td>
                  <td>
                    <span className={`badge badge-${inc.severity}`}>{inc.severity}</span>
                  </td>
                  <td>
                    <button
                      type="button"
                      className="btn btn-sm"
                      onClick={() =>
                        navigate(
                          `/anomalies?incident=${encodeURIComponent(
                            inc.incident_id
                          )}&room=${encodeURIComponent(inc.room_id)}`
                        )
                      }
                    >
                      <span>View SHAP</span>
                      <ArrowRight size={13} />
                    </button>
                  </td>
                </tr>
              ))}
              {!filteredIncidents.length && (
                <tr>
                  <td colSpan={7} style={{ textAlign: "center", color: "var(--text-muted)" }}>
                    No anomaly incidents match your filter.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </section>
    </>
  );
}
