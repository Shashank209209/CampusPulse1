import React from "react";
import { NavLink } from "react-router-dom";
import {
  Home,
  LayoutDashboard,
  Building2,
  TrendingUp,
  AlertTriangle,
  CalendarClock,
  SlidersHorizontal,
  Zap,
  Box,
} from "lucide-react";
import roomsMock from "../../mocks/rooms.json";

const NAV_ITEMS = [
  { to: "/", label: "Portal Home", icon: Home },
  { to: "/overview", label: "Campus Overview", icon: LayoutDashboard },
  { to: "/rooms", label: "Room Monitoring", icon: Building2 },
  { to: "/campus-3d", label: "3D Campus Twin", icon: Box },
  { to: "/forecast", label: "Load Forecast", icon: TrendingUp },
  { to: "/anomalies", label: "Anomaly Centre", icon: AlertTriangle },
  { to: "/optimization", label: "Optimization", icon: CalendarClock },
  { to: "/what-if", label: "What-If Twin", icon: SlidersHorizontal },
];

export default function Sidebar({ isOpen, onClose, dataSource = "mock" }) {
  const roomCount = dataSource === "live" ? 50 : roomsMock.rooms.length;
  const roomLabel = dataSource === "live" ? "Virtual Rooms" : "Illustrative Mock Rooms";
  return (
    <>
      <div
        className={`sidebar-backdrop ${isOpen ? "open" : ""}`}
        onClick={onClose}
        aria-hidden="true"
      />
      <aside className={`sidebar ${isOpen ? "open" : ""}`}>
        <div className="sidebar-brand">
          <div className="brand-icon">
            <Zap size={20} />
          </div>
          <div>
            <div className="brand-title">CampusPulse</div>
            <div className="brand-sub">CODERED’26 · Track 5 PS9</div>
          </div>
        </div>

        <nav className="nav-list" aria-label="Primary Navigation">
          {NAV_ITEMS.map(({ to, label, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              end={to === "/"}
              onClick={onClose}
              className={({ isActive }) => `nav-link ${isActive ? "active" : ""}`}
            >
              <Icon size={18} />
              <span>{label}</span>
            </NavLink>
          ))}
        </nav>

        <div className="sidebar-footer">
          <div>
            <strong style={{ color: "#133a2b" }}>Team GLITCH</strong>
          </div>
          <div>3 Buildings · {roomCount} {roomLabel}</div>
          <div>Closed-Loop Smart Campus Twin</div>
        </div>
      </aside>
    </>
  );
}
