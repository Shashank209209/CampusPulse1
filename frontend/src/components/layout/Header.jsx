import React from "react";
import { useLocation, useNavigate } from "react-router-dom";
import {
  CloudSun,
  Menu,
  AlertCircle,
  Database,
  Wifi,
  SlidersHorizontal,
  LayoutDashboard,
} from "lucide-react";

export default function Header({
  title,
  subtitle,
  weather,
  dataSource = "mock",
  onOpenMenu,
}) {
  const navigate = useNavigate();
  const location = useLocation();
  const temp = weather?.outdoor_temperature_c;
  const humidity = weather?.humidity_percent;
  const locName = weather?.location || "Bengaluru, IN";

  return (
    <>
      <div className="sim-banner" role="status">
        <div className="sim-banner-left">
          <AlertCircle size={14} style={{ flexShrink: 0 }} />
          <span>
            <strong>Simulated Prototype Data:</strong> Readings, thermal estimates, and savings are
            modeled prototype estimates — not utility bills or physical actuation.
          </span>
        </div>
      </div>

      <header className="top-header">
        <div className="header-bar">
          <div className="header-left">
            <button
              type="button"
              className="menu-btn"
              onClick={onOpenMenu}
              aria-label="Open navigation menu"
            >
              <Menu size={20} />
            </button>
            <div style={{ minWidth: 0 }}>
              <h1 className="page-title">{title}</h1>
              {subtitle && <p className="page-subtitle">{subtitle}</p>}
            </div>
          </div>

          <div className="header-badges">
            <span className="pill pill-weather" title="Open-Meteo weather (Asia/Kolkata)">
              <CloudSun size={14} />
              <span>
                {locName}:{" "}
                {temp !== null && temp !== undefined ? `${Number(temp).toFixed(1)}°C` : "—"}
                {humidity !== null && humidity !== undefined ? ` · ${Math.round(humidity)}% RH` : ""}
              </span>
            </span>

            <span
              className={`pill ${dataSource === "live" ? "pill-live" : "pill-mock"}`}
              title="Active API source"
            >
              {dataSource === "live" ? <Wifi size={13} /> : <Database size={13} />}
              <span>{dataSource === "live" ? "FastAPI Live" : "Mock Mode"}</span>
            </span>

            {location.pathname === "/" ? (
              <button
                type="button"
                className="btn-sih-pill"
                style={{ height: "32px", padding: "0 12px", fontSize: "0.78rem" }}
                onClick={() => navigate("/overview")}
              >
                <LayoutDashboard size={14} />
                <span>Dashboard</span>
              </button>
            ) : (
              <button
                type="button"
                className="btn-sih-pill"
                style={{ height: "32px", padding: "0 12px", fontSize: "0.78rem" }}
                onClick={() => navigate("/what-if")}
              >
                <SlidersHorizontal size={14} />
                <span>What-If Twin</span>
              </button>
            )}
          </div>
        </div>
      </header>
    </>
  );
}
