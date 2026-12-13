import { apiClient, requestWithAdapter } from "./client";
import overviewMock from "../mocks/overview.json";
import roomsMock from "../mocks/rooms.json";
import forecastMock from "../mocks/forecast.json";
import anomaliesMock from "../mocks/anomalies.json";
import optimizationMock from "../mocks/optimization.json";

const EQUIPMENT_COUNT_KEYS = {
  air_conditioner: "num_ac",
  ac: "num_ac",
  fan: "num_fans",
  fans: "num_fans",
  light_fixture: "num_lights",
  light: "num_lights",
  lights: "num_lights",
  computer: "num_computers",
  computers: "num_computers",
  projector: "num_projectors",
  projectors: "num_projectors",
};

const inFlightRequests = new Map();

function whileRequestIsInFlight(key, request) {
  const existing = inFlightRequests.get(key);
  if (existing) return existing;

  const pending = Promise.resolve().then(request);
  const shared = pending.finally(() => {
    if (inFlightRequests.get(key) === shared) inFlightRequests.delete(key);
  });
  inFlightRequests.set(key, shared);
  return shared;
}

function requestKey(path, params, options) {
  return `${path}:${JSON.stringify(params ?? {})}:${options?.forceLive === true}`;
}

function normalizeRoomRecord(r) {
  const counts = {
    num_ac: null,
    num_fans: null,
    num_lights: null,
    num_computers: null,
    num_projectors: null,
  };
  let ratedKw = 0;
  let hasRated = false;

  const eqList = Array.isArray(r.equipment) ? r.equipment : [];
  eqList.forEach((eq) => {
    const key = EQUIPMENT_COUNT_KEYS[(eq.equipment_type || "").toLowerCase()];
    const installed = eq.attributes?.installed_count;
    if (key && installed !== undefined && installed !== null) {
      counts[key] = (counts[key] ?? 0) + Number(installed);
    }
    if (typeof eq.rated_power_kw === "number") {
      ratedKw += eq.rated_power_kw;
      hasRated = true;
    }
  });

  return {
    room_id: r.room_id,
    building_id: r.building_id || "Unknown",
    room_type: r.room_type || "unknown",
    capacity: r.capacity,
    energy_consumption_kwh: r.energy_consumption_kwh,
    installed_power_kw: hasRated ? Number(ratedKw.toFixed(2)) : null,
    equipment_list: eqList,
    equipment: counts,
  };
}

function summarizeEvidence(evidenceList = []) {
  let ifScore = null;
  let groundTruth = null;
  let observedKwh = null;
  let expectedKwh = null;
  const textItems = [];

  evidenceList.forEach((item) => {
    if (typeof item === "string") {
      textItems.push(item);
      return;
    }
    const desc = item.description || "";
    const lower = desc.toLowerCase();
    if (lower.includes("isolation forest") && typeof item.observed_value === "number") {
      ifScore = Number(item.observed_value.toFixed(4));
    } else if (lower.includes("ground-truth")) {
      groundTruth = item.observed_value;
    } else if (lower.includes("observed energy") && typeof item.observed_value === "number") {
      observedKwh = Number(item.observed_value.toFixed(3));
    } else if (lower.includes("normal-energy") && typeof item.expected_value === "number") {
      expectedKwh = Number(item.expected_value.toFixed(3));
    }
    const valPart =
      item.observed_value !== null && item.observed_value !== undefined
        ? `${item.observed_value}${item.unit ? ` ${item.unit}` : ""}`
        : item.expected_value !== null && item.expected_value !== undefined
          ? `${item.expected_value}${item.unit ? ` ${item.unit}` : ""}`
          : "";
    textItems.push(valPart ? `${desc}: ${valPart}` : desc);
  });

  return { ifScore, groundTruth, observedKwh, expectedKwh, textItems };
}

function classifySeverity(excessKwh, ifScore) {
  if ((excessKwh !== null && excessKwh >= 4.0) || (ifScore !== null && ifScore >= 0.08)) {
    return "high";
  }
  if ((excessKwh !== null && excessKwh >= 1.5) || (ifScore !== null && ifScore >= 0.03)) {
    return "medium";
  }
  return "low";
}

