import { api } from "../api.js";
import { renderTelemetryChart } from "../charts.js";
import {
  emptyState,
  errorState,
  escapeHtml,
  formatTimeShort,
  loadingState,
  severityBadge,
  showToast,
  sourceBadge,
} from "../components.js";
import { state } from "../state.js";

const LIVE_METRICS = ["cpu_pct", "memory_pct", "disk_io_mbps", "network_latency_ms"];

export async function renderLiveMonitoring(root, { silent = false } = {}) {
  if (!silent) {
    root.innerHTML = loadingState("Loading Live Monitoring workspace...");
  }
  try {
    const data = await api.telemetry({
      env: state.environment,
      range: state.liveRange,
      host: state.liveHost,
    });
    state.liveHost = data.selected_host || "all";
    const cur = data.current;

    root.innerHTML = `
      <div class="page-header">
        <div class="page-title-block">
          <h1>Live Monitoring</h1>
          <p>Per-host resource telemetry, threshold posture, and real-time abnormality flags.</p>
        </div>
        <div class="page-actions">
          <select class="select-input mono" id="liveHostSelect" aria-label="Select host">
            ${data.hosts
              .map(
                (h) =>
                  `<option value="${escapeHtml(h.host_id)}" ${h.host_id === data.selected_host ? "selected" : ""}>${escapeHtml(h.host_id)} — ${escapeHtml(h.service)}</option>`
              )
              .join("")}
          </select>
          <div class="segmented" role="group" aria-label="Live monitoring range">
            ${["15m", "30m", "1h", "6h"]
              .map(
                (r) =>
                  `<button class="segmented-btn ${data.range === r ? "active" : ""}" data-live-range="${r}" type="button">${r}</button>`
              )
              .join("")}
          </div>
          <button class="btn ${data.monitoring_enabled ? "btn-danger" : "btn-success"}" id="liveMonToggleBtn" type="button">
            ${data.monitoring_enabled ? "Stop Monitoring" : "Start Monitoring"}
          </button>
        </div>
      </div>

      ${
        cur
          ? `<section class="panel section-block">
               <div class="panel-body" style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:12px;">
                 <div style="display:flex; align-items:center; gap:10px; flex-wrap:wrap;">
                   <strong class="mono" style="font-size:15px;">${escapeHtml(cur.host_id)}</strong>
                   <span style="color:var(--text-secondary)">${escapeHtml(cur.service)}</span>
                   ${sourceBadge(cur.source)}
                   ${severityBadge(cur.risk_level)}
                   ${cur.is_anomaly ? `<span class="badge badge-warn">Anomaly Flagged</span>` : `<span class="badge badge-ok">Normal Envelope</span>`}
                 </div>
                 <div class="mono" style="font-size:12px; color:var(--text-secondary);">
                   Region: ${escapeHtml(cur.region)} · RPS: ${cur.request_rate} req/s · Err: ${cur.error_rate_pct}% · Sampled ${formatTimeShort(cur.timestamp)}
                 </div>
               </div>
             </section>`
          : ""
      }

      <section class="grid-telemetry-4 section-block">
        ${LIVE_METRICS.map((key) => {
          const def = data.metric_definitions[key];
          const val = cur ? cur[key] : 0;
          const th = data.thresholds?.[key] || { warn: def.warn, crit: def.crit };
          const statusLabel = val >= th.crit ? "CRITICAL" : val >= th.warn ? "WARNING" : "NORMAL";
          const statusCls = val >= th.crit ? "badge-critical" : val >= th.warn ? "badge-warn" : "badge-ok";
          return `
            <article class="panel">
              <div class="panel-header">
                <div>
                  <h3 class="panel-title">${escapeHtml(def.label)}</h3>
                  <div class="mono" style="font-size:11px; color:var(--text-muted);">
                    Warn ${th.warn}${escapeHtml(def.unit)} · Crit ${th.crit}${escapeHtml(def.unit)}
                  </div>
                </div>
                <div style="display:flex; align-items:center; gap:8px;">
                  <span class="badge ${statusCls}">${statusLabel}</span>
                  <span class="mono" style="font-size:16px; font-weight:700;">${val}${escapeHtml(def.unit)}</span>
                </div>
              </div>
              <div class="panel-body">
                <div class="chart-canvas-wrap tall">
                  <canvas id="liveChart_${key}"></canvas>
                </div>
              </div>
            </article>
          `;
        }).join("")}
      </section>

      <section class="panel">
        <div class="panel-header">
          <h3 class="panel-title">Recent Telemetry Events — ${escapeHtml(data.selected_host)}</h3>
          <span class="mono" style="font-size:11px; color:var(--text-muted);">${data.events.length} events</span>
        </div>
        ${
          data.events.length
            ? `<div class="event-list">
                ${data.events
                  .map(
                    (ev) => `
                  <div class="event-row">
                    <div class="event-row-top">
                      <span class="event-title">${escapeHtml(ev.title)}</span>
                      <div style="display:flex; gap:6px;">${sourceBadge(ev.source)} ${severityBadge(ev.severity)}</div>
                    </div>
                    <div class="event-desc">${escapeHtml(ev.description)}</div>
                    <div class="mono" style="font-size:10.5px; color:var(--text-muted);">${formatTimeShort(ev.timestamp)}</div>
                  </div>`
                  )
                  .join("")}
              </div>`
            : `<div class="panel-body">${emptyState("No host events yet", "Events for this node will appear when thresholds or anomalies trigger.")}</div>`
        }
      </section>
    `;

    LIVE_METRICS.forEach((key) => {
      const def = data.metric_definitions[key];
      const th = data.thresholds?.[key] || { warn: def.warn, crit: def.crit };
      renderTelemetryChart(`liveChart_${key}`, {
        label: def.label,
        unit: def.unit,
        timestamps: data.timeseries.timestamps || [],
        values: data.timeseries.series[key] || [],
        anomalyFlags: data.timeseries.anomaly_flags || [],
        warnThreshold: th.warn,
        critThreshold: th.crit,
        showThresholdLabels: true,
        suggestedMax: key === "cpu_pct" || key === "memory_pct" ? 100 : null,
      });
    });

    document.getElementById("liveHostSelect")?.addEventListener("change", (e) => {
      state.liveHost = e.target.value;
      renderLiveMonitoring(root);
    });

    root.querySelectorAll("[data-live-range]").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.liveRange = btn.dataset.liveRange;
        renderLiveMonitoring(root);
      });
    });

    document.getElementById("liveMonToggleBtn")?.addEventListener("click", async () => {
      const next = !data.monitoring_enabled;
      await api.toggleMonitoring(next);
      state.monitoringEnabled = next;
      window.dispatchEvent(new CustomEvent("pulse:monitoring-changed", { detail: next }));
      renderLiveMonitoring(root, { silent: true });
      showToast(next ? "Monitoring resumed." : "Monitoring paused.");
    });
  } catch (err) {
    root.innerHTML = errorState(err.message, "liveRetryBtn");
    document.getElementById("liveRetryBtn")?.addEventListener("click", () => renderLiveMonitoring(root));
  }
}
