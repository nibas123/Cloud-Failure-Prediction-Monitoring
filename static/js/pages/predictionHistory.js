import { api } from "../api.js";
import {
  emptyState,
  errorState,
  escapeHtml,
  formatDateTime,
  loadingState,
  openDrawer,
  severityBadge,
  showToast,
  sourceBadge,
} from "../components.js";
import { state } from "../state.js";

export async function renderPredictionHistory(root, { silent = false } = {}) {
  if (!silent) {
    root.innerHTML = loadingState("Loading Prediction History...");
  }
  try {
    const f = state.historyFilters;
    const data = await api.predictionHistory({
      env: state.environment,
      search: f.search,
      severity: f.severity,
      date_from: f.date_from,
      date_to: f.date_to,
      page: f.page,
      page_size: f.page_size,
    });

    root.innerHTML = `
      <div class="page-header">
        <div class="page-title-block">
          <h1>Prediction History</h1>
          <p>Persisted failure warnings, model confidence scores, origin labels, and outcome verification log.</p>
        </div>
        <div class="page-actions">
          <span class="badge mono">${data.total} total record(s)</span>
        </div>
      </div>

      <section class="panel section-block">
        <div class="panel-body" style="display:flex; gap:10px; flex-wrap:wrap; align-items:center;">
          <input class="text-input" id="histSearchInput" type="search" placeholder="Search host, service, failure type, ID..." value="${escapeHtml(f.search)}" style="min-width:240px; flex:1;" />
          <select class="select-input mono" id="histSevSelect" aria-label="Filter by severity">
            <option value="all" ${f.severity === "all" ? "selected" : ""}>All Risk Levels</option>
            <option value="Critical" ${f.severity === "Critical" ? "selected" : ""}>Critical</option>
            <option value="High" ${f.severity === "High" ? "selected" : ""}>High</option>
            <option value="Medium" ${f.severity === "Medium" ? "selected" : ""}>Medium</option>
          </select>
          <input class="text-input mono" id="histDateFrom" type="date" value="${escapeHtml(f.date_from)}" aria-label="From date" />
          <input class="text-input mono" id="histDateTo" type="date" value="${escapeHtml(f.date_to)}" aria-label="To date" />
          <button class="btn btn-primary" id="histApplyBtn" type="button">Apply Filters</button>
          <button class="btn" id="histClearBtn" type="button">Clear</button>
        </div>
      </section>

      <section class="panel">
        ${
          data.items.length
            ? `
          <div class="table-wrap">
            <table class="ops-table">
              <thead>
                <tr>
                  <th>Timestamp</th>
                  <th>Host / Service</th>
                  <th>Predicted Failure</th>
                  <th>Risk Level</th>
                  <th>Score / Prob</th>
                  <th>Model</th>
                  <th>Actual Outcome</th>
                  <th>Status</th>
                </tr>
              </thead>
              <tbody>
                ${data.items
                  .map(
                    (row, idx) => `
                  <tr class="clickable" data-pred-idx="${idx}" tabindex="0">
                    <td class="mono">${formatDateTime(row.timestamp)}</td>
                    <td>
                      <div class="mono" style="color:var(--text-primary)">${escapeHtml(row.host_id)}</div>
                      <div style="font-size:11px; color:var(--text-muted);">${escapeHtml(row.service)}</div>
                    </td>
                    <td>
                      <div style="color:var(--text-primary); font-weight:500;">${escapeHtml(row.predicted_failure)}</div>
                      <div style="margin-top:2px;">${sourceBadge(row.source)}</div>
                    </td>
                    <td>${severityBadge(row.risk_level)}</td>
                    <td class="mono">${(Number(row.probability) * 100).toFixed(1)}%</td>
                    <td class="mono" style="font-size:11px;">${escapeHtml(row.model_name)}</td>
                    <td><span class="badge">${escapeHtml(row.actual_outcome || "Pending")}</span></td>
                    <td><span class="badge">${escapeHtml(row.status)}</span></td>
                  </tr>`
                  )
                  .join("")}
              </tbody>
            </table>
          </div>
          <div class="panel-header" style="border-top:1px solid var(--border-subtle); border-bottom:none;">
            <span class="mono" style="font-size:11.5px; color:var(--text-secondary);">Page ${data.page} of ${data.total_pages}</span>
            <div style="display:flex; gap:8px;">
              <button class="btn btn-sm" id="histPrevBtn" type="button" ${data.page <= 1 ? "disabled" : ""}>Previous</button>
              <button class="btn btn-sm" id="histNextBtn" type="button" ${data.page >= data.total_pages ? "disabled" : ""}>Next</button>
            </div>
          </div>`
            : `<div class="panel-body">${emptyState("No prediction records found", "Predictions appear automatically when risk crosses the watch threshold, or when a failure simulation is started.")}</div>`
        }
      </section>
    `;

    const applyFilters = () => {
      state.historyFilters.search = document.getElementById("histSearchInput")?.value.trim() || "";
      state.historyFilters.severity = document.getElementById("histSevSelect")?.value || "all";
      state.historyFilters.date_from = document.getElementById("histDateFrom")?.value || "";
      state.historyFilters.date_to = document.getElementById("histDateTo")?.value || "";
      state.historyFilters.page = 1;
      renderPredictionHistory(root);
    };

    document.getElementById("histApplyBtn")?.addEventListener("click", applyFilters);
    document.getElementById("histSearchInput")?.addEventListener("keydown", (e) => {
      if (e.key === "Enter") applyFilters();
    });
    document.getElementById("histClearBtn")?.addEventListener("click", () => {
      state.historyFilters = { search: "", severity: "all", date_from: "", date_to: "", page: 1, page_size: 12 };
      renderPredictionHistory(root);
    });
    document.getElementById("histPrevBtn")?.addEventListener("click", () => {
      if (state.historyFilters.page > 1) {
        state.historyFilters.page -= 1;
        renderPredictionHistory(root);
      }
    });
    document.getElementById("histNextBtn")?.addEventListener("click", () => {
      if (state.historyFilters.page < data.total_pages) {
        state.historyFilters.page += 1;
        renderPredictionHistory(root);
      }
    });

    root.querySelectorAll("[data-pred-idx]").forEach((rowEl) => {
      const openPredDetail = () => {
        const rec = data.items[Number(rowEl.dataset.predIdx)];
        if (!rec) return;
        const contribs = rec.explanation?.contributions || [];
        openDrawer({
          eyebrow: `PREDICTION RECORD // ${rec.prediction_id}`,
          title: `${rec.predicted_failure} — ${rec.host_id}`,
          html: `
            <div style="display:flex; gap:8px; margin-bottom:14px; flex-wrap:wrap;">
              ${severityBadge(rec.risk_level)}
              ${sourceBadge(rec.source)}
              <span class="badge">${escapeHtml(rec.status)}</span>
            </div>
            <div class="panel" style="margin-bottom:14px;">
              <div class="panel-body">
                <div class="kv-item" style="margin-bottom:8px;"><span class="kv-label">Prediction Timestamp</span><span class="kv-val">${formatDateTime(rec.timestamp)}</span></div>
                <div class="kv-item" style="margin-bottom:8px;"><span class="kv-label">First Warned</span><span class="kv-val">${formatDateTime(rec.first_warned_at)}</span></div>
                <div class="kv-item" style="margin-bottom:8px;"><span class="kv-label">Probability / Horizon</span><span class="kv-val">${(Number(rec.probability) * 100).toFixed(1)}% within ${rec.horizon_minutes}m</span></div>
                <div class="kv-item"><span class="kv-label">Recommended Action</span><span style="font-size:12.5px; color:var(--text-secondary);">${escapeHtml(rec.recommended_action)}</span></div>
              </div>
            </div>
            ${
              contribs.length
                ? `<div class="panel" style="margin-bottom:14px;">
                     <div class="panel-header"><h3 class="panel-title">Recorded Feature Sensitivity (Demo)</h3></div>
                     <div class="panel-body">
                       ${contribs
                         .slice(0, 4)
                         .map(
                           (c) => `
                         <div style="display:flex; justify-content:space-between; font-size:12px; padding:4px 0;">
                           <span>${escapeHtml(c.label)}</span>
                           <span class="mono">${c.contribution_pct}%</span>
                         </div>`
                         )
                         .join("")}
                     </div>
                   </div>`
                : ""
            }
            <div class="panel">
              <div class="panel-header"><h3 class="panel-title">Verify Actual Outcome</h3></div>
              <div class="panel-body" style="display:flex; gap:8px; flex-wrap:wrap;">
                <button class="btn btn-sm btn-primary" id="markTruePosBtn" type="button">Confirmed Failure</button>
                <button class="btn btn-sm" id="markFalsePosBtn" type="button">False Alarm</button>
                <button class="btn btn-sm btn-success" id="markMitigatedBtn" type="button">Mitigated Early</button>
              </div>
            </div>
          `,
        });

        const verify = async (outcome) => {
          await api.updatePredictionOutcome(rec.prediction_id, outcome, "Verified");
          showToast(`Updated ${rec.prediction_id} outcome to '${outcome}'.`);
          document.getElementById("drawerCloseBtn")?.click();
          renderPredictionHistory(root, { silent: true });
        };
        document.getElementById("markTruePosBtn")?.addEventListener("click", () => verify("Confirmed Failure"));
        document.getElementById("markFalsePosBtn")?.addEventListener("click", () => verify("False Alarm"));
        document.getElementById("markMitigatedBtn")?.addEventListener("click", () => verify("Mitigated Early"));
      };
      rowEl.addEventListener("click", openPredDetail);
      rowEl.addEventListener("keydown", (e) => {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          openPredDetail();
        }
      });
    });
  } catch (err) {
    root.innerHTML = errorState(err.message, "histRetryBtn");
    document.getElementById("histRetryBtn")?.addEventListener("click", () => renderPredictionHistory(root));
  }
}