function adaptOverview(payload) {
  return {
    data_status: payload.data_status,
    message: payload.message,
    is_simulated: payload.data_status === "simulated",
    total_buildings: payload.total_buildings,
    total_rooms: payload.total_rooms,
    total_energy_consumption_kwh: payload.total_energy_consumption_kwh,
    energy_cost: payload.energy_cost,
    trend: (payload.energy_trends || []).map((pt) => ({
      timestamp: pt.timestamp,
      observed_kwh: pt.energy_kwh,
      normal_kwh: null,
    })),
  };
}

function adaptRooms(payload) {
  return {
    data_status: payload.data_status,
    message: payload.message,
    is_simulated: payload.data_status === "simulated",
    rooms: (payload.rooms || []).map(normalizeRoomRecord),
  };
}

function adaptWeather(payload) {
  return {
    data_status: payload.data_status,
    message: payload.message,
    location: payload.location || "Bengaluru, IN",
    timestamp: payload.timestamp,
    outdoor_temperature_c: payload.outdoor_temperature_c,
    humidity_percent: payload.humidity_percent,
  };
}

function adaptForecast(payload, params = {}) {
  const raw = payload.forecasts || [];
  // When room_id is omitted, backend returns per-room rows across all 50 rooms.
  // Aggregate across rooms per timestamp unless a specific room_id was requested.
  let points;
  if (params.room_id) {
    points = raw.map((pt) => ({
      timestamp: pt.forecast_timestamp,
      predicted_kwh: Number(pt.predicted_energy_kwh.toFixed(3)),
      lower_bound_kwh: pt.uncertainty_lower_kwh,
      upper_bound_kwh: pt.uncertainty_upper_kwh,
      outdoor_temperature: pt.outdoor_temperature_c ?? null,
      room_id: pt.room_id,
    }));
  } else {
    const allowedSet = params.roomIdsFilter ? new Set(params.roomIdsFilter) : null;
    const byTime = new Map();
    raw.forEach((pt) => {
      if (allowedSet && !allowedSet.has(pt.room_id)) return;
      const existing = byTime.get(pt.forecast_timestamp) || {
        timestamp: pt.forecast_timestamp,
        predicted_kwh: 0,
        lower_bound_kwh: 0,
        upper_bound_kwh: 0,
        temp_sum: 0,
        temp_count: 0,
        hasBounds: true,
        room_count: 0,
      };
      existing.predicted_kwh += pt.predicted_energy_kwh;
      if (pt.uncertainty_lower_kwh !== null && pt.uncertainty_lower_kwh !== undefined &&
          pt.uncertainty_upper_kwh !== null && pt.uncertainty_upper_kwh !== undefined) {
        existing.lower_bound_kwh += pt.uncertainty_lower_kwh;
        existing.upper_bound_kwh += pt.uncertainty_upper_kwh;
      } else {
        existing.hasBounds = false;
      }
      if (typeof pt.outdoor_temperature_c === "number" && Number.isFinite(pt.outdoor_temperature_c)) {
        existing.temp_sum += pt.outdoor_temperature_c;
        existing.temp_count += 1;
      }
      existing.room_count += 1;
      byTime.set(pt.forecast_timestamp, existing);
    });
    const calibrated = new Map((payload.campus_forecasts || []).map(pt => [pt.forecast_timestamp, pt]));
    points = Array.from(byTime.values())
      .sort((a, b) => a.timestamp.localeCompare(b.timestamp))
      .map((item) => ({
        timestamp: item.timestamp,
        predicted_kwh: Number(item.predicted_kwh.toFixed(3)),
        lower_bound_kwh: !allowedSet ? (calibrated.get(item.timestamp)?.uncertainty_lower_kwh ?? null) : null,
        upper_bound_kwh: !allowedSet ? (calibrated.get(item.timestamp)?.uncertainty_upper_kwh ?? null) : null,
        outdoor_temperature:
          item.temp_count > 0 ? Number((item.temp_sum / item.temp_count).toFixed(1)) : null,
        room_count: item.room_count,
      }));
  }

  return {
    data_status: payload.data_status,
    message: payload.message,
    is_simulated: payload.data_status === "simulated",
    room_id: payload.room_id,
    total_raw_points: raw.length,
    points,
  };
}

