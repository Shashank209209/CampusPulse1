import React from "react";
import { AlertTriangle, Info, RefreshCw } from "lucide-react";

export default function ErrorBanner({ message, variant = "error", onRetry }) {
  if (!message) return null;

  const isWarn = variant === "warn";
  return (
    <div className={isWarn ? "warn-banner" : "error-banner"} role="alert">
      <div style={{ display: "flex", alignItems: "center", gap: "8px" }}>
        {isWarn ? <Info size={16} /> : <AlertTriangle size={16} />}
        <span>{message}</span>
      </div>
      {onRetry && (
        <button type="button" className="btn" onClick={onRetry}>
          <RefreshCw size={14} />
          <span>Retry</span>
        </button>
      )}
    </div>
  );
}
