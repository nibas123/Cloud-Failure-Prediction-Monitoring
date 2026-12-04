import { api } from "../api.js";
import { errorState, escapeHtml, formatDateTime, loadingState, showToast } from "../components.js";

export async function renderModelPerformance(root) {
  root.innerHTML = loadingState("Checking model evaluation state...");
  try {
    const data = await api.getEvaluation();

    if (!data.evaluated) {
      root.innerHTML = `
        <div class="page-header">
          <div class="page-title-block">
            <h1>Model Performance</h1>
            <p>Held-out predictive benchmark metrics, confusion matrix, and classifier comparison.</p>
          </div>
          <div class="page-actions">
            <button class="btn btn-primary" id="runEvalBtn" type="button">Run Held-Out Evaluation</button>
          </div>
        </div>

        <div class="state-box" style="padding:48px 24px;">
          <span class="badge badge-warn" style="margin-bottom:12px;">NOT EVALUATED YET</span>
          <h3>Model evaluation has not been executed yet</h3>
          <p>
            To uphold strict data integrity, PULSE never displays fabricated accuracy, precision, or recall figures.
            Run the held-out stratified 75/25 evaluation pipeline to train and benchmark RandomForest, GradientBoosting,
            LogisticRegression, and IsolationForest on the pre-failure telemetry dataset.
          </p>
          <button class="btn btn-primary" id="runEvalPrimaryBtn" type="button">Run Held-Out Evaluation Now</button>
        </div>
      `;

      const triggerEval = async () => {
        root.innerHTML = loadingState("Training and evaluating models on held-out 25% split...");
        const res = await api.runEvaluation();
        showToast("Held-out model evaluation completed and persisted.");
        renderEvaluatedView(root, res);
      };
      document.getElementById("runEvalBtn")?.addEventListener("click", triggerEval);
      document.getElementById("runEvalPrimaryBtn")?.addEventListener("click", triggerEval);
      return;
    }

    renderEvaluatedView(root, data);
  } catch (err) {
    root.innerHTML = errorState(err.message, "evalRetryBtn");
    document.getElementById("evalRetryBtn")?.addEventListener("click", () => renderModelPerformance(root));
  }
}

