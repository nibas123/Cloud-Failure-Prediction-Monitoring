import { api } from "../api.js";
import { renderTelemetryChart } from "../charts.js";
import {
  emptyState,
  errorState,
  escapeHtml,
  formatDateTime,
  formatTimeShort,
  loadingState,
  openDrawer,
  severityBadge,
  showToast,
  sourceBadge,
} from "../components.js";
import { state } from "../state.js";

const METRIC_ORDER = [
  "cpu_pct",
  "memory_pct",
  "disk_io_mbps",
  "network_latency_ms",
  "request_rate",
  "error_rate_pct",
];

let lastData = null;

export async function renderOverview(root, { silent = false } = {}) {
  if (!silent) {
    root.innerHTML = loadingState("Loading Infrastructure Overview...");
  }

  try {
    const data = await api.overview({
      env: state.environment,
      range: state.overviewRange,
      host: state.overviewHost,
    });
    lastData = data;
    state.environment = data.environment;
    state.monitoringEnabled = data.monitoring_enabled;

    root.innerHTML = buildOverviewHtml(data);
    bindOverviewEvents(root, data);
    renderOverviewCharts(data);
  } catch (err) {
    root.innerHTML = errorState(err.message, "overviewRetryBtn");
    document.getElementById("overviewRetryBtn")?.addEventListener("click", () => renderOverview(root));
  }
}