function adaptAnomalies(payload) {
  const incidents = (payload.anomalies || []).map((item) => {
    const parsed = summarizeEvidence(item.evidence || []);
    const computedDiff =
      parsed.observedKwh !== null && parsed.expectedKwh !== null
        ? Number(Math.max(0, parsed.observedKwh - parsed.expectedKwh).toFixed(3))
        : null;
    const avoidable =
      item.estimated_avoidable_energy_kwh !== null &&
      item.estimated_avoidable_energy_kwh !== undefined
        ? item.estimated_avoidable_energy_kwh
        : null;

    return {
      incident_id: item.incident_id,
      room_id: item.room_id,
      timestamp: item.timestamp,
      anomaly_type: item.anomaly_type,
      evidence: item.evidence || [],
      evidence_text: parsed.textItems,
      isolation_forest_score: parsed.ifScore,
      ground_truth_label: parsed.groundTruth,
      observed_kwh: parsed.observedKwh,
      expected_kwh: parsed.expectedKwh,
      estimated_avoidable_energy_kwh: avoidable,
      modeled_excess_kwh: computedDiff,
      severity: classifySeverity(avoidable ?? computedDiff, parsed.ifScore),
    };
  });

  // Sort newest / highest severity first for clean triage
  incidents.sort((a, b) => b.timestamp.localeCompare(a.timestamp));

  return {
    data_status: payload.data_status,
    message: payload.message,
    is_simulated: payload.data_status === "simulated",
    incidents,
  };
}

function adaptExplanation(payload) {
  return {
    data_status: payload.data_status,
    message: payload.message,
    explanation_id: payload.explanation_id,
    related_incident_id: payload.related_incident_id,
    related_prediction_id: payload.related_prediction_id,
    explanation_text: payload.explanation_text,
    important_features: (payload.important_features || []).map((f) => ({
      feature: f.feature,
      value: f.value,
      contribution: f.contribution,
    })),
  };
}

function adaptOptimization(payload) {
  const baseline = payload.baseline_energy_kwh;
  const optimized = payload.optimized_energy_kwh;
  const saved =
    baseline !== null && baseline !== undefined && optimized !== null && optimized !== undefined
      ? Number(Math.max(0, baseline - optimized).toFixed(4))
      : null;
  const pct =
    saved !== null && baseline > 0 ? Number(((saved / baseline) * 100).toFixed(2)) : null;

  return {
    data_status: payload.data_status,
    message: payload.message,
    optimization_status: payload.optimization_status,
    baseline_energy_kwh: baseline,
    optimized_energy_kwh: optimized,
    energy_saved_kwh: saved,
    savings_percentage: pct,
    recommended_schedules: payload.recommended_schedules || [],
  };
}

function adaptSimulation(payload) {
  const baseline = payload.comparison?.baseline_energy_kwh ?? null;
  const diff = payload.comparison?.energy_difference_kwh ?? null;
  const diffPct = payload.comparison?.difference_percent ?? null;
  const saved = diff !== null ? Number((-diff).toFixed(4)) : null;
  const savedPct = diffPct !== null ? Number((-diffPct).toFixed(2)) : null;

  return {
    data_status: payload.data_status,
    message: payload.message,
    scenario_id: payload.scenario_id,
    input_assumptions: payload.input_assumptions || {},
    simulated_energy_kwh: payload.simulated_energy_kwh,
    baseline_energy_kwh: baseline,
    energy_difference_kwh: diff,
    energy_saved_kwh: saved,
    savings_percentage: savedPct,
  };
}

function adaptSavings(payload) {
  return {
    data_status: payload.data_status,
    message: payload.message,
    energy_saved_kwh: payload.energy_saved_kwh,
    money_saved: payload.money_saved,
    co2_avoided_kg: payload.co2_avoided_kg,
    savings_percentage: payload.savings_percentage,
  };
}

function adaptRecommendations(payload) {
  return {
    data_status: payload.data_status,
    message: payload.message,
    recommendations: payload.recommendations || [],
  };
}

function adaptModelMetrics(payload) {
  return {
    data_status: payload.data_status,
    message: payload.message,
    model_name: payload.model_name || "LightGBM",
    mae: payload.mae,
    rmse: payload.rmse,
    wape: payload.wape,
    r2: payload.r2,
    anomaly_detection_metrics: payload.anomaly_detection_metrics || null,
    baseline_metrics: payload.baseline_metrics || null,
    prediction_interval_level: payload.prediction_interval_level ?? null,
    prediction_interval_halfwidth_kwh: payload.prediction_interval_halfwidth_kwh ?? null,
  };
}

