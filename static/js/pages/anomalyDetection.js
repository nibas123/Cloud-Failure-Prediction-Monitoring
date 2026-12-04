import { api } from "../api.js";
import { renderAnomalyScoreChart } from "../charts.js";
import {
  emptyState,
  errorState,
  escapeHtml,
  formatDateTime,
  formatTimeShort,
  loadingState,
  severityBadge,
  showToast,
  sourceBadge,
} from "../components.js";
import { state } from "../state.js";

export async function renderAnomalyDetection(root, { silent = false } = {}) {
  if (!silent) {
    root.innerHTML = loadingState("Loading Anomaly Detection diagnostics...");
  }
  try {
    const data = await api.anomalies({
      env: state.environment,
      host: state.anomalyHost,
      severity: state.anomalySeverity,
    });
    const cur = data.current_snapshot;

    root.innerHTML = `
      <div class="page-header">
        <div class="page-title-block">
          <h1>Anomaly Detection</h1>
          <p>Unsupervised Isolation Forest novelty detection, metric deviation scoring, and anomaly history.</p>
        </div>
        <div class="page-actions">
          <select class="select-input mono" id="anomHostSelect" aria-label="Filter anomalies by host">
            <option value="all" ${state.anomalyHost === "all" ? "selected" : ""}>All Hosts (Focus Peak)</option>
            ${data.hosts
              .map(
                (h) =>
                  `<option value="${escapeHtml(h.host_id)}" ${state.anomalyHost === h.host_id ? "selected" : ""}>${escapeHtml(h.host_id)} (${h.anomaly_score.toFixed(2)})</option>`
              )
              .join("")}
          </select>
          <select class="select-input mono" id="anomSevSelect" aria-label="Filter anomaly severity">
            <option value="all" ${state.anomalySeverity === "all" ? "selected" : ""}>All Severities</option>
            <option value="Critical" ${state.anomalySeverity === "Critical" ? "selected" : ""}>Critical</option>
            <option value="High" ${state.anomalySeverity === "High" ? "selected" : ""}>High</option>
            <option value="Medium" ${state.anomalySeverity === "Medium" ? "selected" : ""}>Medium</option>
          </select>
        </div>
      </div>

      <div class="callout info section-block">
        <div>
          <strong>Scope Clarification:</strong> ${escapeHtml(data.model_info.note)}
        </div>
      </div>

      <section class="grid-split-55-45 section-block">
        <div class="panel">
          <div class="panel-header">
            <div>
              <h3 class="panel-title">Anomaly Score Timeline — ${escapeHtml(data.selected_host)}</h3>
              <div class="mono" style="font-size:11px; color:var(--text-muted);">${escapeHtml(data.model_info.algorithm)} · contamination=${data.model_info.contamination}</div>
            </div>
            ${
              cur
                ? `<span class="badge ${cur.is_anomaly ? "badge-warn" : "badge-ok"}">${cur.is_anomaly ? "ANOMALOUS" : "NORMAL"} (${cur.anomaly_score.toFixed(3)})</span>`
                : ""
            }
          </div>
          <div class="panel-body">
            <div class="chart-canvas-wrap tall"><canvas id="anomTimelineChart"></canvas></div>
          </div>
        </div>

        <div class="panel">
          <div class="panel-header">
            <h3 class="panel-title">Detected Metric Deviations</h3>
            <span class="mono" style="font-size:11px; color:var(--text-muted);">Observed vs expected baseline</span>
          </div>
          <div class="panel-body">
            ${
              cur && cur.deviations
                ? cur.deviations
                    .map(
                      (d) => `
                  <div style="padding:8px 0; border-bottom:1px solid var(--border-subtle); display:flex; justify-content:space-between; align-items:center; gap:10px;">
                    <div>
                      <div style="font-weight:600; font-size:12.5px;">${escapeHtml(d.label)}</div>
                      <div class="mono" style="font-size:11px; color:var(--text-muted);">Expected: ${d.expected}${escapeHtml(d.unit)} · Warn: ${d.warn}${escapeHtml(d.unit)}</div>
                    </div>
                    <div style="text-align:right;">
                      <div class="mono" style="font-weight:700; color:${d.breached ? "var(--status-crit)" : d.deviation_index >= 1.2 ? "var(--status-warn)" : "var(--text-primary)"}">
                        ${d.observed}${escapeHtml(d.unit)}
                      </div>
                      <div class="mono" style="font-size:10.5px; color:var(--text-muted);">z-idx ${d.deviation_index}x</div>
                    </div>
                  </div>`
                    )
                    .join("")
                : emptyState("No host selected", "Select a host to inspect telemetry deviations.")
            }
          </div>
        </div>
      </section>

      <section class="panel">
        <div class="panel-header">
          <h3 class="panel-title">Anomaly History</h3>
          <span class="mono" style="font-size:11px; color:var(--text-muted);">${data.history.length} records</span>
        </div>
        ${
          data.history.length
            ? `<div class="table-wrap">
                <table class="ops-table">
                  <thead>
                    <tr>
                      <th>ID</th>
                      <th>Timestamp</th>
                      <th>Host</th>
                      <th>Metric</th>
                      <th>Observed</th>
                      <th>Baseline</th>
                      <th>Anomaly Score</th>
                      <th>Severity</th>
                      <th>Origin</th>
                      <th>Action</th>
                    </tr>
                  </thead>
                  <tbody>
                    ${data.history
                      .map(
                        (a) => `
                      <tr>
                        <td class="mono">${escapeHtml(a.anomaly_id)}</td>
                        <td class="mono">${formatDateTime(a.timestamp)}</td>
                        <td class="mono">${escapeHtml(a.host_id)}</td>
                        <td>${escapeHtml(a.metric_label || a.metric)}</td>
                        <td class="mono">${escapeHtml(a.observed_value)}${escapeHtml(a.unit)}</td>
                        <td class="mono">${escapeHtml(a.expected_baseline)}${escapeHtml(a.unit)}</td>
                        <td class="mono">${Number(a.anomaly_score).toFixed(3)}</td>
                        <td>${severityBadge(a.severity)}</td>
                        <td>${sourceBadge(a.source)}</td>
                        <td>
                          ${
                            a.status === "Active"
                              ? `<button class="btn btn-sm" data-ack-id="${escapeHtml(a.anomaly_id)}" type="button">Acknowledge</button>`
                              : `<span class="badge">${escapeHtml(a.status)}</span>`
                          }
                        </td>
                      </tr>`
                      )
                      .join("")}
                  </tbody>
                </table>
              </div>`
            : `<div class="panel-body">${emptyState("No anomalies match current filters", "All monitored telemetry points remain within Isolation Forest normal boundaries.")}</div>`
        }
      </section>
    `;

    renderAnomalyScoreChart(
      "anomTimelineChart",
      data.timeseries.timestamps || [],
      data.timeseries.anomaly_scores || [],
      data.timeseries.anomaly_flags || []
    );

    document.getElementById("anomHostSelect")?.addEventListener("change", (e) => {
      state.anomalyHost = e.target.value;
      renderAnomalyDetection(root);
    });
    document.getElementById("anomSevSelect")?.addEventListener("change", (e) => {
      state.anomalySeverity = e.target.value;
      renderAnomalyDetection(root);
    });
    root.querySelectorAll("[data-ack-id]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        await api.acknowledgeAnomaly(btn.dataset.ackId, "Acknowledged");
        showToast(`Anomaly ${btn.dataset.ackId} acknowledged.`);
        renderAnomalyDetection(root, { silent: true });
      });
    });
  } catch (err) {
    root.innerHTML = errorState(err.message, "anomRetryBtn");
    document.getElementById("anomRetryBtn")?.addEventListener("click", () => renderAnomalyDetection(root));
  }
}