function buildOverviewHtml(data) {
  const s = data.summary;
  const pred = data.primary_prediction;
  const hosts = data.hosts || [];
  const riskClass = pred ? `sev-${pred.risk_level.toLowerCase()}` : "";
  const healthColor =
    s.health_score >= 80 ? "var(--status-ok)" : s.health_score >= 55 ? "var(--status-warn)" : "var(--status-crit)";

  const selMetric = state.selectedMetric in data.metric_definitions ? state.selectedMetric : "cpu_pct";
  const metricDef = data.metric_definitions[selMetric];
  const metricValues = data.timeseries.series[selMetric] || [];
  const latestVal = metricValues.length ? metricValues[metricValues.length - 1] : 0;
  const maxVal = metricValues.length ? Math.max(...metricValues) : 0;
  const avgVal = metricValues.length
    ? (metricValues.reduce((a, b) => a + b, 0) / metricValues.length).toFixed(2)
    : "0.00";

  return `
    <div class="page-header">
      <div class="page-title-block">
        <h1>Infrastructure Overview</h1>
        <p>Real-time telemetry, predictive intelligence and infrastructure health.</p>
      </div>
      <div class="page-actions">
        <div class="segmented" role="group" aria-label="Environment selector">
          <button class="segmented-btn ${data.environment === "local" ? "active" : ""}" data-env-switch="local" type="button">Local</button>
          <button class="segmented-btn ${data.environment === "demo" ? "active" : ""}" data-env-switch="demo" type="button">Demo</button>
        </div>
        <span class="badge mono" title="Last telemetry sample timestamp">Updated ${formatTimeShort(data.last_updated)}</span>
        <button class="btn" id="overviewRefreshBtn" type="button">Refresh</button>
        <button class="btn ${data.monitoring_enabled ? "btn-danger" : "btn-success"}" id="overviewToggleMonBtn" type="button">
          ${data.monitoring_enabled ? "Stop Monitoring" : "Start Monitoring"}
        </button>
      </div>
    </div>

    ${
      s.active_simulations > 0
        ? `<div class="callout warn section-block">
             <strong>Simulation Active:</strong>
             <span>${s.active_simulations} fault injection scenario(s) currently modifying backend telemetry and ML pipeline inputs. Simulated records are tagged <span class="mono">SIMULATED</span>.</span>
           </div>`
        : ""
    }

    <!-- 1. Infrastructure Health Summary (4 visually differentiated zones) -->
    <section class="section-block" aria-label="Infrastructure health summary">
      <div class="health-strip">
        <div class="health-zone">
          <div class="zone-label">
            <span>Infrastructure Health</span>
            <span class="badge ${s.health_score >= 80 ? "badge-ok" : s.health_score >= 55 ? "badge-warn" : "badge-critical"}">${escapeHtml(s.health_status)}</span>
          </div>
          <div class="zone-score-row">
            <span class="zone-big-num" style="color:${healthColor}">${s.health_score}</span>
            <span class="zone-unit">/ 100 composite index</span>
          </div>
          <div class="health-bar-track" aria-hidden="true">
            <div class="health-bar-fill" style="width:${s.health_score}%; background:${healthColor};"></div>
          </div>
          <div class="zone-sub-meta">
            <span>Mode: ${data.environment === "local" ? "Live Host OS (psutil)" : "Multi-Node Demo Cluster"}</span>
            <span>${data.monitoring_enabled ? `Polling ${data.sampling_interval_sec}s` : "Collector Paused"}</span>
          </div>
        </div>

        <div class="health-zone">
          <div class="zone-label">
            <span>Active Anomalies</span>
            <span class="tooltip-trigger" title="Detected by Isolation Forest on multi-variate telemetry windows; anomaly != guaranteed failure.">?</span>
          </div>
          <div class="zone-score-row">
            <span class="zone-big-num" style="color:${s.active_anomalies > 0 ? "var(--status-warn)" : "var(--text-primary)"}">${s.active_anomalies}</span>
            <span class="zone-unit">unacknowledged</span>
          </div>
          <div class="sev-breakdown">
            <span style="color:var(--status-crit)">CRIT ${s.anomaly_severity_counts.Critical || 0}</span>
            <span style="color:var(--status-high)">HIGH ${s.anomaly_severity_counts.High || 0}</span>
            <span style="color:var(--status-warn)">MED ${s.anomaly_severity_counts.Medium || 0}</span>
          </div>
          <div class="zone-sub-meta">
            <span>Model: IsolationForest</span>
            <span>Unusual telemetry flag</span>
          </div>
        </div>

        <div class="health-zone">
          <div class="zone-label">
            <span>Predicted Failures (30m)</span>
            ${pred ? severityBadge(pred.risk_level) : ""}
          </div>
          <div class="zone-prediction-alert risk-${pred ? pred.risk_level.toLowerCase() : "low"}">
            <div class="zone-score-row">
              <span class="zone-big-num">${s.predicted_failures}</span>
              <span class="zone-unit">hosts at elevated risk</span>
            </div>
            <div class="mono" style="font-size:11.5px; color:var(--text-secondary); margin-top:4px;">
              ${pred ? `${escapeHtml(pred.host_id)} · ${escapeHtml(pred.predicted_category)}` : "No elevated warnings"}
            </div>
          </div>
          <div class="zone-sub-meta">
            <span>Horizon: Next 30m</span>
            <span>${pred ? `p=${pred.probability.toFixed(2)}` : "p=0.00"}</span>
          </div>
        </div>

        <div class="health-zone">
          <div class="zone-label">
            <span>Monitored Services</span>
            <span class="mono" style="color:var(--text-primary)">${s.monitored_services_healthy}/${s.monitored_services_total} OK</span>
          </div>
          <div class="service-dot-matrix">
            ${hosts
              .map((h) => {
                const dotCls =
                  h.risk_level === "Critical" || h.risk_level === "High"
                    ? "crit"
                    : h.is_anomaly || h.risk_level === "Medium"
                    ? "warn"
                    : "";
                return `<div class="service-node-chip" title="${escapeHtml(h.service)} (${escapeHtml(h.host_id)}) · Risk: ${escapeHtml(h.risk_level)}">
                          <span class="node-dot ${dotCls}"></span>
                          <span>${escapeHtml(h.host_id)}</span>
                        </div>`;
              })
              .join("")}
          </div>
          <div class="zone-sub-meta">
            <span>${data.environment === "local" ? "Local Workstation" : "5 Cluster Nodes"}</span>
            <span>${hosts[0] ? sourceBadge(hosts[0].source) : ""}</span>
          </div>
        </div>
      </div>
    </section>

    <!-- 2. Infrastructure Telemetry (6 time-series charts + clickable inspector) -->
    <section class="section-block" aria-label="Infrastructure telemetry">
      <div class="section-heading">
        <div>
          <h2 class="section-title">Infrastructure Telemetry</h2>
          <div class="section-subtitle">Click any metric panel to inspect thresholds, abnormal bands, and summary percentiles.</div>
        </div>
        <div class="page-actions">
          <select class="select-input mono" id="overviewHostSelect" aria-label="Filter telemetry by host">
            <option value="all" ${data.selected_host === "all" ? "selected" : ""}>All Hosts (${hosts.length})</option>
            ${hosts
              .map(
                (h) =>
                  `<option value="${escapeHtml(h.host_id)}" ${data.selected_host === h.host_id ? "selected" : ""}>${escapeHtml(h.host_id)} — ${escapeHtml(h.service)}</option>`
              )
              .join("")}
          </select>
          <div class="segmented" role="group" aria-label="Time window filter">
            ${["15m", "30m", "1h", "6h", "24h"]
              .map(
                (r) =>
                  `<button class="segmented-btn ${data.range === r ? "active" : ""}" data-range-btn="${r}" type="button">${r}</button>`
              )
              .join("")}
          </div>
        </div>
      </div>

      <div class="grid-telemetry-6">
        ${METRIC_ORDER.map((key) => {
          const m = data.metric_definitions[key];
          const series = data.timeseries.series[key] || [];
          const val = series.length ? series[series.length - 1] : 0;
          const isWarn = val >= m.warn;
          const isCrit = val >= m.crit;
          const valColor = isCrit ? "var(--status-crit)" : isWarn ? "var(--status-warn)" : "var(--text-primary)";
          return `
            <article class="chart-tile ${state.selectedMetric === key ? "selected" : ""}" data-inspect-metric="${key}" tabindex="0" role="button" aria-label="Inspect ${escapeHtml(m.label)}">
              <div class="chart-tile-head">
                <span class="chart-metric-name">${escapeHtml(m.label)}</span>
                <span class="chart-metric-val" style="color:${valColor}">${val} <span style="font-size:11px; color:var(--text-muted);">${escapeHtml(m.unit)}</span></span>
              </div>
              <div class="chart-canvas-wrap">
                <canvas id="ovChart_${key}"></canvas>
              </div>
            </article>
          `;
        }).join("")}
      </div>

      <div class="inspector-strip">
        <div class="section-heading" style="margin-bottom:8px;">
          <div style="display:flex; align-items:center; gap:10px;">
            <span class="badge badge-cyan">METRIC INSPECTOR</span>
            <strong>${escapeHtml(metricDef.label)} (${escapeHtml(metricDef.unit)})</strong>
            <span class="section-subtitle">${escapeHtml(metricDef.description)}</span>
          </div>
          <span class="mono" style="font-size:11px; color:var(--text-muted);">Shaded bands indicate Isolation Forest anomalies or threshold breaches</span>
        </div>
        <div class="inspector-meta-grid">
          <span>Current: <strong>${latestVal} ${escapeHtml(metricDef.unit)}</strong></span>
          <span>Window Mean: <strong>${avgVal} ${escapeHtml(metricDef.unit)}</strong></span>
          <span>Window Peak: <strong>${maxVal} ${escapeHtml(metricDef.unit)}</strong></span>
          <span style="color:var(--status-warn)">Warn Threshold: <strong>${metricDef.warn} ${escapeHtml(metricDef.unit)}</strong></span>
          <span style="color:var(--status-crit)">Crit Threshold: <strong>${metricDef.crit} ${escapeHtml(metricDef.unit)}</strong></span>
        </div>
        <div class="chart-canvas-wrap medium">
          <canvas id="ovInspectorChart"></canvas>
        </div>
      </div>
    </section>

    <!-- 3. Failure Prediction Panel -->
    <section class="section-block" aria-label="Failure prediction intelligence">
      <div class="section-heading">
        <h2 class="section-title">Failure Prediction Intelligence</h2>
        <span class="section-subtitle">Supervised RandomForest 30-minute risk forecast (distinct from Isolation Forest anomaly score)</span>
      </div>
      ${
        pred
          ? `<div class="prediction-panel ${riskClass}">
              <div style="display:flex; align-items:center; justify-content:space-between; gap:12px; flex-wrap:wrap;">
                <div style="display:flex; align-items:center; gap:10px; flex-wrap:wrap;">
                  ${severityBadge(pred.risk_level)}
                  <strong style="font-size:15px;">${escapeHtml(pred.predicted_category)}</strong>
                  <span class="mono" style="color:var(--text-secondary)">@ ${escapeHtml(pred.host_id)} (${escapeHtml(pred.service)})</span>
                  ${sourceBadge(pred.source)}
                </div>
                <div style="display:flex; align-items:center; gap:8px;">
                  <span class="badge badge-cyan">${escapeHtml(pred.status)}</span>
                  <button class="btn btn-sm btn-primary" id="openPredictionPageBtn" type="button">Inspect Explainability</button>
                </div>
              </div>

              <div class="prediction-kv-grid">
                <div class="kv-item">
                  <span class="kv-label">Predicted Risk Level</span>
                  <span class="kv-val">${escapeHtml(pred.risk_level)}</span>
                </div>
                <div class="kv-item">
                  <span class="kv-label">Model Failure Probability</span>
                  <span class="kv-val">${(pred.probability * 100).toFixed(1)}% <span style="font-size:11px; color:var(--text-muted);">(RF)</span></span>
                </div>
                <div class="kv-item">
                  <span class="kv-label">Prediction Horizon</span>
                  <span class="kv-val">Next ${pred.horizon_minutes} minutes</span>
                </div>
                <div class="kv-item">
                  <span class="kv-label">First Warning Generated</span>
                  <span class="kv-val">${pred.first_warned_at ? formatTimeShort(pred.first_warned_at) : "None active"}</span>
                </div>
                <div class="kv-item">
                  <span class="kv-label">Latest Inference Time</span>
                  <span class="kv-val">${formatTimeShort(pred.timestamp)}</span>
                </div>
              </div>

              <div style="font-size:12.5px; color:var(--text-secondary); margin-bottom:10px;">
                <strong style="color:var(--text-primary);">Recommended SRE Action:</strong> ${escapeHtml(pred.recommended_action)}
              </div>

              <div class="warning-timeline">
                ${pred.timeline
                  .map(
                    (step) => `
                  <div class="timeline-step">
                    <div class="timeline-step-head">
                      <span>${escapeHtml(step.stage)}</span>
                      <span>${step.timestamp.startsWith("+") ? escapeHtml(step.timestamp) : formatTimeShort(step.timestamp)}</span>
                    </div>
                    <div class="timeline-step-body">${escapeHtml(step.detail)}</div>
                  </div>`
                  )
                  .join("")}
              </div>
            </div>`
          : emptyState("No prediction snapshot available", "Enable monitoring to generate predictive failure assessments.")
      }
    </section>

    <!-- 4. Anomaly Activity & Recent Infrastructure Events (60 / 40 asymmetric split) -->
    <section class="grid-split-60-40" aria-label="Anomaly feed and infrastructure events">
      <div class="panel">
        <div class="panel-header">
          <h3 class="panel-title">Recent Anomaly Activity</h3>
          <span class="mono" style="font-size:11px; color:var(--text-muted);">Click a row to inspect deviation</span>
        </div>
        ${
          data.recent_anomalies.length
            ? `<div class="table-wrap">
                <table class="ops-table">
                  <thead>
                    <tr>
                      <th>Time</th>
                      <th>Host</th>
                      <th>Metric</th>
                      <th>Observed</th>
                      <th>Baseline</th>
                      <th>Severity</th>
                      <th>Status</th>
                    </tr>
                  </thead>
                  <tbody>
                    ${data.recent_anomalies
                      .map(
                        (a, idx) => `
                      <tr class="clickable" data-anom-idx="${idx}" tabindex="0">
                        <td class="mono">${formatTimeShort(a.timestamp)}</td>
                        <td class="mono">${escapeHtml(a.host_id)}</td>
                        <td>${escapeHtml(a.metric_label || a.metric)}</td>
                        <td class="mono" style="color:var(--text-primary)">${escapeHtml(a.observed_value)}${escapeHtml(a.unit)}</td>
                        <td class="mono">${escapeHtml(a.expected_baseline)}${escapeHtml(a.unit)}</td>
                        <td>${severityBadge(a.severity)}</td>
                        <td><span class="badge">${escapeHtml(a.status)}</span></td>
                      </tr>`
                      )
                      .join("")}
                  </tbody>
                </table>
              </div>`
            : `<div class="panel-body">${emptyState("No anomalies recorded", "Telemetry is currently operating within normal Isolation Forest bounds.")}</div>`
        }
      </div>

      <div class="panel">
        <div class="panel-header">
          <h3 class="panel-title">Recent Infrastructure Events</h3>
          <span class="mono" style="font-size:11px; color:var(--text-muted);">${data.recent_events.length} events</span>
        </div>
        ${
          data.recent_events.length
            ? `<div class="event-list">
                ${data.recent_events
                  .map(
                    (ev) => `
                  <div class="event-row">
                    <div class="event-row-top">
                      <span class="event-title">${escapeHtml(ev.title)}</span>
                      <div style="display:flex; gap:5px; align-items:center;">
                        ${sourceBadge(ev.source)}
                        ${severityBadge(ev.severity)}
                      </div>
                    </div>
                    <div class="event-desc">${escapeHtml(ev.description)}</div>
                    <div class="mono" style="font-size:10.5px; color:var(--text-muted);">
                      ${formatDateTime(ev.timestamp)} · ${escapeHtml(ev.host_id)}
                    </div>
                  </div>`
                  )
                  .join("")}
              </div>`
            : `<div class="panel-body">${emptyState("No events logged yet", "Operational state transitions and predictions will appear here.")}</div>`
        }
      </div>
    </section>
  `;
}

