/**
 * Centralized API client for PULSE backend endpoints.
 */

async function request(path, options = {}) {
  const res = await fetch(path, {
    headers: {
      "Content-Type": "application/json",
      ...(options.headers || {}),
    },
    ...options,
  });

  if (!res.ok) {
    let message = `HTTP ${res.status}`;
    try {
      const data = await res.json();
      if (data && data.detail) message = data.detail;
    } catch (_) {
      // ignore non-JSON error bodies
    }
    throw new Error(message);
  }
  return res.json();
}

export const api = {
  health: () => request("/api/health"),
  overview: ({ env, range, host }) =>
    request(`/api/overview?env=${encodeURIComponent(env)}&range=${encodeURIComponent(range)}&host=${encodeURIComponent(host)}`),
  telemetry: ({ env, range, host }) =>
    request(`/api/telemetry?env=${encodeURIComponent(env)}&range=${encodeURIComponent(range)}&host=${encodeURIComponent(host)}`),
  toggleMonitoring: (enabled) =>
    request("/api/monitoring/toggle", { method: "POST", body: JSON.stringify({ enabled }) }),
  refreshMonitoring: (env) =>
    request(`/api/monitoring/refresh?env=${encodeURIComponent(env)}`, { method: "POST" }),
  setEnvironment: (environment) =>
    request("/api/environment", { method: "POST", body: JSON.stringify({ environment }) }),
  currentPrediction: ({ env, host }) =>
    request(`/api/predictions/current?env=${encodeURIComponent(env)}&host=${encodeURIComponent(host || "all")}`),
  predictionHistory: (params) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== "") qs.set(k, String(v));
    });
    return request(`/api/predictions/history?${qs.toString()}`);
  },
  updatePredictionOutcome: (id, actual_outcome, status = "Verified") =>
    request(`/api/predictions/${encodeURIComponent(id)}`, {
      method: "PATCH",
      body: JSON.stringify({ actual_outcome, status }),
    }),
  anomalies: ({ env, host, severity }) =>
    request(`/api/anomalies?env=${encodeURIComponent(env)}&host=${encodeURIComponent(host || "all")}&severity=${encodeURIComponent(severity || "all")}`),
  acknowledgeAnomaly: (id, status = "Acknowledged") =>
    request(`/api/anomalies/${encodeURIComponent(id)}?status=${encodeURIComponent(status)}`, {
      method: "PATCH",
    }),
  simulatorStatus: () => request("/api/simulator"),
  startSimulation: (payload) =>
    request("/api/simulator/start", { method: "POST", body: JSON.stringify(payload) }),
  stopSimulation: (scenario_id = null) =>
    request("/api/simulator/stop", { method: "POST", body: JSON.stringify({ scenario_id }) }),
  resetSimulations: () => request("/api/simulator/reset", { method: "POST" }),
  getEvaluation: () => request("/api/evaluation"),
  runEvaluation: () => request("/api/evaluation/run", { method: "POST" }),
  getSettings: () => request("/api/settings"),
  updateSettings: (payload) =>
    request("/api/settings", { method: "PATCH", body: JSON.stringify(payload) }),
  resetData: (clearEvaluation = false) =>
    request(`/api/settings/reset-data?clear_evaluation=${clearEvaluation}`, { method: "POST" }),
};
