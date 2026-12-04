import { api } from "./api.js";
import { destroyAllCharts } from "./charts.js";
import { closeDrawer } from "./components.js";
import { renderAnomalyDetection } from "./pages/anomalyDetection.js";
import { renderFailurePrediction } from "./pages/failurePrediction.js";
import { renderFailureSimulator } from "./pages/failureSimulator.js";
import { renderLiveMonitoring } from "./pages/liveMonitoring.js";
import { renderModelPerformance } from "./pages/modelPerformance.js";
import { renderOverview } from "./pages/overview.js";
import { renderPredictionHistory } from "./pages/predictionHistory.js";
import { renderSettings } from "./pages/settings.js";
import { PAGE_TITLES, state } from "./state.js";

const workspaceRoot = document.getElementById("workspaceRoot");
let pollTimer = null;

function updateClock() {
  const el = document.getElementById("topbarClock");
  if (!el) return;
  const now = new Date();
  el.textContent = now.toLocaleString([], {
    year: "numeric",
    month: "short",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    hour12: false,
  });
}

async function syncChromeStatus() {
  try {
    const ov = await api.overview({
      env: state.environment,
      range: "15m",
      host: "all",
    });
    state.environment = ov.environment;
    state.monitoringEnabled = ov.monitoring_enabled;

    const envLabel = document.getElementById("railEnvLabel");
    const envDot = document.getElementById("railEnvDot");
    if (envLabel && envDot) {
      envLabel.textContent = ov.environment === "local" ? "LOCAL ENVIRONMENT" : "DEMO ENVIRONMENT";
      envDot.classList.toggle("demo", ov.environment === "demo");
    }

    const navMon = document.getElementById("navMonStatus");
    if (navMon) {
      navMon.textContent = ov.monitoring_enabled ? "ON" : "OFF";
      navMon.className = `nav-badge ${ov.monitoring_enabled ? "" : "warn"}`;
    }

    const pred = ov.primary_prediction;
    const navRisk = document.getElementById("navRiskBadge");
    if (navRisk && pred) {
      navRisk.textContent = pred.risk_level.toUpperCase();
      navRisk.className = `nav-badge ${
        pred.risk_level === "Critical" || pred.risk_level === "High"
          ? "alert"
          : pred.risk_level === "Medium"
          ? "warn"
          : ""
      }`;
    }

    const navAnom = document.getElementById("navAnomCount");
    if (navAnom) {
      navAnom.textContent = String(ov.summary.active_anomalies);
      navAnom.className = `nav-badge ${ov.summary.active_anomalies > 0 ? "warn" : ""}`;
    }

    const navSim = document.getElementById("navSimCount");
    if (navSim) {
      navSim.textContent = String(ov.summary.active_simulations);
      navSim.className = `nav-badge ${ov.summary.active_simulations > 0 ? "warn" : ""}`;
    }

    const pulse = document.getElementById("topbarStatusPulse");
    const text = document.getElementById("topbarStatusText");
    if (pulse && text) {
      if (!ov.monitoring_enabled) {
        pulse.className = "status-pulse paused";
        text.textContent = "MONITORING PAUSED";
      } else if (pred && (pred.risk_level === "Critical" || pred.risk_level === "High")) {
        pulse.className = "status-pulse critical";
        text.textContent = `ELEVATED RISK · ${pred.host_id}`;
      } else {
        pulse.className = "status-pulse";
        text.textContent = "SYSTEM NOMINAL";
      }
    }
  } catch (_) {
    // ignore transient poll errors in top chrome
  }
}

async function renderActivePage(silent = false) {
  if (!silent) {
    destroyAllCharts();
  }
  const page = state.activePage;
  document.getElementById("topbarPageTitle").textContent = PAGE_TITLES[page] || "PULSE";

  if (page === "overview") return renderOverview(workspaceRoot, { silent });
  if (page === "live-monitoring") return renderLiveMonitoring(workspaceRoot, { silent });
  if (page === "failure-prediction") return renderFailurePrediction(workspaceRoot, { silent });
  if (page === "anomaly-detection") return renderAnomalyDetection(workspaceRoot, { silent });
  if (page === "failure-simulator") return renderFailureSimulator(workspaceRoot, { silent });
  if (page === "prediction-history") return renderPredictionHistory(workspaceRoot, { silent });
  if (page === "model-performance") return renderModelPerformance(workspaceRoot);
  if (page === "settings") return renderSettings(workspaceRoot);
}

function navigateTo(page) {
  state.activePage = page;
  document.querySelectorAll("#railNav .nav-item").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.page === page);
  });
  document.getElementById("navRail")?.classList.remove("mobile-open");
  renderActivePage(false);
}

function setupPolling() {
  if (pollTimer) clearInterval(pollTimer);
  pollTimer = setInterval(async () => {
    await syncChromeStatus();
    const activeTag = document.activeElement?.tagName;
    if (["INPUT", "SELECT", "TEXTAREA"].includes(activeTag)) {
      return;
    }
    if (
      state.monitoringEnabled &&
      ["overview", "live-monitoring", "failure-prediction", "anomaly-detection", "failure-simulator"].includes(
        state.activePage
      )
    ) {
      const prevY = window.scrollY;
      await renderActivePage(true);
      window.scrollTo(0, prevY);
    }
  }, 4000);
}

async function bootstrap() {
  updateClock();
  setInterval(updateClock, 1000);

  document.querySelectorAll("#railNav .nav-item").forEach((btn) => {
    btn.addEventListener("click", () => navigateTo(btn.dataset.page));
  });

  document.getElementById("mobileMenuBtn")?.addEventListener("click", () => {
    document.getElementById("navRail")?.classList.toggle("mobile-open");
  });

  document.getElementById("drawerCloseBtn")?.addEventListener("click", closeDrawer);
  document.getElementById("drawerBackdrop")?.addEventListener("click", closeDrawer);
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") closeDrawer();
  });

  window.addEventListener("pulse:navigate", (e) => navigateTo(e.detail));
  window.addEventListener("pulse:env-changed", () => syncChromeStatus());
  window.addEventListener("pulse:monitoring-changed", () => syncChromeStatus());
  window.addEventListener("pulse:sim-changed", () => syncChromeStatus());

  try {
    const h = await api.health();
    state.environment = h.environment || "local";
    state.monitoringEnabled = Boolean(h.monitoring_enabled);
  } catch (_) {
    // defaults apply
  }

  await syncChromeStatus();
  await renderActivePage(false);
  setupPolling();
}

bootstrap();