function renderOverviewCharts(data) {
  const ts = data.timeseries.timestamps || [];
  const flags = data.timeseries.anomaly_flags || [];

  METRIC_ORDER.forEach((key) => {
    const def = data.metric_definitions[key];
    const vals = data.timeseries.series[key] || [];
    renderTelemetryChart(`ovChart_${key}`, {
      label: def.label,
      unit: def.unit,
      timestamps: ts,
      values: vals,
      anomalyFlags: flags,
      warnThreshold: def.warn,
      critThreshold: def.crit,
      color: key === "error_rate_pct" ? "#f59e0b" : "#22d3ee",
      suggestedMax: key === "cpu_pct" || key === "memory_pct" ? 100 : null,
    });
  });

  const selKey = state.selectedMetric in data.metric_definitions ? state.selectedMetric : "cpu_pct";
  const selDef = data.metric_definitions[selKey];
  renderTelemetryChart("ovInspectorChart", {
    label: selDef.label,
    unit: selDef.unit,
    timestamps: ts,
    values: data.timeseries.series[selKey] || [],
    anomalyFlags: flags,
    warnThreshold: selDef.warn,
    critThreshold: selDef.crit,
    showThresholdLabels: true,
    color: "#22d3ee",
    suggestedMax: selKey === "cpu_pct" || selKey === "memory_pct" ? 100 : null,
  });
}

