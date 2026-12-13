import React, { useCallback, useEffect, useState } from "react";
import {
  AlertCircle,
  ArrowLeft,
  CloudSun,
  Database,
  GraduationCap,
  Sparkles,
  Wifi,
} from "lucide-react";
import StudentContributionsPage from "./pages/StudentContributionsPage";
import Footer from "./components/layout/Footer";
import { getWeather } from "./api/endpoints";
import { getMainPortalUrl } from "./api/client";

const MAIN_APP_URL = getMainPortalUrl();

export default function VtuPortalApp() {
  const [weather, setWeather] = useState(null);
  const [dataSource, setDataSource] = useState("mock");

  useEffect(() => {
    getWeather()
      .then((res) => {
        setWeather(res.data);
      })
      .catch(() => {});
  }, []);

  const handleSourceChange = useCallback((source) => {
    if (source) setDataSource(source);
  }, []);

  const temp = weather?.outdoor_temperature_c;
  const humidity = weather?.humidity_percent;
  const locName = weather?.location || "Bengaluru, IN";

  return (
    <div style={{ minHeight: "100vh", display: "flex", flexDirection: "column", background: "var(--bg-page)" }}>
      <div className="sim-banner" role="status">
        <div className="sim-banner-left">
          <AlertCircle size={14} style={{ flexShrink: 0 }} />
          <span>
            <strong>Dedicated CMRIT VTU Student Portal (localhost:5174):</strong> Voluntary student
            sustainability logs reviewed by DeepSeek AI; core telemetry uses aggregate occupancy only.
          </span>
        </div>
      </div>

      <header className="top-header">
        <div className="header-bar">
          <div className="header-left">
            <div className="brand-icon">
              <GraduationCap size={19} />
            </div>
            <div style={{ minWidth: 0 }}>
              <h1 className="page-title">CMRIT · VTU 100 Activity Points Portal</h1>
              <p className="page-subtitle">
                Student Login, Guided Sustainability Prompts, DeepSeek Review &amp; Live Blogs Feed
              </p>
            </div>
          </div>

          <div className="header-badges">
            <span className="pill pill-weather" title="Live or cached Open-Meteo Bengaluru weather">
              <CloudSun size={14} />
              <span>
                {locName}:{" "}
                {temp !== null && temp !== undefined ? `${Number(temp).toFixed(1)}°C` : "—"}
                {humidity !== null && humidity !== undefined ? ` · ${Math.round(humidity)}% RH` : ""}
              </span>
            </span>

            <span className={`pill ${dataSource === "live" ? "pill-live" : "pill-mock"}`}>
              {dataSource === "live" ? <Wifi size={13} /> : <Database size={13} />}
              <span>{dataSource === "live" ? "FastAPI Live" : "Mock Mode"}</span>
            </span>

            <span className="pill pill-live">
              <Sparkles size={13} />
              <span>DeepSeek Verified</span>
            </span>

            <a
              href={MAIN_APP_URL}
              className="btn-sih-pill"
              style={{ height: "32px", padding: "0 12px", fontSize: "0.78rem" }}
            >
              <ArrowLeft size={14} />
              <span>CampusPulse Twin</span>
            </a>
          </div>
        </div>
      </header>

      <main className="page-content">
        <StudentContributionsPage onSourceChange={handleSourceChange} />
      </main>

      <Footer />
    </div>
  );
}
