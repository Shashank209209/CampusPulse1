import React, { useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  ArrowRight,
  Box,
  CalendarClock,
  Pause,
  Play,
  ShieldCheck,
  SkipBack,
  SkipForward,
  Sparkles,
  Users,
  Zap,
} from "lucide-react";
import campus3dData from "../data/campus3d_dataset.json";
import Campus3DScene from "../components/three/Campus3DScene";
import KpiCard from "../components/common/KpiCard";
import { getRecommendations } from "../api/endpoints";

export default function Campus3DPage() {
  const navigate = useNavigate();
  const days = campus3dData.days || [];
  const rooms = campus3dData.rooms || [];

  const [dayIndex, setDayIndex] = useState(0);
  const [slotIndex, setSlotIndex] = useState(20);
  const [playing, setPlaying] = useState(false);
  const [speedMs, setSpeedMs] = useState(700);
  const [cameraPreset, setCameraPreset] = useState("campus");
  const [selectedRoomId, setSelectedRoomId] = useState(rooms[0]?.id || "R001");
  const [showDots, setShowDots] = useState(true);
  const [highlightAnomalies, setHighlightAnomalies] = useState(true);
  const [previewOptimized, setPreviewOptimized] = useState(false);
  const [aiAdvice, setAiAdvice] = useState(null);
  const [aiLoading, setAiLoading] = useState(false);

  useEffect(() => {
    setAiAdvice(null);
  }, [selectedRoomId]);

  const activeDay = days[dayIndex] || days[0];
  const slots = activeDay?.slots || [];
  const slotData = slots[slotIndex] || slots[0];

  useEffect(() => {
    if (!playing || !slots.length) return undefined;
    const timer = setInterval(() => {
      setSlotIndex((prev) => (prev + 1) % slots.length);
    }, speedMs);
    return () => clearInterval(timer);
  }, [playing, speedMs, slots.length]);

  const slotMetrics = useMemo(() => {
    if (!slotData?.r) {
      return { totalOcc: 0, totalObs: 0, totalNorm: 0, anomalyRooms: 0, optSaved: 0 };
    }
    let totalOcc = 0;
    let totalObs = 0;
    let totalNorm = 0;
    let anomalyRooms = 0;
    let optSaved = 0;

    slotData.r.forEach((tuple) => {
      if (!tuple) return;
      const [occ, , sched, obs, norm, anom] = tuple;
      totalOcc += occ;
      totalObs += obs;
      totalNorm += norm;
      const excess = Math.max(0, obs - norm);
      const isWaste = anom === 1 || excess > 0.25;
      if (isWaste) {
        anomalyRooms += 1;
        if (previewOptimized && occ === 0 && sched === 0) {
          optSaved += excess;
        }
      }
    });

    return {
      totalOcc,
      totalObs: Number(Math.max(0, totalObs - optSaved).toFixed(2)),
      rawObs: Number(totalObs.toFixed(2)),
      totalNorm: Number(totalNorm.toFixed(2)),
      anomalyRooms,
      optSaved: Number(optSaved.toFixed(2)),
    };
  }, [slotData, previewOptimized]);

  const selectedIdx = rooms.findIndex((r) => r.id === selectedRoomId);
  const selectedRoom = selectedIdx >= 0 ? rooms[selectedIdx] : rooms[0];
  const selectedTuple = selectedIdx >= 0 ? slotData?.r?.[selectedIdx] : null;

  const fetchRoomAdvice = async () => {
    if (!selectedRoom?.id) return;
    setAiLoading(true);
    try {
      const res = await getRecommendations({ room_id: selectedRoom.id });
      const rec = (res.data?.recommendations || [])[0] || null;
      setAiAdvice(
        rec
          ? {
              text: rec.recommendation_text,
              reason: rec.reason,
              isDeepSeek: (res.data?.message || "").includes("DeepSeek"),
            }
          : { text: "No recommendation returned for this room.", reason: "", isDeepSeek: false }
      );
    } catch (err) {
      setAiAdvice({ text: err.message || "Unable to fetch advice.", reason: "", isDeepSeek: false });
    } finally {
      setAiLoading(false);
    }
  };

  return (
    <>
      <div className="card">
        <div className="inline-controls-strip">
          <div className="toolbar">
            <select
              aria-label="Dataset Day"
              value={dayIndex}
              onChange={(e) => {
                setDayIndex(Number(e.target.value));
                setPlaying(false);
              }}
            >
              {days.map((d, idx) => (
                <option key={d.date} value={idx}>
                  {d.date} — {d.label}
                </option>
              ))}
            </select>

            <div className="btn-group" role="group" aria-label="Camera Views">
              {[
                ["campus", "Full Campus"],
                ["B01", "B01"],
                ["B02", "B02"],
                ["B03", "B03"],
                ["top", "Top Plan"],
              ].map(([key, label]) => (
                <button
                  key={key}
                  type="button"
                  className={cameraPreset === key ? "active" : ""}
                  onClick={() => setCameraPreset(key)}
                >
                  {label}
                </button>
              ))}
            </div>
          </div>

          <span className="badge badge-ok">
            <ShieldCheck size={13} />
            <span>Anonymous Aggregate Dots Only</span>
          </span>
        </div>

        <div className="inline-controls-strip">
          <div className="toolbar">
            <button
              type="button"
              className="btn-sih-primary"
              onClick={() => setPlaying((p) => !p)}
            >
              {playing ? <Pause size={15} /> : <Play size={15} />}
              <span>{playing ? "Pause" : "Play Day"}</span>
            </button>

            <button
              type="button"
              className="btn"
              onClick={() => setSlotIndex((i) => (i - 1 + slots.length) % slots.length)}
              aria-label="Previous 30 minutes"
            >
              <SkipBack size={15} />
            </button>
            <button
              type="button"
              className="btn"
              onClick={() => setSlotIndex((i) => (i + 1) % slots.length)}
              aria-label="Next 30 minutes"
            >
              <SkipForward size={15} />
            </button>

            <select
              value={speedMs}
              onChange={(e) => setSpeedMs(Number(e.target.value))}
              aria-label="Playback Speed"
            >
              <option value={1000}>1x Speed</option>
              <option value={500}>2x Speed</option>
              <option value={250}>4x Speed</option>
            </select>
          </div>

          <div style={{ flex: "1 1 280px", display: "flex", alignItems: "center", gap: "12px" }}>
            <span className="badge badge-ok mono" style={{ minWidth: "88px", justifyContent: "center" }}>
              {slotData?.time || "00:00"} IST
            </span>
            <input
              type="range"
              min="0"
              max={Math.max(0, slots.length - 1)}
              value={slotIndex}
              onChange={(e) => setSlotIndex(Number(e.target.value))}
            />
          </div>
        </div>

        <div className="toolbar" style={{ justifyContent: "space-between", fontSize: "0.82rem" }}>
          <div className="toolbar" style={{ gap: "16px" }}>
            <label className="control-inline" style={{ cursor: "pointer", fontWeight: 500 }}>
              <input
                type="checkbox"
                checked={showDots}
                onChange={(e) => setShowDots(e.target.checked)}
              />
              <span>Show Student Dots (1 dot = 1 occupant)</span>
            </label>

            <label className="control-inline" style={{ cursor: "pointer", fontWeight: 500 }}>
              <input
                type="checkbox"
                checked={highlightAnomalies}
                onChange={(e) => setHighlightAnomalies(e.target.checked)}
              />
              <span>Highlight Waste Rooms (Amber)</span>
            </label>

            <button
              type="button"
              className={`btn-filter-pill ${previewOptimized ? "active" : ""}`}
              onClick={() => setPreviewOptimized((v) => !v)}
            >
              <Sparkles size={13} />
              <span>
                {previewOptimized ? "Empty-Room Cutoff: ON" : "Preview Empty-Room Cutoff"}
              </span>
            </button>
          </div>

          <span className="card-desc">
            Temp: <strong>{slotData?.out_c ?? "—"}°C</strong> ({slotData?.rh ?? "—"}% RH)
          </span>
        </div>
      </div>

      <div className="grid-kpi-3">
        <KpiCard
          label="Active Campus Students"
          value={slotMetrics.totalOcc.toLocaleString()}
          subtitle={`Aggregate dots rendered at ${slotData?.time || "—"} IST`}
          icon={Users}
          tone="teal"
        />
        <KpiCard
          label={previewOptimized ? "Optimized Slot Energy" : "Simulated Slot Energy"}
          value={`${slotMetrics.totalObs} kWh`}
          subtitle={`Normal baseline: ${slotMetrics.totalNorm} kWh`}
          icon={Zap}
          tone="blue"
        />
        <KpiCard
          label="Flagged / Excess Rooms"
          value={previewOptimized ? "0 (Empty Cut)" : slotMetrics.anomalyRooms}
          subtitle={
            previewOptimized
              ? `Saved ${slotMetrics.optSaved} kWh in empty rooms`
              : "Rooms glowing amber at this slot"
          }
          icon={Box}
          tone={previewOptimized ? "green" : "amber"}
        />
      </div>

      <div className="campus3d-grid">
        <div className="card" style={{ padding: "12px" }}>
          <Campus3DScene
            rooms={rooms}
            slotData={slotData}
            selectedRoomId={selectedRoomId}
            onSelectRoom={setSelectedRoomId}
            cameraPreset={cameraPreset}
            showDots={showDots}
            highlightAnomalies={highlightAnomalies}
            previewOptimized={previewOptimized}
          />
        </div>

        <div className="card" style={{ display: "flex", flexDirection: "column", gap: "12px" }}>
          <div className="card-header" style={{ marginBottom: "2px" }}>
            <div>
              <h2 className="card-title">Room 3D Inspector</h2>
              <p className="card-desc">Click any 3D block or choose below</p>
            </div>
            <select
              value={selectedRoomId}
              onChange={(e) => setSelectedRoomId(e.target.value)}
              style={{ height: "34px", fontSize: "0.8rem" }}
            >
              {rooms.map((r) => (
                <option key={r.id} value={r.id}>
                  {r.id} ({r.b})
                </option>
              ))}
            </select>
          </div>

          {selectedRoom && selectedTuple && (
            <>
              <div className="sub-tile">
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "8px" }}>
                  <strong style={{ fontSize: "1.02rem" }} className="mono">
                    {selectedRoom.id}
                  </strong>
                  <span className={selectedTuple[5] ? "badge badge-medium" : "badge badge-ok"}>
                    {selectedTuple[5]
                      ? `Anomaly: ${selectedTuple[6] || "flagged"}`
                      : selectedTuple[2]
                        ? "Class Scheduled"
                        : "Idle Normal"}
                  </span>
                </div>
                <div className="card-desc" style={{ marginTop: "4px" }}>
                  Building {selectedRoom.b} · {selectedRoom.t.replace("_", " ")} · Rated{" "}
                  {selectedRoom.kw} kW
                </div>
              </div>

              <div className="grid-2" style={{ gap: "10px" }}>
                <div className="sub-tile">
                  <div className="card-desc">Student Dots</div>
                  <div className="num" style={{ fontWeight: 800, fontSize: "1.1rem" }}>
                    {selectedTuple[0]} / {selectedRoom.cap}
                  </div>
                </div>
                <div className="sub-tile">
                  <div className="card-desc">Indoor Temp</div>
                  <div className="num" style={{ fontWeight: 800, fontSize: "1.1rem" }}>{selectedTuple[7]}°C</div>
                </div>
                <div className="sub-tile">
                  <div className="card-desc">Observed Draw</div>
                  <div className="num" style={{ fontWeight: 800, fontSize: "1.1rem" }}>{selectedTuple[3]} kWh</div>
                </div>
                <div className="sub-tile">
                  <div className="card-desc">Normal Target</div>
                  <div className="num" style={{ fontWeight: 800, fontSize: "1.1rem", color: "#15803d" }}>
                    {selectedTuple[4]} kWh
                  </div>
                </div>
              </div>

              <div style={{ fontSize: "0.8rem", color: "var(--text-secondary)", lineHeight: 1.5 }}>
                <strong>AC Active:</strong> {selectedTuple[8]} ·{" "}
                <strong>Expected Occ:</strong> {selectedTuple[1]} ·{" "}
                <strong>Excess:</strong>{" "}
                <span className="mono">{Math.max(0, selectedTuple[3] - selectedTuple[4]).toFixed(3)} kWh</span>
              </div>

              {aiAdvice && (
                <div className="sub-tile" style={{ borderColor: "#86efac", fontSize: "0.79rem", lineHeight: 1.45 }}>
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "4px" }}>
                    <strong>{aiAdvice.isDeepSeek ? "DeepSeek AI Advice" : "Advisory Guidance"}</strong>
                    <span className="badge badge-ok">
                      {aiAdvice.isDeepSeek ? "DeepSeek" : "Fallback"}
                    </span>
                  </div>
                  <div style={{ color: "#133a2b" }}>{aiAdvice.text}</div>
                  {aiAdvice.reason && <div className="card-desc" style={{ marginTop: "4px" }}>{aiAdvice.reason}</div>}
                </div>
              )}

              <div style={{ display: "flex", flexDirection: "column", gap: "8px", marginTop: "auto" }}>
                <button
                  type="button"
                  className="btn-sih-primary"
                  onClick={fetchRoomAdvice}
                  disabled={aiLoading}
                >
                  <Sparkles size={14} />
                  <span>{aiLoading ? "Fetching AI Advice..." : `Get AI Advice (${selectedRoom.id})`}</span>
                </button>
                <div className="grid-2" style={{ gap: "8px" }}>
                  <button
                    type="button"
                    className="btn-sih-pill"
                    onClick={() => navigate(`/optimization?room=${encodeURIComponent(selectedRoom.id)}`)}
                  >
                    <CalendarClock size={14} />
                    <span>Optimize</span>
                  </button>
                  <button
                    type="button"
                    className="btn-sih-navy"
                    onClick={() => navigate(`/anomalies?room=${encodeURIComponent(selectedRoom.id)}`)}
                  >
                    <span>Anomalies</span>
                    <ArrowRight size={14} />
                  </button>
                </div>
              </div>
            </>
          )}
        </div>
      </div>
    </>
  );
}