// ---------------- Offline Fallback Builders ----------------
function fallbackOverview() {
  const buildings = new Set(roomsMock.rooms.map((room) => room.building_id));
  return {
    data_status: "placeholder",
    message: "Illustrative offline mock overview.",
    is_simulated: true,
    total_buildings: buildings.size,
    total_rooms: roomsMock.rooms.length,
    total_energy_consumption_kwh: overviewMock.kpis.total_observed_kwh,
    energy_cost: null,
    trend: overviewMock.trend,
  };
}

function fallbackRooms(params = {}) {
  let rooms = roomsMock.rooms.map((r) => ({
    ...r,
    energy_consumption_kwh: r.latest_observed_kwh,
    equipment_list: Object.entries(r.equipment || {}).map(([k, v]) => ({
      equipment_type: k.replace("num_", ""),
      attributes: { installed_count: v },
    })),
  }));
  if (params.building && params.building !== "ALL") {
    rooms = rooms.filter((r) => r.building_id === params.building);
  }
  if (params.room_id) {
    rooms = rooms.filter((r) => r.room_id === params.room_id);
  }
  return {
    data_status: "placeholder",
    message: "Illustrative offline mock rooms.",
    is_simulated: true,
    rooms,
  };
}

function fallbackWeather() {
  return {
    data_status: "placeholder",
    message: "Illustrative offline mock weather; these are not live Open-Meteo observations.",
    location: "Bengaluru, IN",
    timestamp: "2026-09-01T12:00:00+05:30",
    outdoor_temperature_c: 29.6,
    humidity_percent: 61.0,
  };
}

function fallbackForecast(params = {}) {
  const requestedHorizon = Number(params.horizon_hours ?? forecastMock.horizon_hours);
  const fixtureMatches = !params.room_id && requestedHorizon === forecastMock.horizon_hours;
  const points = fixtureMatches ? forecastMock.points : [];
  return {
    data_status: "placeholder",
    message: fixtureMatches
      ? "Illustrative offline campus forecast fixture (24 hours)."
      : `No illustrative offline forecast fixture is available for ${params.room_id || "the campus"} at ${requestedHorizon} hours. The bundled example covers a 24-hour campus forecast.`,
    is_simulated: true,
    room_id: params.room_id || null,
    total_raw_points: points.length,
    points,
  };
}

function fallbackAnomalies(params = {}) {
  let incidents = anomaliesMock.incidents.map((inc) => ({
    incident_id: inc.id,
    room_id: inc.room_id,
    timestamp: inc.start_timestamp,
    anomaly_type: inc.anomaly_type,
    evidence: inc.evidence.map((e) => ({ description: e })),
    evidence_text: inc.evidence,
    isolation_forest_score: Math.abs(inc.isolation_forest_score),
    ground_truth_label: "anomaly",
    observed_kwh: inc.observed_kwh,
    expected_kwh: inc.expected_kwh,
    estimated_avoidable_energy_kwh: inc.estimated_avoidable_kwh,
    modeled_excess_kwh: inc.estimated_avoidable_kwh,
    severity: inc.severity,
  }));
  if (params.room_id) {
    incidents = incidents.filter((i) => i.room_id === params.room_id);
  }
  return {
    data_status: "placeholder",
    message: "Illustrative offline mock anomalies.",
    is_simulated: true,
    incidents,
  };
}

function fallbackExplanation(id) {
  return {
    data_status: "placeholder",
    message: "SHAP explains this model output; feature contributions are not proof of cause.",
    explanation_id: id,
    related_incident_id: id,
    related_prediction_id: id,
    explanation_text: "Offline mock SHAP explanation for LightGBM normal-energy forecast.",
    important_features: [
      { feature: "class_scheduled", value: 0, contribution: -0.68 },
      { feature: "expected_occupancy", value: 0, contribution: -0.41 },
      { feature: "outdoor_temperature_c", value: 29.4, contribution: 0.22 },
      { feature: "num_ac", value: 2, contribution: 0.16 },
    ],
  };
}

