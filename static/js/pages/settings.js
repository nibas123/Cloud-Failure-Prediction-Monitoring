import { api } from "../api.js";
import { errorState, escapeHtml, loadingState, showToast } from "../components.js";
import { state } from "../state.js";

export async function renderSettings(root) {
  root.innerHTML = loadingState("Loading PULSE Settings...");
  try {
    const data = await api.getSettings();
    const s = data.settings;
    const defs = data.metric_definitions;

    root.innerHTML = `
      <div class="page-header">
        <div class="page-title-block">
          <h1>Settings</h1>
          <p>Configure telemetry sampling cadence, Isolation Forest sensitivity, alert thresholds, and local persistence.</p>
        </div>
      </div>

      <section class="grid-2-col section-block">
        <div class="panel">
          <div class="panel-header"><h3 class="panel-title">Collector &amp; Model Configuration</h3></div>
          <div class="panel-body">
            <div style="margin-bottom:12px;">
              <label class="kv-label" for="setEnvSelect" style="display:block; margin-bottom:4px;">Active Environment</label>
              <select class="select-input mono" id="setEnvSelect" style="width:100%;">
                <option value="local" ${s.environment === "local" ? "selected" : ""}>local — Live Host OS (psutil)</option>
                <option value="demo" ${s.environment === "demo" ? "selected" : ""}>demo — 5-Node Cloud Cluster</option>
              </select>
            </div>
            <div style="margin-bottom:12px;">
              <label class="kv-label" for="setIntervalInput" style="display:block; margin-bottom:4px;">Sampling Interval (seconds)</label>
              <input class="text-input mono" id="setIntervalInput" type="number" min="1" max="30" value="${s.sampling_interval_sec}" style="width:100%;" />
            </div>
            <div style="margin-bottom:14px;">
              <label class="kv-label" for="setContamInput" style="display:block; margin-bottom:4px;">Isolation Forest Contamination (0.01 - 0.25)</label>
              <input class="text-input mono" id="setContamInput" type="number" step="0.01" min="0.01" max="0.25" value="${s.anomaly_contamination}" style="width:100%;" />
            </div>
            <button class="btn btn-primary" id="saveCoreSettingsBtn" type="button">Save Collector &amp; Model Settings</button>
          </div>
        </div>

        <div class="panel">
          <div class="panel-header"><h3 class="panel-title">Local Data &amp; Evaluation Persistence</h3></div>
          <div class="panel-body">
            <p style="margin-top:0; font-size:12.5px; color:var(--text-secondary);">
              Telemetry, anomalies, prediction history, and evaluation benchmarks are stored locally in CSV/JSON files inside <span class="mono">data/</span>.
            </p>
            <div style="display:flex; gap:10px; flex-wrap:wrap;">
              <button class="btn btn-danger" id="resetRuntimeBtn" type="button">Clear Telemetry &amp; Event Logs</button>
              <button class="btn btn-danger" id="resetAllIncludingEvalBtn" type="button">Clear Logs &amp; Reset Evaluation</button>
            </div>
          </div>
        </div>
      </section>

      <section class="panel">
        <div class="panel-header"><h3 class="panel-title">Metric Warning &amp; Critical Thresholds</h3></div>
        <div class="table-wrap">
          <table class="ops-table">
            <thead>
              <tr>
                <th>Metric</th>
                <th>Unit</th>
                <th>Warn Threshold</th>
                <th>Critical Threshold</th>
              </tr>
            </thead>
            <tbody>
              ${Object.entries(defs)
                .map(([key, def]) => {
                  const th = s.metric_thresholds?.[key] || { warn: def.warn, crit: def.crit };
                  return `
                    <tr>
                      <td style="color:var(--text-primary); font-weight:500;">${escapeHtml(def.label)}</td>
                      <td class="mono">${escapeHtml(def.unit)}</td>
                      <td><input class="text-input mono" data-th-warn="${key}" type="number" step="0.1" value="${th.warn}" style="width:110px;" /></td>
                      <td><input class="text-input mono" data-th-crit="${key}" type="number" step="0.1" value="${th.crit}" style="width:110px;" /></td>
                    </tr>
                  `;
                })
                .join("")}
            </tbody>
          </table>
        </div>
        <div class="panel-body">
          <button class="btn btn-primary" id="saveThresholdsBtn" type="button">Save Metric Thresholds</button>
        </div>
      </section>
    `;

    document.getElementById("saveCoreSettingsBtn")?.addEventListener("click", async () => {
      const env = document.getElementById("setEnvSelect").value;
      const interval = Number(document.getElementById("setIntervalInput").value || 3);
      const contam = Number(document.getElementById("setContamInput").value || 0.06);
      await api.updateSettings({
        environment: env,
        sampling_interval_sec: Math.max(1, Math.min(30, interval)),
        anomaly_contamination: Math.max(0.01, Math.min(0.25, contam)),
      });
      state.environment = env;
      state.samplingIntervalSec = interval;
      window.dispatchEvent(new CustomEvent("pulse:env-changed", { detail: env }));
      showToast("Settings saved and Isolation Forest calibrated.");
    });

    document.getElementById("saveThresholdsBtn")?.addEventListener("click", async () => {
      const metric_thresholds = {};
      Object.keys(defs).forEach((key) => {
        const w = Number(root.querySelector(`[data-th-warn="${key}"]`).value);
        const c = Number(root.querySelector(`[data-th-crit="${key}"]`).value);
        metric_thresholds[key] = { warn: w, crit: c };
      });
      await api.updateSettings({ metric_thresholds });
      showToast("Metric thresholds updated.");
    });

    document.getElementById("resetRuntimeBtn")?.addEventListener("click", async () => {
      await api.resetData(false);
      showToast("Cleared runtime telemetry, anomalies, predictions, and events.");
    });

    document.getElementById("resetAllIncludingEvalBtn")?.addEventListener("click", async () => {
      await api.resetData(true);
      showToast("Cleared all runtime logs and reset model evaluation state.");
    });
  } catch (err) {
    root.innerHTML = errorState(err.message, "settingsRetryBtn");
    document.getElementById("settingsRetryBtn")?.addEventListener("click", () => renderSettings(root));
  }
}
