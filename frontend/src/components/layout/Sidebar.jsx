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
  GraduationCap,
  ExternalLink,
} from "lucide-react";

import { getVtuPortalUrl } from "../../api/client";

const VTU_PORTAL_URL = getVtuPortalUrl();

const NAV_GROUPS = [
  {
    title: "Campus Twin",
    items: [
      { to: "/", label: "Portal Home", icon: Home },
      { to: "/overview", label: "Campus Overview", icon: LayoutDashboard },
      { to: "/rooms", label: "Room Monitoring", icon: Building2 },
      { to: "/campus-3d", label: "3D Campus Twin", icon: Box },
    ],
  },
  {
    title: "Forecast & Control",
    items: [
      { to: "/forecast", label: "Load Forecast", icon: TrendingUp },
      { to: "/anomalies", label: "Anomaly Centre", icon: AlertTriangle },
      { to: "/optimization", label: "Optimization", icon: CalendarClock },
      { to: "/what-if", label: "What-If Twin", icon: SlidersHorizontal },
    ],
  },
  {
    title: "Community & Credits",
    items: [
      { externalUrl: VTU_PORTAL_URL, label: "VTU Student Points", icon: GraduationCap },
    ],
  },
];

export default function Sidebar({ isOpen, onClose }) {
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
            <Zap size={19} />
          </div>
          <div>
            <div className="brand-title">CampusPulse</div>
            <div className="brand-sub">CODERED’26 · Track 5 PS9</div>
          </div>
        </div>

        <nav className="nav-list" aria-label="Primary Navigation">
          {NAV_GROUPS.map((group) => (
            <React.Fragment key={group.title}>
              <div className="nav-section-label">{group.title}</div>
              {group.items.map((item) => {
                const Icon = item.icon;
                if (item.externalUrl) {
                  return (
                    <a
                      key={item.label}
                      href={item.externalUrl}
                      target="_blank"
                      rel="noreferrer"
                      onClick={onClose}
                      className="nav-link"
                      title="Opens dedicated CMRIT VTU Student Portal on localhost:5174"
                    >
                      <Icon size={17} />
                      <span style={{ flex: 1 }}>{item.label}</span>
                      <ExternalLink size={13} style={{ opacity: 0.65 }} />
                    </a>
                  );
                }
                return (
                  <NavLink
                    key={item.to}
                    to={item.to}
                    end={item.to === "/"}
                    onClick={onClose}
                    className={({ isActive }) => `nav-link ${isActive ? "active" : ""}`}
                  >
                    <Icon size={17} />
                    <span>{item.label}</span>
                  </NavLink>
                );
              })}
            </React.Fragment>
          ))}
        </nav>

        <div className="sidebar-footer">
          <div>
            <strong style={{ color: "#133a2b" }}>Team GLITCH</strong>
          </div>
          <div>3 Buildings · 50 Virtual Rooms</div>
          <div>Closed-Loop Smart Campus Twin</div>
        </div>
      </aside>
    </>
  );
}