function fallbackOptimizationSchedules() {
  const date = new Date(`${optimizationMock.date}T00:00:00Z`);
  const weekday = ((date.getUTCDay() + 6) % 7) + 1;
  const windows = [];
  let start = null;
  let end = null;
  const flush = () => {
    if (start !== null && end !== null) windows.push({ start, end });
    start = null;
    end = null;
  };
  const minutes = (time) => {
    const [hour, minute] = time.split(":").map(Number);
    return hour * 60 + minute;
  };
  const format = (value) =>
    `${String(Math.floor(value / 60)).padStart(2, "0")}:${String(value % 60).padStart(2, "0")}:00`;

  optimizationMock.slots.forEach((slot) => {
    const slotStart = minutes(slot.time);
    if (!slot.optimized_ac_on) {
      flush();
      return;
    }
    if (start !== null && slotStart !== end) flush();
    if (start === null) start = slotStart;
    end = slotStart + 30;
  });
  flush();

  return windows.map(({ start: windowStart, end: windowEnd }) => ({
    equipment_id: "air_conditioner",
    room_id: optimizationMock.room_id,
    start_time: format(windowStart),
    end_time: format(windowEnd),
    weekdays: [weekday],
  }));
}

function fallbackOptimization(payload = {}) {
  const roomId = payload.room_ids?.[0] || optimizationMock.room_id;
  const fixtureMatches = roomId === optimizationMock.room_id;
  return {
    data_status: "placeholder",
    message: fixtureMatches
      ? `Illustrative offline mock optimization fixture for ${optimizationMock.room_id}; no live solver ran.`
      : `No illustrative offline optimization fixture is available for ${roomId}. The bundled example covers ${optimizationMock.room_id}.`,
    optimization_status: fixtureMatches ? "completed" : "unavailable",
    baseline_energy_kwh: fixtureMatches ? optimizationMock.baseline_kwh : null,
    optimized_energy_kwh: fixtureMatches ? optimizationMock.optimized_kwh : null,
    energy_saved_kwh: fixtureMatches ? optimizationMock.energy_saved_kwh : null,
    savings_percentage: fixtureMatches ? optimizationMock.savings_pct : null,
    recommended_schedules: fixtureMatches ? fallbackOptimizationSchedules() : [],
  };
}

function fallbackSimulation(payload = {}) {
  const p = payload.parameters || {};
  const occ = Number(p.occupancy_multiplier ?? 1.0);
  const temp = Number(p.outdoor_temp_offset_c ?? 0.0);
  const acMode = p.ac_scheduling || "baseline";
  const eqMode = p.equipment_scheduling || "baseline";
  const baseline = Number((320 * (0.7 + 0.3 * occ) * (1 + temp * 0.025)).toFixed(2));
  let factor = 1.0;
  if (acMode === "off_when_unoccupied") factor -= 0.12;
  if (acMode === "class_only") factor -= 0.16;
  if (eqMode === "occupied_only") factor -= 0.08;
  const simulated = Number((baseline * factor).toFixed(2));
  const diff = Number((simulated - baseline).toFixed(2));
  return {
    data_status: "placeholder",
    message: "Illustrative offline mock simulation; results are not live service output.",
    scenario_id: "scenario-mock",
    input_assumptions: p,
    simulated_energy_kwh: simulated,
    baseline_energy_kwh: baseline,
    energy_difference_kwh: diff,
    energy_saved_kwh: Number((-diff).toFixed(2)),
    savings_percentage: Number(((-diff / baseline) * 100).toFixed(2)),
  };
}

function fallbackSavings() {
  return {
    data_status: "placeholder",
    message: "Illustrative offline mock savings; money and CO₂ factors are not configured.",
    energy_saved_kwh: overviewMock.kpis.excess_kwh,
    money_saved: null,
    co2_avoided_kg: null,
    savings_percentage: 12.16,
  };
}

function fallbackRecommendations(params = {}) {
  const roomId = params.room_id;
  const incident = anomaliesMock.incidents.find((item) => item.room_id === roomId) ||
    (!roomId ? anomaliesMock.incidents[0] : null);
  return {
    data_status: "placeholder",
    message: incident
      ? "Illustrative offline mock recommendation based on a bundled anomaly record."
      : `No illustrative offline recommendation fixture is available${roomId ? ` for ${roomId}` : ""}.`,
    recommendations: incident ? [
      {
        recommendation_id: `rec-mock-${incident.id}`,
        room_id: incident.room_id,
        recommendation_text: `Review the flagged ${incident.anomaly_type.replaceAll("_", " ")} incident and verify the schedule against the available evidence.`,
        reason: incident.evidence.join(" "),
        estimated_impact: {
          energy_saved_kwh: incident.estimated_avoidable_kwh,
          money_saved: null,
          co2_avoided_kg: null,
          savings_percentage: null,
        },
      },
    ] : [],
  };
}

