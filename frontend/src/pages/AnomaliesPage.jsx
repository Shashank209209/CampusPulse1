import React, { useCallback, useEffect, useMemo, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import {
  AlertTriangle,
  Zap,
  Info,
  Search,
  CalendarClock,
  ArrowRight,
  ChevronLeft,
  ChevronRight,
  Activity,
} from "lucide-react";
import { getAnomalies, getExplanation, getRooms } from "../api/endpoints";
import KpiCard from "../components/common/KpiCard";
import LoadingSpinner from "../components/common/LoadingSpinner";
import ErrorBanner from "../components/common/ErrorBanner";
import ShapBarChart from "../components/charts/ShapBarChart";

const PAGE_SIZE = 20;

export default function AnomaliesPage({ onSourceChange }) {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const initialIncident = searchParams.get("incident");
  const initialRoom = searchParams.get("room") || "ALL";

  const [rooms, setRooms] = useState([]);
  const [roomFilter, setRoomFilter] = useState(initialRoom);
  const [severityFilter, setSeverityFilter] = useState("ALL");
  const [searchQuery, setSearchQuery] = useState("");
  const [page, setPage] = useState(1);

  const [incidents, setIncidents] = useState([]);
  const [selectedId, setSelectedId] = useState(initialIncident);
  const [explanation, setExplanation] = useState(null);
  const [expLoading, setExpLoading] = useState(false);
  const [expError, setExpError] = useState(null);
  const [warning, setWarning] = useState(null);
  const [error, setError] = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    getRooms()
      .then((res) => setRooms(res.data?.rooms || []))
      .catch(() => {});
  }, []);

  const loadAnomalies = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await getAnomalies(roomFilter !== "ALL" ? { room_id: roomFilter } : {});
      const list = res.data?.incidents || [];
      setIncidents(list);
      setPage(1);
      if (list.length) {
        const preferred =
          initialIncident && list.some((i) => i.incident_id === initialIncident)
            ? initialIncident
            : selectedId;
        const nextId = list.some((i) => i.incident_id === preferred)
          ? preferred
          : list[0].incident_id;
        setSelectedId(nextId);
      } else {
        setSelectedId(null);
        setExplanation(null);
      }
      setWarning(res.warning);
      onSourceChange?.(res.source);
    } catch (err) {
      setError(err.message || "Failed to load anomaly incidents.");
    } finally {
      setLoading(false);
    }
  }, [roomFilter, initialIncident, onSourceChange]);

  useEffect(() => {
    loadAnomalies();
  }, [loadAnomalies]);

  useEffect(() => {
    if (!selectedId) return;
    let active = true;
    setExpLoading(true);
    setExpError(null);
    getExplanation(selectedId)
      .then((res) => {
        if (active) setExplanation(res.data);
      })
      .catch((err) => {
        if (active) {
          setExplanation(null);
          setExpError(
            err.status === 404
              ? "SHAP explanation is not in the backend's active cache for this older record. Filter by room or choose a recent incident."
              : err.message || "Unable to fetch SHAP explanation."
          );
        }
      })
      .finally(() => {
        if (active) setExpLoading(false);
      });
    return () => {
      active = false;
    };
  }, [selectedId]);

  const filteredIncidents = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return incidents.filter((i) => {
      const matchSev = severityFilter === "ALL" || i.severity === severityFilter;
      const matchQ =
        !q ||
        i.room_id.toLowerCase().includes(q) ||
        i.anomaly_type.toLowerCase().includes(q) ||
        (i.evidence_text || []).some((e) => e.toLowerCase().includes(q));
      return matchSev && matchQ;
    });
  }, [incidents, severityFilter, searchQuery]);

  const totalPages = Math.max(1, Math.ceil(filteredIncidents.length / PAGE_SIZE));
  const currentPage = Math.min(page, totalPages);
  const pagedIncidents = filteredIncidents.slice(
    (currentPage - 1) * PAGE_SIZE,
    currentPage * PAGE_SIZE
  );

  if (loading && !incidents.length) {
    return (
      <LoadingSpinner label="Running Isolation Forest scan across dataset..." />
    );
  }

  const totalModeledExcess = filteredIncidents.reduce(
    (sum, i) => sum + (i.estimated_avoidable_energy_kwh ?? i.modeled_excess_kwh ?? 0),
    0
  );
  const selectedIncident =
    filteredIncidents.find((i) => i.incident_id === selectedId) || pagedIncidents[0];

  return (
    <>
      <ErrorBanner message={error} onRetry={loadAnomalies} />
      {!error && warning && <ErrorBanner message={warning} variant="warn" onRetry={loadAnomalies} />}

      <div className="grid-kpi-3">
        <KpiCard
          label="Flagged Records"
          value={filteredIncidents.length.toLocaleString()}
          subtitle="Isolation Forest anomaly predictions"
          icon={AlertTriangle}
          tone="red"
        />
        <KpiCard
          label="Observed − Dataset Normal"
          value={`${totalModeledExcess.toFixed(1)} kWh`}
          subtitle="Sum across filtered records"
          icon={Zap}
          tone="amber"
        />
        <KpiCard
          label="Showing Page"
          value={`${currentPage} / ${totalPages}`}
          subtitle={`${PAGE_SIZE} records per page`}
          icon={Activity}
          tone="teal"
        />
      </div>

      <div className="card">
        <div className="inline-controls-strip">
          <div className="toolbar">
            <div className="search-field">
              <Search size={15} className="search-field-icon" />
              <input
                type="search"
                placeholder="Search room or evidence..."
                value={searchQuery}
                onChange={(e) => {
                  setSearchQuery(e.target.value);
                  setPage(1);
                }}
              />
            </div>

            <select value={roomFilter} onChange={(e) => setRoomFilter(e.target.value)}>
              <option value="ALL">All Rooms</option>
              {rooms.map((r) => (
                <option key={r.room_id} value={r.room_id}>
                  {r.room_id} ({r.building_id})
                </option>
              ))}
            </select>

            <div className="btn-group" role="group" aria-label="Severity Filter">
              {["ALL", "high", "medium", "low"].map((sev) => (
                <button
                  key={sev}
                  type="button"
                  className={severityFilter === sev ? "active" : ""}
                  onClick={() => {
                    setSeverityFilter(sev);
                    setPage(1);
                  }}
                >
                  {sev === "ALL" ? "All" : sev.toUpperCase()}
                </button>
              ))}
            </div>
          </div>

          <div className="toolbar">
            <button
              type="button"
              className="btn"
              disabled={currentPage <= 1}
              onClick={() => setPage((p) => Math.max(1, p - 1))}
            >
              <ChevronLeft size={15} />
              <span>Prev</span>
            </button>
            <span className="card-desc mono" style={{ minWidth: "46px", textAlign: "center" }}>
              {currentPage}/{totalPages}
            </span>
            <button
              type="button"
              className="btn"
              disabled={currentPage >= totalPages}
              onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
            >
              <span>Next</span>
              <ChevronRight size={15} />
            </button>
          </div>
        </div>

        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Room</th>
                <th>Timestamp (IST)</th>
                <th>Type</th>
                <th>Observed / Expected</th>
                <th>IF Score</th>
                <th>Dataset Label</th>
                <th>Severity</th>
              </tr>
            </thead>
            <tbody>
              {pagedIncidents.map((inc) => (
                <tr
                  key={inc.incident_id}
                  className={`clickable-row ${
                    inc.incident_id === selectedIncident?.incident_id ? "selected-row" : ""
                  }`}
                  onClick={() => setSelectedId(inc.incident_id)}
                >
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
                    <span className="badge badge-low">{inc.ground_truth_label ?? "—"}</span>
                  </td>
                  <td>
                    <span className={`badge badge-${inc.severity}`}>{inc.severity}</span>
                  </td>
                </tr>
              ))}
              {!pagedIncidents.length && (
                <tr>
                  <td colSpan={7} style={{ textAlign: "center", color: "var(--text-muted)" }}>
                    No anomaly incidents match your filter criteria.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>

      {selectedIncident && (
        <div className="card">
          <div className="card-header">
            <div>
              <h2 className="card-title">
                Incident Explanation: {selectedIncident.room_id} (
                {String(selectedIncident.timestamp).slice(0, 16).replace("T", " ")})
              </h2>
              <p className="card-desc mono">{selectedIncident.incident_id}</p>
            </div>
            <button
              type="button"
              className="btn-sih-primary"
              onClick={() =>
                navigate(`/optimization?room=${encodeURIComponent(selectedIncident.room_id)}`)
              }
            >
              <CalendarClock size={15} />
              <span>Optimize {selectedIncident.room_id}</span>
              <ArrowRight size={14} />
            </button>
          </div>

          {expLoading ? (
            <LoadingSpinner label="Computing TreeExplainer SHAP values..." />
          ) : (
            <div className="grid-2 incident-explanation-grid" style={{ gap: "22px" }}>
              <div className="incident-chart-column">
                <h3 style={{ marginTop: 0, marginBottom: "10px", fontSize: "0.92rem", color: "#133a2b" }}>
                  SHAP Model Contributions (LightGBM Normal Prediction)
                </h3>
                {expError ? (
                  <ErrorBanner message={expError} variant="warn" />
                ) : (
                  <ShapBarChart contributions={explanation?.important_features || []} />
                )}
              </div>

              <div style={{ display: "flex", flexDirection: "column", gap: "12px" }}>
                <h3 style={{ margin: 0, fontSize: "0.92rem", color: "#133a2b" }}>
                  Structured Anomaly Evidence
                </h3>
                <ul style={{ margin: 0, paddingLeft: "18px", lineHeight: 1.65, fontSize: "0.85rem", color: "var(--text-secondary)" }}>
                  {(selectedIncident.evidence_text || []).map((item, idx) => (
                    <li key={idx}>{item}</li>
                  ))}
                </ul>

                {explanation?.explanation_text && (
                  <div className="sub-tile" style={{ fontSize: "0.84rem", color: "#133a2b" }}>
                    {explanation.explanation_text}
                  </div>
                )}

                <div
                  className="sub-tile"
                  style={{
                    marginTop: "auto",
                    fontSize: "0.79rem",
                    color: "var(--text-secondary)",
                    display: "flex",
                    gap: "8px",
                  }}
                >
                  <Info size={16} style={{ flexShrink: 0, marginTop: "2px", color: "#16a34a" }} />
                  <span>
                    {explanation?.message ||
                      "SHAP explains LightGBM normal-energy predictions; it is not a causal diagnosis of hardware faults."}
                  </span>
                </div>
              </div>
            </div>
          )}
        </div>
      )}
    </>
  );
}
