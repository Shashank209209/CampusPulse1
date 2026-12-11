import React from "react";

const TONE_MAP = {
  teal: { bg: "#dcfce7", color: "#15803d" },
  blue: { bg: "#e0f2fe", color: "#0369a1" },
  amber: { bg: "#fef3c7", color: "#b45309" },
  red: { bg: "#fee2e2", color: "#b91c1c" },
  green: { bg: "#d1fae5", color: "#047857" },
};

export default function KpiCard({ label, value, subtitle, icon: Icon, tone = "teal" }) {
  const style = TONE_MAP[tone] || TONE_MAP.teal;

  return (
    <div className="kpi-card">
      <div className="kpi-top">
        <span className="kpi-label">{label}</span>
        {Icon && (
          <div className="kpi-icon" style={{ backgroundColor: style.bg, color: style.color }}>
            <Icon size={17} />
          </div>
        )}
      </div>
      <div className="kpi-value">{value}</div>
      {subtitle && <div className="kpi-sub">{subtitle}</div>}
    </div>
  );
}
