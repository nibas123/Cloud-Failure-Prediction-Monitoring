import { api } from "../api.js";
import {
  errorState,
  escapeHtml,
  loadingState,
  severityBadge,
  showToast,
  sourceBadge,
} from "../components.js";
import { state } from "../state.js";

export async function renderFailureSimulator(root, { silent = false } = {}) {
  if (!silent) {
    root.innerHTML = loadingState("Loading Failure Simulator console...");
  }
  try {
    const [simData, ovData] = await Promise.all([
      api.simulatorStatus(),
      api.overview({ env: state.environment, range: "15m", host: "all" }),
    ]);

    const hosts = simData.available_hosts || [];

    root.innerHTML = `
      <div class="page-header">
        <div class="page-title-block">
          <h1>Failure Simulator</h1>
          <p>Inject realistic infrastructure fault trajectories into the live telemetry stream and ML pipeline.</p>
        </div>
        <div class="page-actions">
          <span class="badge ${simData.active_count > 0 ? "badge-warn" : "badge-ok"}">${simData.active_count} Active Scenario(s)</span>
          <button class="btn btn-danger" id="simResetAllBtn" type="button">Reset All Simulations</button>
        </div>
      </div>

      <div class="callout info section-block">
        <span>
          Starting a scenario modifies actual backend telemetry metrics for the selected host, triggers Isolation Forest anomaly detection, updates the 30-minute RandomForest risk forecast, and records tagged <span class="mono">SIMULATED</span> events in Prediction History.
        </span>
      </div>

      <section class="sim-grid section-block">
        ${simData.scenarios
          .map((sc) => {
            const isRunning = sc.state === "Running";
            return `
              <article class="sim-card ${isRunning ? "running" : ""}">
                <div>
                  <div style="display:flex; justify-content:space-between; align-items:center; gap:8px; margin-bottom:6px;">
                    <strong style="font-size:14.5px;">${escapeHtml(sc.name)}</strong>
                    <span class="badge ${isRunning ? "badge-warn" : ""}">${isRunning ? `RUNNING · ${sc.remaining_sec}s left` : "IDLE"}</span>
                  </div>
                  <p style="margin:0 0 10px; font-size:12.5px; color:var(--text-secondary);">${escapeHtml(sc.description)}</p>
                  <div style="display:flex; gap:6px; flex-wrap:wrap; margin-bottom:10px;">
                    ${sc.metric_labels.map((lbl) => `<span class="badge">${escapeHtml(lbl)}</span>`).join("")}
                  </div>
                </div>

                <div>
                  <div style="display:grid; grid-template-columns: 1fr 110px; gap:8px; margin-bottom:10px;">
                    <div>
                      <label class="kv-label" for="simHost_${sc.id}" style="display:block; margin-bottom:3px;">Target Host</label>
                      <select class="select-input mono" id="simHost_${sc.id}" style="width:100%;" ${isRunning ? "disabled" : ""}>
                        ${hosts
                          .map(
                            (h) =>
                              `<option value="${escapeHtml(h.host_id)}" ${h.host_id === sc.target_host ? "selected" : ""}>${escapeHtml(h.host_id)}</option>`
                          )
                          .join("")}
                      </select>
                    </div>
                    <div>
                      <label class="kv-label" for="simDur_${sc.id}" style="display:block; margin-bottom:3px;">Duration (s)</label>
                      <input class="text-input mono" id="simDur_${sc.id}" type="number" min="20" max="600" value="${sc.default_duration_sec}" style="width:100%;" ${isRunning ? "disabled" : ""} />
                    </div>
                  </div>

                  <div style="display:flex; gap:8px; flex-wrap:wrap;">
                    <button class="btn btn-primary" data-sim-start="${sc.id}" type="button" ${isRunning ? "disabled" : ""}>Start Simulation</button>
                    <button class="btn btn-danger" data-sim-stop="${sc.id}" type="button" ${!isRunning ? "disabled" : ""}>Stop</button>
                    <button class="btn" data-sim-reset="${sc.id}" type="button">Reset</button>
                  </div>
                </div>
              </article>
            `;
          })
          .join("")}
      </section>

      <section class="panel">
        <div class="panel-header">
          <h3 class="panel-title">Live Pipeline Impact Across Monitored Hosts</h3>
          <span class="mono" style="font-size:11px; color:var(--text-muted);">Environment: ${escapeHtml(simData.environment.toUpperCase())}</span>
        </div>
        <div class="table-wrap">
          <table class="ops-table">
            <thead>
              <tr>
                <th>Host</th>
                <th>Origin</th>
                <th>CPU %</th>
                <th>Mem %</th>
                <th>Disk MB/s</th>
                <th>Net ms</th>
                <th>Err %</th>
                <th>Anomaly Score</th>
                <th>Predicted Risk</th>
              </tr>
            </thead>
            <tbody>
              ${(ovData.hosts || [])
                .map(
                  (h) => `
                <tr>
                  <td class="mono" style="color:var(--text-primary)">${escapeHtml(h.host_id)}</td>
                  <td>${sourceBadge(h.source)}</td>
                  <td class="mono">${h.cpu_pct}%</td>
                  <td class="mono">${h.memory_pct}%</td>
                  <td class="mono">${h.disk_io_mbps}</td>
                  <td class="mono">${h.network_latency_ms}</td>
                  <td class="mono">${h.error_rate_pct}%</td>
                  <td class="mono">${h.anomaly_score.toFixed(3)} ${h.is_anomaly ? "(ANOM)" : ""}</td>
                  <td>${severityBadge(h.risk_level)} <span class="mono" style="font-size:11px;">${(h.failure_risk_prob * 100).toFixed(0)}%</span></td>
                </tr>`
                )
                .join("")}
            </tbody>
          </table>
        </div>
      </section>
    `;

    root.querySelectorAll("[data-sim-start]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const sid = btn.dataset.simStart;
        const hostId = document.getElementById(`simHost_${sid}`)?.value;
        const dur = Number(document.getElementById(`simDur_${sid}`)?.value || 120);
        btn.disabled = true;
        try {
          await api.startSimulation({
            scenario_id: sid,
            host_id: hostId,
            duration_sec: Math.max(20, Math.min(600, dur)),
            intensity: 1.0,
          });
          showToast(`Started '${sid}' fault injection on ${hostId}.`);
          window.dispatchEvent(new CustomEvent("pulse:sim-changed"));
          renderFailureSimulator(root, { silent: true });
        } catch (e) {
          showToast(e.message, true);
          btn.disabled = false;
        }
      });
    });

    root.querySelectorAll("[data-sim-stop]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        await api.stopSimulation(btn.dataset.simStop);
        showToast(`Stopped simulation '${btn.dataset.simStop}'.`);
        window.dispatchEvent(new CustomEvent("pulse:sim-changed"));
        renderFailureSimulator(root, { silent: true });
      });
    });

    root.querySelectorAll("[data-sim-reset]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        await api.stopSimulation(btn.dataset.simReset);
        showToast("Scenario reset to baseline.");
        window.dispatchEvent(new CustomEvent("pulse:sim-changed"));
        renderFailureSimulator(root, { silent: true });
      });
    });

    document.getElementById("simResetAllBtn")?.addEventListener("click", async () => {
      await api.resetSimulations();
      showToast("All active fault simulations cleared.");
      window.dispatchEvent(new CustomEvent("pulse:sim-changed"));
      renderFailureSimulator(root, { silent: true });
    });
  } catch (err) {
    root.innerHTML = errorState(err.message, "simRetryBtn");
    document.getElementById("simRetryBtn")?.addEventListener("click", () => renderFailureSimulator(root));
  }
}
