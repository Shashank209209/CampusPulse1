import React, { useCallback, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { TrendingUp, ThermometerSun, ShieldAlert, ArrowRight } from "lucide-react";
import { getForecast, getRooms, getWeather } from "../api/endpoints";
import KpiCard from "../components/common/KpiCard";
import LoadingSpinner from "../components/common/LoadingSpinner";
import ErrorBanner from "../components/common/ErrorBanner";
import ForecastChart from "../components/charts/ForecastChart";

export default function ForecastPage({ onSourceChange }) {
  const navigate = useNavigate();
  const [horizonHours, setHorizonHours] = useState(24);
  const [selectedRoomId, setSelectedRoomId] = useState("ALL");
  const [rooms, setRooms] = useState([]);
  const [weather, setWeather] = useState(null);
  const [showWeather, setShowWeather] = useState(true);
  const [showBand, setShowBand] = useState(true);
  const [showBaseline, setShowBaseline] = useState(true);
  const [forecast, setForecast] = useState(null);
  const [warning, setWarning] = useState(null);
  const [error, setError] = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    getRooms()
      .then((rmRes) => {
        setRooms(rmRes.data?.rooms || []);
      })
      .catch(() => {});
    getWeather()
      .then((wRes) => setWeather(wRes.data))
      .catch(() => setWeather(null));
  }, []);

  const loadForecast = useCallback(async () => {
    setLoading(true);
    setError(null);
    setForecast(null);
    try {
      const res = await getForecast({
        horizon_hours: horizonHours,
        ...(selectedRoomId !== "ALL" ? { room_id: selectedRoomId } : {}),
      });
      setForecast(res.data);
      setWarning(res.warning);
      onSourceChange?.(res.source);
    } catch (err) {
      setError(err.message || "Failed to load load forecast.");
    } finally {
      setLoading(false);
    }
  }, [horizonHours, selectedRoomId, onSourceChange]);

  useEffect(() => {
    loadForecast();
  }, [loadForecast]);

  if (loading && !forecast) {
    return <LoadingSpinner label="Running LightGBM load forecast..." />;
  }

  const points = forecast?.points || [];
  const peakPoint = points.reduce(
    (best, pt) => (pt.predicted_kwh > (best?.predicted_kwh ?? -1) ? pt : best),
    null
  );
  const totalPredicted = points.reduce((sum, pt) => sum + (pt.predicted_kwh || 0), 0);

  return (
    <>
      <ErrorBanner message={error} onRetry={loadForecast} />
      {!error && warning && <ErrorBanner message={warning} variant="warn" onRetry={loadForecast} />}

      <div className="card">
        <div className="toolbar" style={{ justifyContent: "space-between", marginBottom: "10px" }}>
          <div className="toolbar">
            <div className="btn-group" role="group" aria-label="Forecast Horizon">
              <button
                type="button"
                className={horizonHours === 24 ? "active" : ""}
                onClick={() => setHorizonHours(24)}
              >
                Next 24 Hours
              </button>
              <button
                type="button"
                className={horizonHours === 72 ? "active" : ""}
                onClick={() => setHorizonHours(72)}
              >
                Next 3 Days
              </button>
              <button
                type="button"
                className={horizonHours === 168 ? "active" : ""}
                onClick={() => setHorizonHours(168)}
              >
                Next 7 Days
              </button>
            </div>

            <select value={selectedRoomId} onChange={(e) => setSelectedRoomId(e.target.value)}>
              <option value="ALL">
                {rooms.length ? `Entire Campus (Aggregated ${rooms.length} Rooms)` : "Entire Campus"}
              </option>
              {rooms.map((r) => (
                <option key={r.room_id} value={r.room_id}>
                  {r.room_id} ({r.building_id} · {r.room_type})
                </option>
              ))}
            </select>
          </div>

          <button
            type="button"
            className="btn-sih-pill"
            style={{ padding: "7px 14px", fontSize: "0.8rem" }}
            onClick={() =>
              navigate(
                selectedRoomId !== "ALL"
                  ? `/optimization?room=${encodeURIComponent(selectedRoomId)}`
                  : "/optimization"
              )
            }
          >
            <span>Optimize Schedules</span>
            <ArrowRight size={14} />
          </button>
        </div>

        <div className="chart-subbar" style={{ marginBottom: 0, fontSize: "0.82rem" }}>
          <div className="toolbar">
            <strong style={{ color: "#133a2b" }}>Chart Layers:</strong>
            <label style={{ display: "flex", alignItems: "center", gap: "6px", cursor: "pointer" }}>
              <input
                type="checkbox"
                checked={showBand}
                onChange={(e) => setShowBand(e.target.checked)}
              />
              <span>90% Uncertainty Band</span>
            </label>
            <label style={{ display: "flex", alignItems: "center", gap: "6px", cursor: "pointer" }}>
              <input
                type="checkbox"
                checked={showWeather}
                onChange={(e) => setShowWeather(e.target.checked)}
              />
              <span>Outdoor Temp Overlay</span>
            </label>
            <label style={{ display: "flex", alignItems: "center", gap: "6px", cursor: "pointer" }}>
              <input
                type="checkbox"
                checked={showBaseline}
                onChange={(e) => setShowBaseline(e.target.checked)}
              />
              <span>Baseline (if emitted)</span>
            </label>
          </div>
          <span className="card-desc">{forecast?.message}</span>
        </div>
      </div>

      <div className="grid-3">
        <KpiCard
          label="Peak Predicted Load"
          value={peakPoint ? `${peakPoint.predicted_kwh.toFixed(2)} kWh` : "Unavailable"}
          subtitle={
            peakPoint
              ? `At ${peakPoint.timestamp.slice(0, 16).replace("T", " ")} IST`
              : "Awaiting forecast"
          }
          icon={TrendingUp}
          tone="teal"
        />
        <KpiCard
          label={`Total Horizon Forecast (${horizonHours}h)`}
          value={points.length ? `${totalPredicted.toFixed(1)} kWh` : "Unavailable"}
          subtitle={
            selectedRoomId === "ALL"
              ? `Aggregated across ${forecast?.total_raw_points ?? points.length} room-slots`
              : `Room ${selectedRoomId}`
          }
          icon={ShieldAlert}
          tone="blue"
        />
        <KpiCard
          label="Live Bengaluru Weather"
          value={
            weather?.outdoor_temperature_c !== null && weather?.outdoor_temperature_c !== undefined
              ? `${weather.outdoor_temperature_c}°C`
              : "Unavailable"
          }
          subtitle={
            weather?.humidity_percent !== null && weather?.humidity_percent !== undefined
              ? `${weather.humidity_percent}% RH · ${weather.data_status === "placeholder" ? "Illustrative offline mock" : "Open-Meteo"}`
              : "Open-Meteo weather context"
          }
          icon={ThermometerSun}
          tone="amber"
        />
      </div>

      <div className="card">
        <div className="card-header">
          <div>
            <h2 className="card-title">
              LightGBM Normal Demand Forecast ({horizonHours}-Hour Horizon)
            </h2>
            <p className="card-desc">
              {points.length
                ? selectedRoomId === "ALL"
                  ? "Summed across all campus rooms per 30-minute timestamp."
                  : `30-minute predictions for room ${selectedRoomId}.`
                : forecast?.message || "No forecast points are available for this selection."}
            </p>
          </div>
        </div>
        {points.length ? (
          <ForecastChart
            points={points}
            showWeather={showWeather}
            showBand={showBand}
            showBaseline={showBaseline}
          />
        ) : (
          <p className="card-desc" role="status">
            {forecast?.message || "No forecast points are available for this selection."}
          </p>
        )}
      </div>
    </>
  );
}
