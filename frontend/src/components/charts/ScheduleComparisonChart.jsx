import React, { useState } from "react";
import Plot, { BASE_PLOT_CONFIG, BASE_PLOT_LAYOUT } from "./PlotlyPlot";

const DAY_NAMES = {
  1: "Mon",
  2: "Tue",
  3: "Wed",
  4: "Thu",
  5: "Fri",
  6: "Sat",
  7: "Sun",
};

function buildHalfHourSlots() {
  const slots = [];
  for (let h = 0; h < 24; h += 1) {
    for (let m = 0; m < 60; m += 30) {
      slots.push(`${String(h).padStart(2, "0")}:${String(m).padStart(2, "0")}`);
    }
  }
  return slots;
}

const HALF_HOUR_SLOTS = buildHalfHourSlots();

function toMinutes(timeStr) {
  const parts = String(timeStr || "00:00:00").split(":");
  return Number(parts[0]) * 60 + Number(parts[1] || 0);
}

export default function ScheduleComparisonChart({ schedules = [] }) {
  const [selectedTime, setSelectedTime] = useState("09:00");

  if (!schedules.length) {
    return (
      <p className="card-desc">
        No equipment schedules returned (see optimization status and message above).
      </p>
    );
  }

  // Group schedules by equipment row label
  const rows = schedules.map((sch) => {
    const startMins = toMinutes(sch.start_time);
    const endMins = toMinutes(sch.end_time);
    const daysText = (sch.weekdays || []).map((d) => DAY_NAMES[d] || d).join(", ");
    const label = `${sch.room_id} · ${sch.equipment_id}`;

    const z = HALF_HOUR_SLOTS.map((slotStr) => {
      const slotM = toMinutes(slotStr);
      return slotM >= startMins && slotM < endMins ? 1 : 0;
    });
    const hover = HALF_HOUR_SLOTS.map((slotStr, idx) => {
      const state = z[idx] === 1 ? "ON" : "OFF";
      return `${label} @ ${slotStr} · ${state} (${sch.start_time.slice(0, 5)}–${sch.end_time.slice(
        0,
        5
      )}, ${daysText || "All"})`;
    });

    return { label, sch, z, hover, daysText };
  });

  const selectedSlotIdx = HALF_HOUR_SLOTS.indexOf(selectedTime);

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "14px" }}>
      <div className="chart-subbar">
        <span style={{ fontSize: "0.82rem" }}>
          <strong style={{ color: "#15803d" }}>Green cells:</strong> Recommended equipment ON window ·{" "}
          <strong>Grey cells:</strong> Scheduled OFF
        </span>
        <label style={{ fontSize: "0.82rem", display: "flex", alignItems: "center", gap: "8px" }}>
          <span>Inspect 30-Min Slot:</span>
          <select
            value={selectedTime}
            onChange={(e) => setSelectedTime(e.target.value)}
            style={{ padding: "5px 10px", fontSize: "0.8rem" }}
          >
            {HALF_HOUR_SLOTS.map((t) => (
              <option key={t} value={t}>
                {t}
              </option>
            ))}
          </select>
        </label>
      </div>

      {selectedSlotIdx >= 0 && (
        <div
          style={{
            display: "flex",
            gap: "10px",
            flexWrap: "wrap",
            padding: "10px 14px",
            borderRadius: "12px",
            background: "#eaf7f0",
            border: "1px solid #9dd8b8",
            fontSize: "0.82rem",
          }}
        >
          <strong>@ {selectedTime} IST:</strong>
          {rows.map((r) => (
            <span key={r.label} className={r.z[selectedSlotIdx] ? "badge badge-ok" : "badge badge-low"}>
              {r.sch.equipment_id}: {r.z[selectedSlotIdx] ? "ON" : "OFF"}
            </span>
          ))}
        </div>
      )}

      <Plot
        data={[
          {
            type: "heatmap",
            x: HALF_HOUR_SLOTS,
            y: rows.map((r) => r.label),
            z: rows.map((r) => r.z),
            text: rows.map((r) => r.hover),
            hoverinfo: "text",
            colorscale: [
              [0, "#e2e8f0"],
              [1, "#22c55e"],
            ],
            showscale: false,
            xgap: 2,
            ygap: 5,
          },
        ]}
        layout={{
          ...BASE_PLOT_LAYOUT,
          height: Math.max(220, rows.length * 42 + 80),
          margin: { t: 16, r: 24, b: 48, l: 175 },
          hovermode: "closest",
          xaxis: { title: "30-Min Slots (00:00–23:30 Asia/Kolkata)", nticks: 12 },
          yaxis: { automargin: true },
        }}
        config={BASE_PLOT_CONFIG}
        useResizeHandler
        onClick={(ev) => {
          const pt = ev?.points?.[0];
          if (pt?.x) setSelectedTime(pt.x);
        }}
        style={{ width: "100%", height: `${Math.max(220, rows.length * 42 + 80)}px` }}
      />

      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Room</th>
              <th>Equipment</th>
              <th>Recommended ON Window</th>
              <th>Active Days</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r, idx) => (
              <tr key={`${r.label}-${idx}`}>
                <td className="mono">{r.sch.room_id}</td>
                <td>{r.sch.equipment_id}</td>
                <td className="mono">
                  {String(r.sch.start_time).slice(0, 5)} – {String(r.sch.end_time).slice(0, 5)}
                </td>
                <td>{r.daysText || "—"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
