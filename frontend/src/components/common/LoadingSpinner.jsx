import React from "react";
import { Loader2 } from "lucide-react";

export default function LoadingSpinner({ label = "Loading campus telemetry..." }) {
  return (
    <div className="spinner-box" role="status" aria-live="polite">
      <Loader2 size={28} className="spin" color="#0d9488" />
      <span>{label}</span>
    </div>
  );
}