function renderEvaluatedView(root, data) {
  const pm = data.primary_model;
  const cm = pm.confusion_matrix;
  const ds = data.dataset_info;
  const ifBase = data.isolation_forest_baseline;

  root.innerHTML = `
    <div class="page-header">
      <div class="page-title-block">
        <h1>Model Performance</h1>
        <p>Actual held-out evaluation metrics computed on ${ds.test_samples} stratified test windows.</p>
      </div>
      <div class="page-actions">
        <span class="badge badge-ok">Evaluated ${formatDateTime(data.evaluated_at)}</span>
        <button class="btn btn-primary" id="reRunEvalBtn" type="button">Re-run Evaluation</button>
      </div>
    </div>

    <div class="callout info section-block">
      <span>
        <strong>Evaluation Protocol:</strong> ${escapeHtml(ds.source)} · ${escapeHtml(ds.split_strategy)} · Train=${ds.train_samples}, Test=${ds.test_samples}, Decision threshold=${ds.decision_threshold}.
      </span>
    </div>

    <section class="grid-3-col section-block">
      <div class="panel"><div class="panel-body">
        <div class="kv-label">Precision</div>
        <div class="zone-big-num" style="margin:6px 0; color:var(--accent-cyan)">${(pm.precision * 100).toFixed(2)}%</div>
        <div class="section-subtitle">Share of failure warnings that actually preceded a failure window.</div>
      </div></div>
      <div class="panel"><div class="panel-body">
        <div class="kv-label">Recall (Sensitivity)</div>
        <div class="zone-big-num" style="margin:6px 0; color:var(--status-ok)">${(pm.recall * 100).toFixed(2)}%</div>
        <div class="section-subtitle">Fraction of true pre-failure episodes successfully caught.</div>
      </div></div>
      <div class="panel"><div class="panel-body">
        <div class="kv-label">F1-Score</div>
        <div class="zone-big-num" style="margin:6px 0;">${(pm.f1_score * 100).toFixed(2)}%</div>
        <div class="section-subtitle">Harmonic mean balancing false alarms against missed failures.</div>
      </div></div>
      <div class="panel"><div class="panel-body">
        <div class="kv-label">PR-AUC</div>
        <div class="zone-big-num" style="margin:6px 0; color:var(--accent-cyan)">${pm.pr_auc.toFixed(4)}</div>
        <div class="section-subtitle">Area under Precision-Recall curve across all risk thresholds.</div>
      </div></div>
      <div class="panel"><div class="panel-body">
        <div class="kv-label">False-Positive Rate</div>
        <div class="zone-big-num" style="margin:6px 0; color:var(--status-warn)">${(pm.false_positive_rate * 100).toFixed(2)}%</div>
        <div class="section-subtitle">Normal operating windows erroneously flagged as pre-failure.</div>
      </div></div>
      <div class="panel"><div class="panel-body">
        <div class="kv-label">Mean Prediction Lead Time</div>
        <div class="zone-big-num" style="margin:6px 0; color:var(--status-ok)">${pm.mean_lead_time_min} min</div>
        <div class="section-subtitle">Average advance warning time before threshold breach.</div>
      </div></div>
    </section>

    <section class="grid-split-55-45 section-block">
      <div class="panel">
        <div class="panel-header">
          <h3 class="panel-title">Model Comparison (Held-Out Split)</h3>
          <span class="mono" style="font-size:11px; color:var(--text-muted);">3 supervised classifiers</span>
        </div>
        <div class="table-wrap">
          <table class="ops-table">
            <thead>
              <tr>
                <th>Model</th>
                <th>Precision</th>
                <th>Recall</th>
                <th>F1</th>
                <th>PR-AUC</th>
                <th>FPR</th>
                <th>Lead Time</th>
              </tr>
            </thead>
            <tbody>
              ${data.model_comparison
                .map(
                  (m) => `
                <tr>
                  <td class="mono" style="color:var(--text-primary); font-weight:600;">${escapeHtml(m.model_name)}</td>
                  <td class="mono">${(m.precision * 100).toFixed(1)}%</td>
                  <td class="mono">${(m.recall * 100).toFixed(1)}%</td>
                  <td class="mono">${(m.f1_score * 100).toFixed(1)}%</td>
                  <td class="mono">${m.pr_auc.toFixed(4)}</td>
                  <td class="mono">${(m.false_positive_rate * 100).toFixed(2)}%</td>
                  <td class="mono">${m.mean_lead_time_min}m</td>
                </tr>`
                )
                .join("")}
            </tbody>
          </table>
        </div>
      </div>

      <div class="panel">
        <div class="panel-header">
          <h3 class="panel-title">Confusion Matrix — ${escapeHtml(pm.model_name)}</h3>
        </div>
        <div class="panel-body">
          <div class="cm-grid">
            <div></div>
            <div style="text-align:center; color:var(--text-muted); font-size:11px;">Pred Normal</div>
            <div style="text-align:center; color:var(--text-muted); font-size:11px;">Pred Failure</div>

            <div style="display:flex; align-items:center; color:var(--text-muted); font-size:11px;">Actual Normal</div>
            <div class="cm-cell tp-tn">
              <div class="cm-num">${cm.tn}</div>
              <div style="font-size:10.5px; color:var(--status-ok);">True Negative</div>
            </div>
            <div class="cm-cell fp-fn">
              <div class="cm-num">${cm.fp}</div>
              <div style="font-size:10.5px; color:var(--status-warn);">False Positive</div>
            </div>

            <div style="display:flex; align-items:center; color:var(--text-muted); font-size:11px;">Actual Failure</div>
            <div class="cm-cell fp-fn">
              <div class="cm-num">${cm.fn}</div>
              <div style="font-size:10.5px; color:var(--status-crit);">False Negative</div>
            </div>
            <div class="cm-cell tp-tn">
              <div class="cm-num">${cm.tp}</div>
              <div style="font-size:10.5px; color:var(--status-ok);">True Positive</div>
            </div>
          </div>
          <div style="margin-top:12px; font-size:12px; color:var(--text-secondary);">
            <strong>Unsupervised Isolation Forest Baseline:</strong> Deviation detection rate=${(ifBase.deviation_detection_rate * 100).toFixed(1)}%, Normal false-alarm rate=${(ifBase.normal_false_alarm_rate * 100).toFixed(2)}%. (${escapeHtml(ifBase.note)})
          </div>
        </div>
      </div>
    </section>
  `;

  document.getElementById("reRunEvalBtn")?.addEventListener("click", async () => {
    root.innerHTML = loadingState("Re-running held-out model evaluation...");
    const res = await api.runEvaluation();
    showToast("Evaluation metrics refreshed.");
    renderEvaluatedView(root, res);
  });
}
