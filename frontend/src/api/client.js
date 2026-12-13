import axios from "axios";

function normalizeBaseUrl(raw = "") {
  const trimmed = String(raw).trim().replace(/\/+$/, "");
  if (!trimmed) return "";
  if (/^https?:\/\//i.test(trimmed) || trimmed.startsWith("/")) return trimmed;
  return /^(localhost|127\.0\.0\.1)(:\d+)?$/i.test(trimmed)
    ? `http://${trimmed}`
    : `https://${trimmed}`;
}

const baseURL = normalizeBaseUrl(import.meta.env.VITE_API_BASE_URL ?? "");
const allowMockFallback = import.meta.env.VITE_USE_MOCK_FALLBACK !== "false";

export function resolveApiUrl(path = "") {
  if (!path) return "";
  if (/^https?:\/\//i.test(path)) return path;
  const trimmedBase = String(baseURL).replace(/\/+$/, "");
  if (!trimmedBase) return path;
  return `${trimmedBase}${path.startsWith("/") ? path : `/${path}`}`;
}

function isLocalHostname() {
  if (typeof window === "undefined") return true;
  const host = window.location.hostname;
  return host === "localhost" || host === "127.0.0.1" || host === "::1";
}

export function getVtuPortalUrl() {
  const configured = normalizeBaseUrl(import.meta.env.VITE_VTU_PORTAL_URL ?? "");
  if (configured) return configured;
  return isLocalHostname() ? "http://localhost:5174" : "/vtu/";
}

export function getMainPortalUrl() {
  const configured = normalizeBaseUrl(import.meta.env.VITE_MAIN_APP_URL ?? "");
  if (configured) return configured;
  return isLocalHostname() ? "http://localhost:5173" : "/";
}

export const apiClient = axios.create({
  baseURL,
  // Cold anomaly scans can take >60s on constrained cloud instances; keep generous headroom.
  timeout: 120000,
  headers: {
    Accept: "application/json",
    "Content-Type": "application/json",
  },
});

export function extractErrorMessage(err) {
  const apiErr = err?.response?.data?.error;
  if (apiErr) {
    if (Array.isArray(apiErr.details) && apiErr.details.length) {
      const detailText = apiErr.details
        .map((d) => `${(d.location || []).join(".")}: ${d.message}`)
        .join("; ");
      return `${apiErr.message} (${detailText})`;
    }
    return apiErr.message || apiErr.code || "Backend API error";
  }
  if (err?.response?.data?.detail) {
    return typeof err.response.data.detail === "string"
      ? err.response.data.detail
      : JSON.stringify(err.response.data.detail);
  }
  if (err?.message) return err.message;
  return "Unable to reach CampusPulse backend API.";
}

function isBackendUnreachable(err) {
  // Network error, static SPA HTML fallback on unmounted /api, proxy 502/504, or timeout
  if (err?.isUnreachable || !err?.response) return true;
  return err.response.status === 502 || err.response.status === 504;
}

/**
 * Calls the FastAPI backend first and maps response into a frontend view model.
 * Only falls back to mock data when the backend is genuinely unreachable (offline);
 * HTTP 404/422/500/503 responses from a running backend surface cleanly as errors.
 */
export async function requestWithAdapter(
  apiCall,
  adapter,
  fallbackFactory,
  options = {}
) {
  const { forceLive = false } = options;

  try {
    const response = await apiCall();
    const payload = response?.data;
    const contentType = String(response?.headers?.["content-type"] || "");
    if (typeof payload === "string" || contentType.includes("text/html")) {
      const htmlErr = new Error("Backend API is not mounted on this static host.");
      htmlErr.isUnreachable = true;
      throw htmlErr;
    }
    return {
      data: adapter ? adapter(payload) : payload,
      source: "live",
      warning: null,
    };
  } catch (err) {
    if (!allowMockFallback || forceLive || !isBackendUnreachable(err)) {
      const wrapped = new Error(extractErrorMessage(err));
      wrapped.status = err?.response?.status;
      wrapped.code = err?.response?.data?.error?.code;
      throw wrapped;
    }

    return {
      data: fallbackFactory(),
      source: "mock",
      warning: `FastAPI backend offline (${extractErrorMessage(err)}). Showing offline mock data.`,
    };
  }
}
