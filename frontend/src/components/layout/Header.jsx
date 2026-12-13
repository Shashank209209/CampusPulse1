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
    <header className="top-header">
      <div className="sim-banner" role="status">
        <div className="sim-banner-left">
          <AlertCircle size={15} />
          <span>
            <strong>Simulated Prototype Data:</strong> Readings, indoor thermal estimates, and
            savings are simulated model estimates — not measured campus utility bills or physical
            equipment actuation.
          </span>
        </div>
      </div>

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
          <div>
            <h1 className="page-title">{title}</h1>
            {subtitle && <p className="page-subtitle">{subtitle}</p>}
          </div>
        </div>

        <div className="header-badges">
          <span
            className="pill pill-weather"
            title={
              dataSource === "live"
                ? "Open-Meteo weather (Asia/Kolkata)"
                : "Illustrative offline mock weather; not a live observation"
            }
          >
            <CloudSun size={15} />
            <span>
              {locName}: {temp !== null && temp !== undefined ? `${temp}°C` : "—"}
              {humidity !== null && humidity !== undefined ? ` · ${humidity}% RH` : ""}
              {dataSource !== "live" && temp !== null && temp !== undefined ? " · Mock" : ""}
            </span>
          </span>

          <span
            className={`pill ${dataSource === "live" ? "pill-live" : "pill-mock"}`}
            title="Active API source"
          >
            {dataSource === "live" ? <Wifi size={14} /> : <Database size={14} />}
            <span>{dataSource === "live" ? "FastAPI Live" : "Offline Mock Mode"}</span>
          </span>

          {location.pathname === "/" ? (
            <button
              type="button"
              className="btn-sih-pill"
              style={{ padding: "7px 15px", fontSize: "0.8rem" }}
              onClick={() => navigate("/overview")}
            >
              <LayoutDashboard size={14} />
              <span>Open Dashboard</span>
            </button>
          ) : (
            <button
              type="button"
              className="btn-sih-pill"
              style={{ padding: "7px 15px", fontSize: "0.8rem" }}
              onClick={() => navigate("/what-if")}
            >
              <SlidersHorizontal size={14} />
              <span>What-If Simulator</span>
            </button>
          )}
        </div>
      </div>
    </header>
  );
}
