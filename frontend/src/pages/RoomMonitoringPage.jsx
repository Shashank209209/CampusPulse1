import React, { useCallback, useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  Building2,
  Users,
  Cpu,
  Info,
  Search,
  CalendarClock,
  ArrowRight,
  TrendingUp,
} from "lucide-react";
import { getForecast, getRooms } from "../api/endpoints";
import KpiCard from "../components/common/KpiCard";
import LoadingSpinner from "../components/common/LoadingSpinner";
import ErrorBanner from "../components/common/ErrorBanner";
import ForecastChart from "../components/charts/ForecastChart";

export default function RoomMonitoringPage({ onSourceChange }) {
  const navigate = useNavigate();
  const [buildingFilter, setBuildingFilter] = useState("ALL");
  const [typeFilter, setTypeFilter] = useState("ALL");
  const [searchText, setSearchText] = useState("");
  const [rooms, setRooms] = useState([]);
  const [selectedRoomId, setSelectedRoomId] = useState("");
  const [roomForecast, setRoomForecast] = useState([]);
  const [forecastLoading, setForecastLoading] = useState(false);
  const [warning, setWarning] = useState(null);
  const [error, setError] = useState(null);
  const [loading, setLoading] = useState(true);

  const loadRooms = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await getRooms({ building: buildingFilter });
      const list = res.data?.rooms || [];
      setRooms(list);
      if (list.length && !list.some((r) => r.room_id === selectedRoomId)) {
        setSelectedRoomId(list[0].room_id);
      }
      setWarning(res.warning);
      onSourceChange?.(res.source);
    } catch (err) {
      setError(err.message || "Failed to load room details.");
    } finally {
      setLoading(false);
    }
  }, [buildingFilter, selectedRoomId, onSourceChange]);

  useEffect(() => {
    loadRooms();
  }, [loadRooms]);

  const buildingOptions = useMemo(() => {
    return Array.from(new Set(rooms.map((r) => r.building_id).filter(Boolean))).sort();
  }, [rooms]);

  const typeOptions = useMemo(() => {
    return Array.from(new Set(rooms.map((r) => r.room_type).filter(Boolean))).sort();
  }, [rooms]);

  const filteredRooms = useMemo(() => {
    const q = searchText.trim().toLowerCase();
    return rooms.filter((r) => {
      const matchType = typeFilter === "ALL" || r.room_type === typeFilter;
      const matchQ =
        !q ||
        r.room_id.toLowerCase().includes(q) ||
        (r.building_id || "").toLowerCase().includes(q) ||
        (r.room_type || "").toLowerCase().includes(q);
      return matchType && matchQ;
    });
  }, [rooms, typeFilter, searchText]);

  const room =
    filteredRooms.find((r) => r.room_id === selectedRoomId) || filteredRooms[0];

  useEffect(() => {
    if (!room?.room_id) return;
    let active = true;
    setForecastLoading(true);
    getForecast({ room_id: room.room_id, horizon_hours: 24 })
      .then((res) => {
        if (active) setRoomForecast(res.data?.points || []);
      })
      .catch(() => {
        if (active) setRoomForecast([]);
      })
      .finally(() => {
        if (active) setForecastLoading(false);
      });
    return () => {
      active = false;
    };
  }, [room?.room_id]);

  if (loading && !rooms.length) {
    return <LoadingSpinner label="Loading virtual campus rooms..." />;
  }

  return (
    <>
      <ErrorBanner message={error} onRetry={loadRooms} />
      {!error && warning && <ErrorBanner message={warning} variant="warn" onRetry={loadRooms} />}

      <div className="card">
        <div className="toolbar" style={{ justifyContent: "space-between", marginBottom: "12px" }}>
          <div className="toolbar">
            <div style={{ position: "relative" }}>
              <Search
                size={15}
                color="#557869"
                style={{ position: "absolute", left: "12px", top: "10px" }}
              />
              <input
                type="search"
                placeholder="Search room (e.g. R001)..."
                value={searchText}
                onChange={(e) => setSearchText(e.target.value)}
                style={{ paddingLeft: "34px" }}
              />
            </div>

            <select value={buildingFilter} onChange={(e) => setBuildingFilter(e.target.value)}>
              <option value="ALL">All Buildings</option>
              {buildingOptions.map((b) => (
                <option key={b} value={b}>
                  {b}
                </option>
              ))}
            </select>

            <select value={typeFilter} onChange={(e) => setTypeFilter(e.target.value)}>
              <option value="ALL">All Room Types</option>
              {typeOptions.map((t) => (
                <option key={t} value={t}>
                  {t}
                </option>
              ))}
            </select>
          </div>

          {room && (
            <button
              type="button"
              className="btn-sih-pill"
              onClick={() => navigate(`/optimization?room=${encodeURIComponent(room.room_id)}`)}
            >
              <CalendarClock size={15} />
              <span>Optimize {room.room_id}</span>
              <ArrowRight size={14} />
            </button>
          )}
        </div>

        <div className="toolbar" style={{ maxHeight: "125px", overflowY: "auto", paddingBottom: "4px" }}>
          {filteredRooms.map((r) => (
            <button
              key={r.room_id}
              type="button"
              className={`btn-filter-pill ${room?.room_id === r.room_id ? "active" : ""}`}
              onClick={() => setSelectedRoomId(r.room_id)}
            >
              <span className="mono">{r.room_id}</span>
              <span style={{ fontSize: "0.72rem", opacity: 0.8 }}>{r.building_id}</span>
            </button>
          ))}
        </div>
      </div>

      {room ? (
        <>
          <div className="grid-kpi">
            <KpiCard
              label="Selected Room"
              value={room.room_id}
              subtitle={`Building ${room.building_id} · ${(room.room_type || "room").replace("_", " ")}`}
              icon={Building2}
              tone="teal"
            />
            <KpiCard
              label="Room Capacity"
              value={room.capacity ?? "Unavailable"}
              subtitle="Aggregate maximum seating capacity"
              icon={Users}
              tone="blue"
            />
            <KpiCard
              label="Period Observed Energy"
              value={
                room.energy_consumption_kwh !== null && room.energy_consumption_kwh !== undefined
                  ? `${Number(room.energy_consumption_kwh).toLocaleString()} kWh`
                  : "Unavailable"
              }
              subtitle="Latest source period simulated total"
              icon={Cpu}
              tone="green"
            />
            <KpiCard
              label="Installed Equipment Types"
              value={room.equipment_list?.length ?? 0}
              subtitle="Configured appliance groups"
              icon={TrendingUp}
              tone="teal"
            />
          </div>

          <div className="grid-2">
            <div className="card">
              <div className="card-header">
                <div>
                  <h2 className="card-title">Installed Equipment Inventory ({room.room_id})</h2>
                  <p className="card-desc">
                    Missing counts remain null/unavailable rather than converting to zero.
                  </p>
                </div>
              </div>

              <div className="grid-3" style={{ marginBottom: "14px" }}>
                {(room.equipment_list || []).map((eq, idx) => (
                  <div
                    key={`${eq.equipment_type}-${idx}`}
                    style={{
                      padding: "12px",
                      borderRadius: "10px",
                      background: "#f3faf6",
                      border: "1px solid #cfe8da",
                    }}
                  >
                    <div className="card-desc" style={{ textTransform: "capitalize" }}>
                      {(eq.equipment_type || "equipment").replace("_", " ")}
                    </div>
                    <div style={{ fontSize: "1.2rem", fontWeight: 700, marginTop: "4px" }}>
                      {eq.attributes?.installed_count ?? "Unavailable"}
                    </div>
                  </div>
                ))}
              </div>

              <div
                style={{
                  padding: "10px 12px",
                  borderRadius: "10px",
                  background: "#f3faf6",
                  border: "1px solid #cfe8da",
                  fontSize: "0.8rem",
                  color: "#2e5243",
                  display: "flex",
                  gap: "8px",
                }}
              >
                <Info size={16} style={{ flexShrink: 0, marginTop: "2px" }} />
                <span>
                  Device-level attribution requires device-level sub-metering; room meter totals do
                  not prove which specific appliance caused high consumption.
                </span>
              </div>
            </div>

            <div className="card">
              <div className="card-header">
                <div>
                  <h2 className="card-title">Live LightGBM 24h Forecast ({room.room_id})</h2>
                  <p className="card-desc">
                    Predicted normal_energy_kwh across next 48 half-hour slots
                  </p>
                </div>
              </div>

              {forecastLoading ? (
                <LoadingSpinner label={`Forecasting ${room.room_id}...`} />
              ) : (
                <ForecastChart
                  points={roomForecast}
                  showWeather={false}
                  showBand={false}
                  showBaseline={false}
                />
              )}
            </div>
          </div>
        </>
      ) : (
        <div className="card">No rooms match the selected filters.</div>
      )}
    </>
  );
}
