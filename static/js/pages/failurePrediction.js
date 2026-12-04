import { api } from "../api.js";
import { renderTelemetryChart } from "../charts.js";
import {
  emptyState,
  errorState,
  escapeHtml,
  formatDateTime,
  formatTimeShort,
  loadingState,
  severityBadge,
  sourceBadge,
} from "../components.js";
import { state } from "../state.js";

export async function renderFailurePrediction(root, { silent = false } = {}) {
  if (!silent) {
    root.innerHTML = loadingState("Loading Failure Prediction workspace...");
  }
  try {
    const data = await api.currentPrediction({
      env: state.environment,
      host: state.predictionHost,
    });
    const pred = data.prediction;
    const exp = pred?.explanation;

    root.innerHTML = `
      <div class="page-header">
        <div class="page-title-block">
          <h1>Failure Prediction</h1>
          <p>30-minute supervised failure risk forecast, pre-failure metric trajectory, and feature attribution.</p>
        </div>
        <div class="page-actions">
          <select class="select-input mono" id="predHostSelect" aria-label="Select host for failure prediction">
            <option value="all" ${state.predictionHost === "all" ? "selected" : ""}>Highest Risk Host (Auto)</option>
            ${data.hosts
              .map(
                (h) =>
                  `<option value="${escapeHtml(h.host_id)}" ${state.predictionHost === h.host_id ? "selected" : ""}>${escapeHtml(h.host_id)} — ${escapeHtml(h.risk_level)} (${(h.failure_risk_prob * 100).toFixed(0)}%)</option>`
              )
              .join("")}
          </select>
        </div>
      </div>

      ${
        pred
          ? `
        <section class="prediction-panel sev-${pred.risk_level.toLowerCase()} section-block">
          <div style="display:flex; justify-content:space-between; align-items:center; gap:12px; flex-wrap:wrap;">
            <div style="display:flex; align-items:center; gap:10px; flex-wrap:wrap;">
              ${severityBadge(pred.risk_level)}
              <strong style="font-size:16px;">${escapeHtml(pred.predicted_category)}</strong>
              <span class="mono" style="color:var(--text-secondary)">${escapeHtml(pred.host_id)} · ${escapeHtml(pred.service)}</span>
              ${sourceBadge(pred.source)}
            </div>
            <span class="badge badge-cyan">${escapeHtml(pred.model_name)}</span>
          </div>

          <div class="prediction-kv-grid">
            <div class="kv-item">
              <span class="kv-label">Failure Probability</span>
              <span class="kv-val">${(pred.probability * 100).toFixed(1)}%</span>
            </div>
            <div class="kv-item">
              <span class="kv-label">Risk Tier</span>
              <span class="kv-val">${escapeHtml(pred.risk_level)}</span>
            </div>
            <div class="kv-item">
              <span class="kv-label">Prediction Horizon</span>
              <span class="kv-val">Next ${pred.horizon_minutes}m</span>
            </div>
            <div class="kv-item">
              <span class="kv-label">First Warning</span>
              <span class="kv-val">${pred.first_warned_at ? formatTimeShort(pred.first_warned_at) : "None active"}</span>
            </div>
            <div class="kv-item">
              <span class="kv-label">Evaluated At</span>
              <span class="kv-val">${formatDateTime(pred.timestamp)}</span>
            </div>
          </div>

          <div style="font-size:13px; color:var(--text-secondary); margin-bottom:10px;">
            <strong style="color:var(--text-primary);">Operational Assessment:</strong> ${escapeHtml(pred.recommended_action)}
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
        </section>

        <section class="grid-split-55-45 section-block">
          <div class="panel">
            <div class="panel-header">
              <div>
                <h3 class="panel-title">Feature Contribution Attribution</h3>
                <div class="mono" style="font-size:10.5px; color:var(--status-warn); margin-top:2px;">
                  ${escapeHtml(exp?.method || "Demonstration Attribution")}
                </div>
              </div>
              <span class="badge badge-warn">DEMO EXPLAINABILITY</span>
            </div>
            <div class="panel-body">
              <div class="callout info" style="margin-bottom:12px;">
                <span>${escapeHtml(exp?.disclaimer || "Feature attribution does not prove physical root cause.")}</span>
              </div>
              ${(exp?.contributions || [])
                .map((c) => {
                  const tierCls = c.impact_tier.toLowerCase();
                  return `
                    <div class="contrib-row">
                      <div>
                        <div style="font-size:12.5px; font-weight:600;">${escapeHtml(c.label)}</div>
                        <div class="mono" style="font-size:11px; color:var(--text-muted);">Observed: ${c.observed_value}${escapeHtml(c.unit)}</div>
                      </div>
                      <div class="contrib-track" title="Sensitivity share ${c.contribution_pct}%">
                        <div class="contrib-fill ${tierCls}" style="width:${Math.max(3, c.contribution_pct)}%"></div>
                      </div>
                      <div class="mono" style="text-align:right; font-weight:600;">${c.contribution_pct}%</div>
                      <div>${severityBadge(c.impact_tier === "High" ? "High" : c.impact_tier === "Moderate" ? "Medium" : "Low")}</div>
                    </div>
                  `;
                })
                .join("")}
            </div>
          </div>

          <div class="panel">
            <div class="panel-header">
              <h3 class="panel-title">Class Probability Breakdown</h3>
              <span class="mono" style="font-size:11px; color:var(--text-muted);">RandomForest predict_proba</span>
            </div>
            <div class="panel-body">
              ${Object.entries(pred.class_probabilities || {})
                .sort((a, b) => b[1] - a[1])
                .map(([cls, prob]) => {
                  const pct = (prob * 100).toFixed(1);
                  return `
                    <div style="margin-bottom:10px;">
                      <div style="display:flex; justify-content:space-between; font-size:12px; margin-bottom:4px;">
                        <span>${escapeHtml(cls)}</span>
                        <span class="mono">${pct}%</span>
                      </div>
                      <div class="health-bar-track">
                        <div class="health-bar-fill" style="width:${pct}%; background:${cls === "Normal" ? "var(--status-ok)" : "var(--accent-cyan)"}"></div>
                      </div>
                    </div>
                  `;
                })
                .join("")}
            </div>
          </div>
        </section>

        <section class="grid-2-col">
          <div class="panel">
            <div class="panel-header"><h3 class="panel-title">Pre-Prediction Trend — CPU &amp; Memory</h3></div>
            <div class="panel-body">
              <div class="chart-canvas-wrap medium"><canvas id="predCpuChart"></canvas></div>
              <div class="chart-canvas-wrap medium" style="margin-top:14px;"><canvas id="predMemChart"></canvas></div>
            </div>
          </div>
          <div class="panel">
            <div class="panel-header"><h3 class="panel-title">Pre-Prediction Trend — Latency &amp; Error Rate</h3></div>
            <div class="panel-body">
              <div class="chart-canvas-wrap medium"><canvas id="predLatChart"></canvas></div>
              <div class="chart-canvas-wrap medium" style="margin-top:14px;"><canvas id="predErrChart"></canvas></div>
            </div>
          </div>
        </section>
      `
          : emptyState("No prediction available", "Start telemetry monitoring to view failure predictions.")
      }
    `;

    if (pred) {
      const ts = data.pre_failure_trends.timestamps || [];
      const flags = data.pre_failure_trends.anomaly_flags || [];
      const defs = data.metric_definitions;

      renderTelemetryChart("predCpuChart", {
        label: defs.cpu_pct.label,
        unit: defs.cpu_pct.unit,
        timestamps: ts,
        values: data.pre_failure_trends.series.cpu_pct || [],
        anomalyFlags: flags,
        warnThreshold: defs.cpu_pct.warn,
        critThreshold: defs.cpu_pct.crit,
        showThresholdLabels: true,
        suggestedMax: 100,
      });
      renderTelemetryChart("predMemChart", {
        label: defs.memory_pct.label,
        unit: defs.memory_pct.unit,
        timestamps: ts,
        values: data.pre_failure_trends.series.memory_pct || [],
        anomalyFlags: flags,
        warnThreshold: defs.memory_pct.warn,
        critThreshold: defs.memory_pct.crit,
        showThresholdLabels: true,
        suggestedMax: 100,
      });
      renderTelemetryChart("predLatChart", {
        label: defs.network_latency_ms.label,
        unit: defs.network_latency_ms.unit,
        timestamps: ts,
        values: data.pre_failure_trends.series.network_latency_ms || [],
        anomalyFlags: flags,
        warnThreshold: defs.network_latency_ms.warn,
        critThreshold: defs.network_latency_ms.crit,
        showThresholdLabels: true,
      });
      renderTelemetryChart("predErrChart", {
        label: defs.error_rate_pct.label,
        unit: defs.error_rate_pct.unit,
        timestamps: ts,
        values: data.pre_failure_trends.series.error_rate_pct || [],
        anomalyFlags: flags,
        warnThreshold: defs.error_rate_pct.warn,
        critThreshold: defs.error_rate_pct.crit,
        color: "#f59e0b",
        showThresholdLabels: true,
      });
    }

    document.getElementById("predHostSelect")?.addEventListener("change", (e) => {
      state.predictionHost = e.target.value;
      renderFailurePrediction(root);
    });
  } catch (err) {
    root.innerHTML = errorState(err.message, "predRetryBtn");
    document.getElementById("predRetryBtn")?.addEventListener("click", () => renderFailurePrediction(root));
  }
}