function fallbackMetrics() {
  return {
    data_status: "placeholder",
    message: "Illustrative offline mock model metrics.",
    model_name: "LightGBM (Mock)",
    mae: 0.24,
    rmse: 0.41,
    wape: 6.8,
    r2: 0.94,
    anomaly_detection_metrics: {
      precision: 0.89,
      recall: 0.84,
      f1_score: 0.86,
      false_positive_rate: 0.03,
    },
  };
}

// ---------------- Exported Endpoint Functions ----------------
export const checkBackendHealth = async () => {
  const res = await apiClient.get("/health", { timeout: 4000 });
  return res.data;
};

export const getCampusOverview = (options = {}) =>
  whileRequestIsInFlight(requestKey("/api/campus/overview", {}, options), () =>
    requestWithAdapter(
      () => apiClient.get("/api/campus/overview"),
      adaptOverview,
      fallbackOverview,
      options
    )
  );

export const getRooms = (params = {}, options = {}) => {
  const query = {};
  if (params.room_id) query.room_id = params.room_id;
  if (params.building && params.building !== "ALL") query.building = params.building;
  return whileRequestIsInFlight(requestKey("/api/rooms", query, options), () =>
    requestWithAdapter(
      () => apiClient.get("/api/rooms", { params: query }),
      adaptRooms,
      () => fallbackRooms(query),
      options
    )
  );
};

export const getWeather = (params = {}, options = {}) =>
  whileRequestIsInFlight(requestKey("/api/weather", params, options), () =>
    requestWithAdapter(
      () => apiClient.get("/api/weather", { params }),
      adaptWeather,
      fallbackWeather,
      options
    )
  );

export const getForecast = (params = {}, options = {}) => {
  const query = { horizon_hours: params.horizon_hours || 24 };
  if (params.room_id) query.room_id = params.room_id;
  return whileRequestIsInFlight(requestKey("/api/forecast", query, options), () =>
    requestWithAdapter(
      () => apiClient.get("/api/forecast", { params: query }),
      (payload) => adaptForecast(payload, params),
      () => fallbackForecast(query),
      options
    )
  );
};

export const getAnomalies = (params = {}, options = {}) => {
  const query = {};
  if (params.room_id) query.room_id = params.room_id;
  return whileRequestIsInFlight(requestKey("/api/anomalies", query, options), () =>
    requestWithAdapter(
      // A cold all-campus scan over the full dataset can take several minutes.
      () => apiClient.get("/api/anomalies", { params: query, timeout: 240000 }),
      adaptAnomalies,
      () => fallbackAnomalies(query),
      options
    )
  );
};

export const getExplanation = (id, options = {}) =>
  whileRequestIsInFlight(requestKey(`/api/explanations/${id}`, {}, options), () =>
    requestWithAdapter(
      () => apiClient.get(`/api/explanations/${encodeURIComponent(id)}`),
      adaptExplanation,
      () => fallbackExplanation(id),
      options
    )
  );

export const postOptimize = (payload = {}, options = {}) =>
  requestWithAdapter(
    () => apiClient.post("/api/optimize", payload),
    adaptOptimization,
    () => fallbackOptimization(payload),
    options
  );

export const postSimulate = (payload = {}, options = {}) =>
  requestWithAdapter(
    () => apiClient.post("/api/simulate", payload),
    adaptSimulation,
    () => fallbackSimulation(payload),
    options
  );

export const getSavings = (params = {}, options = {}) => {
  const query = {};
  if (params.period) query.period = params.period;
  return whileRequestIsInFlight(requestKey("/api/savings", query, options), () =>
    requestWithAdapter(
      () => apiClient.get("/api/savings", { params: query }),
      adaptSavings,
      fallbackSavings,
      options
    )
  );
};

export const getRecommendations = (params = {}, options = {}) => {
  const query = {};
  if (params.room_id) query.room_id = params.room_id;
  return whileRequestIsInFlight(requestKey("/api/recommendations", query, options), () =>
    requestWithAdapter(
      () => apiClient.get("/api/recommendations", { params: query }),
      adaptRecommendations,
      () => fallbackRecommendations(query),
      options
    )
  );
};

export const getModelMetrics = (options = {}) =>
  whileRequestIsInFlight(requestKey("/api/model/metrics", {}, options), () =>
    requestWithAdapter(
      () => apiClient.get("/api/model/metrics"),
      adaptModelMetrics,
      fallbackMetrics,
      options
    )
  );

