import React, { useCallback, useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  ArrowRight,
  Brain,
  Building2,
  CalendarClock,
  CheckCircle2,
  Search,
  ShieldCheck,
  SlidersHorizontal,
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
import ErrorBanner from "../components/common/ErrorBanner";

const PIPELINE_STAGES = [
  {
    id: "simulate",
    step: "01",
    title: "Virtual Campus Twin",
    tech: "Python · Open-Meteo · Campus Rooms",
    route: "/rooms",
    cta: "Open Room Monitoring",
    summary:
      "Aggregates room-level simulated consumption across campus buildings using equipment counts, capacities, timetables, and Bengaluru Open-Meteo weather.",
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
      "Weather-aware future slots with graceful handling if forecast horizon exceeds weather window",
      "Live campus aggregation or single-room drilldown",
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
      "Computes per-record anomaly scores and surfaces ground-truth evaluation labels separately",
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
      "Computes optimal 30-minute equipment ON/OFF schedules per room under energy, cost, or carbon objectives while strictly respecting class schedules and thermal limits.",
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
      "Runs dataset-backed what-if simulations across occupancy, operating hours, outdoor temp offsets, and AC/equipment scheduling modes with SHAP model explainability.",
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
  const [summaryLoading, setSummaryLoading] = useState(true);
  const [summaryError, setSummaryError] = useState(null);
  const [summarySource, setSummarySource] = useState(null);
  const [anomaliesLoading, setAnomaliesLoading] = useState(true);
  const [anomaliesError, setAnomaliesError] = useState(null);

  const loadSummary = useCallback(async () => {
    setSummaryLoading(true);
    setSummaryError(null);
    const requests = [
      getCampusOverview().then((res) => {
        setOverview(res.data);
        setSummarySource(res.source);
        onSourceChange?.(res.source);
      }),
      getRooms().then((res) => {
        setRooms(res.data?.rooms || []);
        setSummarySource(res.source);
        onSourceChange?.(res.source);
      }),
      getSavings({ period: "week" }).then((res) => {
        setSavings(res.data);
        setSummarySource(res.source);
        onSourceChange?.(res.source);
      }),
      getModelMetrics().then((res) => {
        setMetrics(res.data);
        setSummarySource(res.source);
        onSourceChange?.(res.source);
      }),
    ];
    const results = await Promise.allSettled(requests);
    const errors = results
      .filter((result) => result.status === "rejected")
      .map((result) => result.reason?.message || "Unable to load a campus summary service.");
    setSummaryError(errors.length ? [...new Set(errors)].join("; ") : null);
    setSummaryLoading(false);
  }, [onSourceChange]);

  const loadAnomalies = useCallback(async () => {
    setAnomaliesLoading(true);
    setAnomaliesError(null);
    try {
      const res = await getAnomalies();
      setIncidents(res.data?.incidents || []);
      setSummarySource((source) => source || res.source);
      onSourceChange?.(res.source);
    } catch (err) {
      setAnomaliesError(err.message || "Unable to load anomaly records.");
    } finally {
      setAnomaliesLoading(false);
    }
  }, [onSourceChange]);

  useEffect(() => {
    loadSummary();
  }, [loadSummary]);

  useEffect(() => {
    loadAnomalies();
  }, [loadAnomalies]);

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
    return Array.from(map.values()).map((b) => ({
      ...b,
      observed_kwh: Number(b.observed_kwh.toFixed(1)),
    }));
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
      .slice(0, 12);
  }, [incidents, roomTypeFilter, searchQuery]);

  return (
    <>
      <ErrorBanner message={summaryError} onRetry={loadSummary} />
      <section className="landing-hero">
        <div className="hero-grid">
          <div>
            <div className="hero-kicker">
              <Sparkles size={14} />
              <span>CODERED’26 · Team GLITCH · Track 5 PS9</span>
            </div>
            <h2 className="hero-title">
              Smart Campus Energy Intelligence: <span>Forecast, Detect & Optimize</span>
            </h2>
            <p className="hero-lead">
              CampusPulse turns campus timetables, room equipment inventories, and Bengaluru
              Open-Meteo weather into an interactive closed-loop digital twin—pinpointing unusual
              energy draw while respecting academic schedules and comfort rules.
            </p>

            <div className="hero-actions">
              <button
                type="button"
                className="btn-sih-primary"
                onClick={() => navigate("/overview")}
              >
                <Zap size={17} />
                <span>Launch Campus Dashboard</span>
                <ArrowRight size={16} />
              </button>

              <button
                type="button"
                className="btn-sih-pill"
                onClick={() => navigate("/campus-3d")}
              >
                <Building2 size={16} />
                <span>Explore 3D Campus</span>
              </button>

              <button
                type="button"
                className="btn-sih-pill"
                onClick={() => navigate("/what-if")}
              >
                <SlidersHorizontal size={16} />
                <span>Try What-If Twin</span>
              </button>

              <button
                type="button"
                className="btn-sih-navy"
                onClick={() => navigate("/optimization")}
              >
                <CalendarClock size={16} />
                <span>View Schedule Optimizer</span>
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
                <div style={{ fontSize: "1.05rem", fontWeight: 800, color: "#133a2b" }}>
                  Virtual Campus Snapshot
                </div>
                <div style={{ fontSize: "0.76rem", color: "#557869" }}>
                  {summarySource === "mock"
                    ? "Illustrative Offline Mock Data"
                    : summarySource === "live"
                      ? "Simulated Dataset & ML Artifact Metrics"
                      : summaryLoading
                        ? "Loading campus summary…"
                        : "Campus summary unavailable"}
                </div>
              </div>
              <span className="sih-ribbon">Closed-Loop AI</span>
            </div>

            <div className="sih-stat-grid">
              <div className="sih-stat-cell">
                <div className="sih-stat-num">
                  {overview?.total_rooms ?? (summaryLoading ? "Loading…" : "Unavailable")}
                </div>
                <div className="sih-stat-label">
                  Rooms across {overview?.total_buildings ?? (summaryLoading ? "…" : "—")} Buildings
                </div>
              </div>
              <div className="sih-stat-cell">
                <div className="sih-stat-num">
                  {savings?.energy_saved_kwh !== null && savings?.energy_saved_kwh !== undefined
                    ? `${Number(savings.energy_saved_kwh).toLocaleString()}`
                    : summaryLoading ? "Loading…" : "—"}
                </div>
                <div className="sih-stat-label">Est. Weekly Avoidable kWh</div>
              </div>
              <div className="sih-stat-cell">
                <div className="sih-stat-num">
                  {overview?.total_energy_consumption_kwh !== null &&
                  overview?.total_energy_consumption_kwh !== undefined
                    ? `${Math.round(overview.total_energy_consumption_kwh).toLocaleString()}`
                    : summaryLoading ? "Loading…" : "—"}
                </div>
                <div className="sih-stat-label">Latest Period Total kWh</div>
              </div>
              <div className="sih-stat-cell">
                <div className="sih-stat-num">
                  {metrics?.r2 !== null && metrics?.r2 !== undefined
                    ? metrics.r2.toFixed(3)
                    : summaryLoading ? "Loading…" : "—"}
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
            <h2 className="card-title">Interactive System Architecture Explorer</h2>
            <p className="card-desc">
              Click any stage in the closed loop to inspect inputs, methods, and jump to its module.
            </p>
          </div>
          <span className="badge badge-ok">
            <ShieldCheck size={14} style={{ marginRight: "5px" }} />
            Aggregate Occupancy Only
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
              <div style={{ fontWeight: 700, fontSize: "0.92rem", color: "#133a2b" }}>
                {stage.title}
              </div>
              <div style={{ fontSize: "0.75rem", color: "#557869", marginTop: "4px" }}>
                {stage.tech}
              </div>
            </button>
          ))}
        </div>

        <div
          style={{
            marginTop: "16px",
            padding: "18px 20px",
            borderRadius: "14px",
            background: "linear-gradient(135deg, #f6fcf9 0%, #e7f8ef 100%)",
            border: "1px solid #9dd8b8",
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            gap: "18px",
            flexWrap: "wrap",
          }}
        >
          <div style={{ flex: "1 1 420px" }}>
            <div style={{ display: "flex", alignItems: "center", gap: "8px", marginBottom: "6px" }}>
              <Brain size={18} color="#16a34a" />
              <strong style={{ color: "#133a2b", fontSize: "1rem" }}>
                Stage {activeStage.step}: {activeStage.title}
              </strong>
            </div>
            <p style={{ margin: "0 0 10px", fontSize: "0.88rem", color: "#2e5243" }}>
              {activeStage.summary}
            </p>
            <ul style={{ margin: 0, paddingLeft: "18px", fontSize: "0.83rem", color: "#476a5a" }}>
              {activeStage.bullets.map((b, i) => (
                <li key={i} style={{ marginBottom: "3px" }}>
                  {b}
                </li>
              ))}
            </ul>
          </div>

          <button
            type="button"
            className="btn-sih-pill"
            onClick={() => navigate(activeStage.route)}
          >
            <span>{activeStage.cta}</span>
            <ArrowRight size={16} />
          </button>
        </div>
      </section>

      <div className="grid-2">
        <section className="card">
          <div className="card-header">
            <div>
              <h2 className="card-title">Interactive Campus Block Selector</h2>
              <p className="card-desc">Switch blocks aggregated directly from live room endpoints</p>
            </div>
            <Building2 size={18} color="#16a34a" />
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

          {summaryLoading && rooms.length === 0 && (
            <p className="card-desc" role="status">Loading campus room summary…</p>
          )}
          {!summaryLoading && rooms.length === 0 && (
            <p className="card-desc" role="status">
              {summaryError ? "Room summary is unavailable." : "No room records are available."}
            </p>
          )}

          {activeBuilding && (
            <div
              style={{
                padding: "16px",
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
                  marginBottom: "12px",
                  flexWrap: "wrap",
                  gap: "8px",
                }}
              >
                <div>
                  <div style={{ fontWeight: 700, color: "#133a2b", fontSize: "1.02rem" }}>
                    Building {activeBuilding.building_id}
                  </div>
                  <div className="card-desc">
                    {activeBuilding.rooms_count} monitored virtual rooms
                  </div>
                </div>
                <button
                  type="button"
                  className="btn-sih-pill"
                  onClick={() => navigate("/rooms")}
                >
                  <span>Inspect Rooms</span>
                  <ArrowRight size={15} />
                </button>
              </div>

              <div className="grid-2">
                <div>
                  <div className="card-desc">Period Observed Energy</div>
                  <div style={{ fontWeight: 800, fontSize: "1.2rem", color: "#133a2b" }}>
                    {activeBuilding.observed_kwh.toLocaleString()} kWh
                  </div>
                </div>
                <div>
                  <div className="card-desc">Monitored Rooms</div>
                  <div style={{ fontWeight: 800, fontSize: "1.2rem", color: "#16a34a" }}>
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
              <h2 className="card-title">Responsible AI & Prototype Guardrails</h2>
              <p className="card-desc">Built-in operational safety and transparency commitments</p>
            </div>
            <CheckCircle2 size={18} color="#16a34a" />
          </div>

          <div style={{ display: "flex", flexDirection: "column", gap: "10px", fontSize: "0.85rem" }}>
            <div style={{ padding: "10px 12px", borderRadius: "10px", background: "#f3faf6" }}>
              <strong>Privacy First:</strong> Aggregate scheduled occupancy only — zero face
              recognition, Wi-Fi tracking, or individual identification.
            </div>
            <div style={{ padding: "10px 12px", borderRadius: "10px", background: "#f3faf6" }}>
              <strong>Comfort Protection:</strong> OR-Tools CP-SAT rejects infeasible cuts rather
              than silently relaxing classroom comfort constraints.
            </div>
            <div style={{ padding: "10px 12px", borderRadius: "10px", background: "#f3faf6" }}>
              <strong>Transparent Attribution:</strong> Readings are simulated estimates; SHAP
              explains LightGBM predictions rather than proving hardware faults.
            </div>
          </div>
        </section>
      </div>

      <section className="card">
        <div className="card-header">
          <div>
            <h2 className="card-title">Recent Flagged Anomalies (Interactive Explorer)</h2>
            <p className="card-desc">
              Showing up to 12 recent incidents — search rooms or inspect live SHAP explanations.
            </p>
          </div>
          <div style={{ position: "relative" }}>
            <Search
              size={15}
              color="#557869"
              style={{ position: "absolute", left: "12px", top: "10px" }}
            />
            <input
              type="search"
              placeholder="Search room or evidence..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              style={{ paddingLeft: "34px", minWidth: "240px" }}
            />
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

        <ErrorBanner message={anomaliesError} onRetry={loadAnomalies} />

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
                  <td>
                    {inc.observed_kwh ?? "—"} / {inc.expected_kwh ?? "—"} kWh
                  </td>
                  <td className="mono">{inc.isolation_forest_score ?? "—"}</td>
                  <td>
                    <span className={`badge badge-${inc.severity}`}>{inc.severity}</span>
                  </td>
                  <td>
                    <button
                      type="button"
                      className="btn-sih-pill"
                      style={{ padding: "6px 14px", fontSize: "0.78rem" }}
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
              {anomaliesLoading && (
                <tr>
                  <td colSpan={7} style={{ textAlign: "center", color: "#557869" }} role="status">
                    Scanning the simulated dataset for anomalies. Campus summaries remain available while this runs.
                  </td>
                </tr>
              )}
              {!anomaliesLoading && anomaliesError && (
                <tr>
                  <td colSpan={7} style={{ textAlign: "center", color: "#557869" }}>
                    Anomaly results are unavailable. Use Retry above to try again.
                  </td>
                </tr>
              )}
              {!anomaliesLoading && !anomaliesError && incidents.length === 0 && (
                <tr>
                  <td colSpan={7} style={{ textAlign: "center", color: "#557869" }}>
                    No anomaly records were returned.
                  </td>
                </tr>
              )}
              {!anomaliesLoading && !anomaliesError && incidents.length > 0 && !filteredIncidents.length && (
                <tr>
                  <td colSpan={7} style={{ textAlign: "center", color: "#557869" }}>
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