function bindOverviewEvents(root, data) {
  root.querySelectorAll("[data-env-switch]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const nextEnv = btn.dataset.envSwitch;
      if (nextEnv === state.environment) return;
      await api.setEnvironment(nextEnv);
      state.environment = nextEnv;
      state.overviewHost = "all";
      state.liveHost = "all";
      state.predictionHost = "all";
      state.anomalyHost = "all";
      window.dispatchEvent(new CustomEvent("pulse:env-changed", { detail: nextEnv }));
      renderOverview(root);
      showToast(`Switched workspace to ${nextEnv.toUpperCase()} environment.`);
    });
  });

  document.getElementById("overviewRefreshBtn")?.addEventListener("click", async () => {
    await api.refreshMonitoring(state.environment);
    await renderOverview(root, { silent: true });
    showToast("Telemetry sampled and ML inference refreshed.");
  });

  document.getElementById("overviewToggleMonBtn")?.addEventListener("click", async () => {
    const next = !state.monitoringEnabled;
    await api.toggleMonitoring(next);
    state.monitoringEnabled = next;
    window.dispatchEvent(new CustomEvent("pulse:monitoring-changed", { detail: next }));
    await renderOverview(root, { silent: true });
    showToast(next ? "Background monitoring started." : "Background monitoring paused.");
  });

  document.getElementById("overviewHostSelect")?.addEventListener("change", (e) => {
    state.overviewHost = e.target.value;
    renderOverview(root, { silent: true });
  });

  root.querySelectorAll("[data-range-btn]").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.overviewRange = btn.dataset.rangeBtn;
      renderOverview(root, { silent: true });
    });
  });

  root.querySelectorAll("[data-inspect-metric]").forEach((tile) => {
    const activate = () => {
      state.selectedMetric = tile.dataset.inspectMetric;
      if (lastData) {
        root.innerHTML = buildOverviewHtml(lastData);
        bindOverviewEvents(root, lastData);
        renderOverviewCharts(lastData);
      }
    };
    tile.addEventListener("click", activate);
    tile.addEventListener("keydown", (e) => {
      if (e.key === "Enter" || e.key === " ") {
        e.preventDefault();
        activate();
      }
    });
  });

  document.getElementById("openPredictionPageBtn")?.addEventListener("click", () => {
    window.dispatchEvent(new CustomEvent("pulse:navigate", { detail: "failure-prediction" }));
  });

  root.querySelectorAll("[data-anom-idx]").forEach((row) => {
    const openDetail = () => {
      const a = data.recent_anomalies[Number(row.dataset.anomIdx)];
      if (!a) return;
      openDrawer({
        eyebrow: `ANOMALY RECORD // ${a.anomaly_id}`,
        title: `${a.metric_label || a.metric} Deviation on ${a.host_id}`,
        html: `
          <div style="display:flex; gap:8px; margin-bottom:14px; flex-wrap:wrap;">
            ${severityBadge(a.severity)}
            ${sourceBadge(a.source)}
            <span class="badge">${escapeHtml(a.status)}</span>
          </div>
          <p style="color:var(--text-secondary); margin-top:0;">${escapeHtml(a.description)}</p>
          <div class="panel" style="margin-bottom:14px;">
            <div class="panel-body">
              <div class="kv-item" style="margin-bottom:10px;"><span class="kv-label">Timestamp</span><span class="kv-val">${formatDateTime(a.timestamp)}</span></div>
              <div class="kv-item" style="margin-bottom:10px;"><span class="kv-label">Host / Service</span><span class="kv-val">${escapeHtml(a.host_id)} · ${escapeHtml(a.service)}</span></div>
              <div class="kv-item" style="margin-bottom:10px;"><span class="kv-label">Observed vs Expected</span><span class="kv-val">${escapeHtml(a.observed_value)}${escapeHtml(a.unit)} (Baseline: ${escapeHtml(a.expected_baseline)}${escapeHtml(a.unit)})</span></div>
              <div class="kv-item"><span class="kv-label">Isolation Forest Anomaly Score</span><span class="kv-val">${Number(a.anomaly_score).toFixed(3)} / 1.000</span></div>
            </div>
          </div>
          <div class="callout info" style="margin-bottom:16px;">
            <span>Anomaly scores quantify statistical novelty relative to normal operating telemetry. They do not represent failure probability.</span>
          </div>
          ${
            a.status === "Active"
              ? `<button class="btn btn-primary" id="ackAnomDrawerBtn" type="button">Acknowledge Anomaly</button>`
              : ""
          }
        `,
      });
      document.getElementById("ackAnomDrawerBtn")?.addEventListener("click", async () => {
        await api.acknowledgeAnomaly(a.anomaly_id, "Acknowledged");
        showToast(`Anomaly ${a.anomaly_id} acknowledged.`);
        document.getElementById("drawerCloseBtn")?.click();
        renderOverview(root, { silent: true });
      });
    };
    row.addEventListener("click", openDetail);
    row.addEventListener("keydown", (e) => {
      if (e.key === "Enter" || e.key === " ") {
        e.preventDefault();
        openDetail();
      }
    });
  });
}