// ---------------- VTU Student Contributions & Activity Points ----------------
let _mockContribsState = {
  target_points: 100,
  students: [
    {
      usn: "1CR25CS105",
      name: "Naitik Raj",
      department: "Computer Science & Engineering",
      semester: 3,
      required_points: 100,
      base_points: 76,
    },
    {
      usn: "1CR25CS166",
      name: "Shashank Kumar",
      department: "Computer Science & Engineering",
      semester: 3,
      required_points: 100,
      base_points: 84,
    },
    {
      usn: "1CR25CS162",
      name: "Saumya Srivastava",
      department: "Computer Science & Engineering",
      semester: 3,
      required_points: 100,
      base_points: 66,
    },
    {
      usn: "1CR25CS156",
      name: "Saksham Sharma",
      department: "Computer Science & Engineering",
      semester: 3,
      required_points: 100,
      base_points: 90,
    },
  ],
  contributions: [
    {
      contribution_id: "contrib-mock-105a",
      usn: "1CR25CS105",
      student_name: "Naitik Raj",
      building_id: "B03",
      room_id: "R012",
      room_type: "laboratory",
      method_category: "Lab PC Batch Shutdown",
      title: "Post-Lab Idle Monitor & AC Shutdown in R012",
      blog_text:
        "Powered down 24 lab monitors and 2 AC units in R012 after the 4:30 PM lab ended with no evening batch scheduled.",
      estimated_kwh_saved: 4.8,
      created_at: new Date().toISOString(),
      attachments: [],
      ai_status: "approved",
      ai_reviewer: "mock_fallback",
      suggested_points: 8,
      ai_impact_summary: "Verified post-lab workstation and AC shutoff in R012.",
      ai_review_feedback: "Approved for +8 VTU points (offline fallback).",
      recommendation_reason: "Prevented unattended lab evening load in R012.",
      in_college_recommendation_list: true,
      claim_status: "unclaimed",
    },
    {
      contribution_id: "contrib-mock-105b",
      usn: "1CR25CS105",
      student_name: "Naitik Raj",
      building_id: "B01",
      room_id: "R001",
      room_type: "classroom",
      method_category: "Daylight & Fan Optimization",
      title: "Morning Daylight Classroom Campaign in B01 R001",
      blog_text: "Kept east-facing blinds open to keep 8 LED fixtures off during morning lectures.",
      estimated_kwh_saved: 2.1,
      created_at: new Date().toISOString(),
      attachments: [],
      ai_status: "approved",
      ai_reviewer: "mock_fallback",
      suggested_points: 6,
      ai_impact_summary: "Daylight harvesting replaced classroom lighting.",
      ai_review_feedback: "Claimed toward VTU 100-point goal.",
      recommendation_reason: "Repeatable daylight routine for B01 classrooms.",
      in_college_recommendation_list: true,
      claim_status: "claimed",
    },
  ],
};

function computeMockContributionsResponse(usn = null) {
  const students = _mockContribsState.students.map((s) => {
    const mine = _mockContribsState.contributions.filter((c) => c.usn === s.usn);
    const approved = mine.filter((c) => c.ai_status === "approved");
    const claimed = approved.filter((c) => c.claim_status === "claimed" || c.claim_status === "college_approved");
    const unclaimed = approved.filter((c) => c.claim_status === "unclaimed");
    const claimed_points = claimed.reduce((sum, c) => sum + c.suggested_points, 0);
    const approved_unclaimed_points = unclaimed.reduce((sum, c) => sum + c.suggested_points, 0);
    const total_points = s.base_points + claimed_points;
    const shortfall_points = Math.max(0, s.required_points - total_points);
    return {
      ...s,
      claimed_points,
      approved_unclaimed_points,
      total_points,
      shortfall_points,
      graduation_ready: total_points >= s.required_points,
      approved_count: approved.length,
      claimed_count: claimed.length,
      approval_status: shortfall_points === 0 ? "target_achieved" : approved_unclaimed_points > 0 ? "ready_to_claim" : "needs_more_points",
    };
  });
  return {
    data_status: "placeholder",
    message: "Offline mock VTU student contributions.",
    target_points: 100,
    students,
    rooms: [
      { room_id: "R001", building_id: "B01", room_type: "classroom" },
      { room_id: "R004", building_id: "B01", room_type: "classroom" },
      { room_id: "R008", building_id: "B02", room_type: "classroom" },
      { room_id: "R012", building_id: "B03", room_type: "laboratory" },
      { room_id: "R022", building_id: "B01", room_type: "classroom" },
      { room_id: "R045", building_id: "B03", room_type: "seminar_hall" },
    ],
    contributions: usn ? _mockContribsState.contributions.filter((c) => c.usn === usn) : _mockContribsState.contributions,
    college_recommendation_list: _mockContribsState.contributions.filter((c) => c.in_college_recommendation_list),
  };
}

