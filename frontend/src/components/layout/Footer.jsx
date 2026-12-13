import React from "react";
import { ShieldCheck } from "lucide-react";

export default function Footer() {
  return (
    <footer className="app-footer">
      <div className="app-footer-inner">
        <div style={{ display: "flex", alignItems: "center", gap: "8px" }}>
          <ShieldCheck size={15} color="#16a34a" style={{ flexShrink: 0 }} />
          <span>
            <strong>Privacy &amp; Responsible AI:</strong> Aggregate scheduled occupancy only — no
            individual tracking or identification. Comfort rules enforced in CP-SAT.
          </span>
        </div>
        <div>
          ASHRAE GEPIII external evaluation not performed ·{" "}
          <a
            href="https://open-meteo.com/"
            target="_blank"
            rel="noreferrer"
            style={{ color: "#15803d", fontWeight: 600 }}
          >
            Weather by Open-Meteo.com
          </a>{" "}
          (
          <a
            href="https://creativecommons.org/licenses/by/4.0/"
            target="_blank"
            rel="noreferrer"
            style={{ color: "#15803d", fontWeight: 600 }}
          >
            CC BY 4.0
          </a>
          ) · Asia/Kolkata
        </div>
      </div>
    </footer>
  );
}
