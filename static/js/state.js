/**
 * Lightweight reactive UI state for PULSE console.
 */

export const state = {
  activePage: "overview",
  environment: "local",
  monitoringEnabled: true,
  samplingIntervalSec: 3,
  overviewRange: "1h",
  overviewHost: "all",
  selectedMetric: "cpu_pct",
  liveRange: "30m",
  liveHost: "all",
  predictionHost: "all",
  anomalyHost: "all",
  anomalySeverity: "all",
  historyFilters: {
    search: "",
    severity: "all",
    date_from: "",
    date_to: "",
    page: 1,
    page_size: 12,
  },
};

export const PAGE_TITLES = {
  overview: "Infrastructure Overview",
  "live-monitoring": "Live Monitoring",
  "failure-prediction": "Failure Prediction",
  "anomaly-detection": "Anomaly Detection",
  "failure-simulator": "Failure Simulator",
  "prediction-history": "Prediction History",
  "model-performance": "Model Performance",
  settings: "Settings",
};