export const loginStudent = (payload = {}, options = {}) =>
  requestWithAdapter(
    () =>
      apiClient.post("/api/contributions/login", {
        usn: (payload.usn || "").trim().toUpperCase(),
        password: payload.password || "",
      }),
    (p) => p,
    () => {
      const cleanUsn = (payload.usn || "").trim().toUpperCase();
      const resp = computeMockContributionsResponse();
      const matched = resp.students.find((s) => s.usn === cleanUsn);
      if (!matched) {
        throw new Error(`USN '${cleanUsn || "(blank)"}' is not registered in the VTU prototype portal.`);
      }
      if (payload.password !== "cmrit@123") {
        throw new Error("Invalid VTU portal password.");
      }
      return {
        data_status: "placeholder",
        message: `Signed in offline as ${matched.name} (${matched.usn}).`,
        student: matched,
      };
    },
    options
  );

export const getContributions = (params = {}, options = {}) => {
  const query = {};
  if (params.usn) query.usn = params.usn;
  return requestWithAdapter(
    () => apiClient.get("/api/contributions", { params: query }),
    (p) => p,
    () => computeMockContributionsResponse(params.usn || null),
    options
  );
};

export const submitContribution = (payload = {}, options = {}) =>
  requestWithAdapter(
    () => apiClient.post("/api/contributions", payload),
    (p) => p,
    () => {
      const student = _mockContribsState.students.find((s) => s.usn === payload.usn) || _mockContribsState.students[0];
      const item = {
        contribution_id: `contrib-mock-${Date.now()}`,
        usn: student.usn,
        student_name: student.name,
        building_id: "B01",
        room_id: payload.room_id || "R001",
        room_type: "classroom",
        method_category: payload.method_category || "Idle AC & Lights Shutoff",
        title: payload.title,
        blog_text: payload.blog_text,
        estimated_kwh_saved: payload.estimated_kwh_saved ?? null,
        created_at: new Date().toISOString(),
        attachments: [],
        ai_status: "approved",
        ai_reviewer: "mock_fallback",
        suggested_points: 6,
        ai_impact_summary: "Offline mock approval for VTU contribution.",
        ai_review_feedback: "Pre-approved in offline mock mode (+6 pts).",
        recommendation_reason: "Added to offline College Recommendation List.",
        in_college_recommendation_list: true,
        claim_status: "unclaimed",
      };
      _mockContribsState.contributions = [item, ..._mockContribsState.contributions];
      const resp = computeMockContributionsResponse(student.usn);
      return {
        data_status: "placeholder",
        message: "Offline mock submission approved (+6 pts).",
        contribution: item,
        student: resp.students.find((s) => s.usn === student.usn),
      };
    },
    options
  );

export const claimContribution = (contributionId, usn, options = {}) =>
  requestWithAdapter(
    () => apiClient.post(`/api/contributions/${encodeURIComponent(contributionId)}/claim`, { usn }),
    (p) => p,
    () => {
      const target = _mockContribsState.contributions.find((c) => c.contribution_id === contributionId);
      if (target) target.claim_status = "claimed";
      const resp = computeMockContributionsResponse(usn);
      return {
        data_status: "placeholder",
        message: "Claimed in offline mock mode.",
        contribution: target,
        student: resp.students.find((s) => s.usn === usn),
      };
    },
    options
  );

export const approveContribution = (contributionId, options = {}) =>
  requestWithAdapter(
    () => apiClient.post(`/api/contributions/${encodeURIComponent(contributionId)}/approve`),
    (p) => p,
    () => {
      const target = _mockContribsState.contributions.find((c) => c.contribution_id === contributionId);
      if (target) target.claim_status = "college_approved";
      const resp = computeMockContributionsResponse(target?.usn);
      return {
        data_status: "placeholder",
        message: "Approved in offline mock mode.",
        contribution: target,
        student: resp.students.find((s) => s.usn === target?.usn),
      };
    },
    options
  );
