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
  Leaf,
} from "lucide-react";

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
];

export default function Sidebar({ isOpen, onClose }) {
  return (
    <>
      <aside className="sidebar">
        <div className="sidebar-brand">
          <Leaf size={23} strokeWidth={2.7} />
          <div className="brand-title">CampusPulse</div>
        </div>

        <nav className="nav-list" aria-label="Primary Navigation">
          {NAV_GROUPS.flatMap((group) => group.items).map((item) => {
                return (
                  <NavLink
                    key={item.to}
                    to={item.to}
                    end={item.to === "/"}
                    className={({ isActive }) => `nav-link ${isActive ? "active" : ""}`}
                  >
                    <span>{item.label}</span>
                  </NavLink>
                );
          })}
        </nav>

      </aside>
    </>
  );
}
