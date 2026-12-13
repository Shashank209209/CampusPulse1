import React, { Suspense, lazy, useCallback, useEffect, useState } from "react";
import { BrowserRouter, Route, Routes, useLocation } from "react-router-dom";
import Sidebar from "./components/layout/Sidebar";
import Header from "./components/layout/Header";
import Footer from "./components/layout/Footer";
import LoadingSpinner from "./components/common/LoadingSpinner";
import LandingPage from "./pages/LandingPage";
import OverviewPage from "./pages/OverviewPage";
import RoomMonitoringPage from "./pages/RoomMonitoringPage";
import ForecastPage from "./pages/ForecastPage";
import AnomaliesPage from "./pages/AnomaliesPage";
import OptimizationPage from "./pages/OptimizationPage";
import WhatIfPage from "./pages/WhatIfPage";
import StudentContributionsPage from "./pages/StudentContributionsPage";
import { getWeather } from "./api/endpoints";

const Campus3DPage = lazy(() => import("./pages/Campus3DPage"));

const PAGE_META = {
  "/": {
    title: "CampusPulse Portal",
    subtitle: "Smart Campus Energy Management · Closed-Loop Forecast, Detection & Optimization",
  },
  "/overview": {
    title: "Campus Energy Overview",
    subtitle: "Campus KPIs, building totals, energy trends, and model evaluation",
  },
  "/rooms": {
    title: "Room Monitoring",
    subtitle: "Room-level schedules, equipment inventory, and simulated consumption",
  },
  "/campus-3d": {
    title: "3D Campus Digital Twin",
    subtitle: "Interactive 3-building simulation with anonymous dataset occupancy dots (B01–B03 · R001–R050)",
  },
  "/forecast": {
    title: "Load Forecast",
    subtitle: "LightGBM demand predictions with uncertainty bands and Bengaluru weather",
  },
  "/anomalies": {
    title: "Anomaly & Wastage Centre",
    subtitle: "Schedule rules, prediction residuals, Isolation Forest scores, and SHAP explanations",
  },
  "/optimization": {
    title: "Schedule Optimization",
    subtitle: "OR-Tools CP-SAT ON/OFF schedules with comfort constraints and plain-language advice",
  },
  "/what-if": {
    title: "What-If Digital Twin",
    subtitle: "Test policy, occupancy, temperature, and tariff scenarios interactively",
  },
  "/student-impact": {
    title: "VTU Student Green Points (100-Point Tracker)",
    subtitle: "Voluntary sustainability blogs, DeepSeek instant review, College Recommendation List & activity claims",
  },
};

function DashboardShell() {
  const location = useLocation();
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [weather, setWeather] = useState(null);
  const [dataSource, setDataSource] = useState("mock");

  useEffect(() => {
    getWeather()
      .then((res) => {
        setWeather(res.data);
        setDataSource(res.source);
      })
      .catch(() => {});
  }, []);

  const handleSourceChange = useCallback((source) => {
    if (source) setDataSource(source);
  }, []);

  const meta = PAGE_META[location.pathname] || PAGE_META["/"];

  return (
    <div className="app-shell">
      <Sidebar isOpen={sidebarOpen} onClose={() => setSidebarOpen(false)} />

      <div className="main-area">
        <Header
          title={meta.title}
          subtitle={meta.subtitle}
          weather={weather}
          dataSource={dataSource}
          onOpenMenu={() => setSidebarOpen(true)}
        />

        <main className="page-content">
          <Routes>
            <Route path="/" element={<LandingPage onSourceChange={handleSourceChange} />} />
            <Route path="/overview" element={<OverviewPage onSourceChange={handleSourceChange} />} />
            <Route path="/rooms" element={<RoomMonitoringPage onSourceChange={handleSourceChange} />} />
            <Route
              path="/campus-3d"
              element={
                <Suspense fallback={<LoadingSpinner label="Loading 3D Campus Twin..." />}>
                  <Campus3DPage />
                </Suspense>
              }
            />
            <Route path="/forecast" element={<ForecastPage onSourceChange={handleSourceChange} />} />
            <Route path="/anomalies" element={<AnomaliesPage onSourceChange={handleSourceChange} />} />
            <Route path="/optimization" element={<OptimizationPage onSourceChange={handleSourceChange} />} />
            <Route path="/what-if" element={<WhatIfPage onSourceChange={handleSourceChange} />} />
            <Route
              path="/student-impact"
              element={<StudentContributionsPage onSourceChange={handleSourceChange} />}
            />
          </Routes>
        </main>

        <Footer />
      </div>
    </div>
  );
}

export default function App() {
  return (
    <BrowserRouter>
      <DashboardShell />
    </BrowserRouter>
  );
}
