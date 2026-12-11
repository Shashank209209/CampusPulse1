import axios from "axios";

const baseURL = import.meta.env.VITE_API_BASE_URL ?? "";
const allowMockFallback = import.meta.env.VITE_USE_MOCK_FALLBACK !== "false";

export const apiClient = axios.create({
  baseURL,
  // The initial campus summary can take tens of seconds while the CSV is aggregated.
  timeout: 60000,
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
  // Timeouts can mean a valid cold dataset request is still running; do not mask them with mock data.
  if (err?.code === "ECONNABORTED" || err?.code === "ETIMEDOUT" || err?.code === "ERR_CANCELED") {
    return false;
  }
  // Network error or proxy 502/504 when backend isn't running.
  if (!err?.response) return true;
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
