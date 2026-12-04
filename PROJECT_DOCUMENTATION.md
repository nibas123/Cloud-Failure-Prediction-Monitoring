# PULSE // Infrastructure Intelligence — M.Tech Project Documentation Reference

**Project Title:** AI-Driven Predictive Failure Detection and Explainable Resilience Management for Cloud Infrastructure  
**Platform Identity:** PULSE // Infrastructure Intelligence  

---

## 1. Executive Summary & Abstract

Modern cloud and microservice infrastructures produce high-velocity multi-variate telemetry across compute, memory, storage, network, and application layers. Conventional threshold-based alerting reacts *after* service degradation has already breached Service Level Objectives (SLOs), leading to alert fatigue and delayed incident mitigation.

**PULSE** is a full-stack, dark-first infrastructure intelligence prototype built to demonstrate proactive failure prediction and explainable resilience management. It combines:
1. **Real-Time Telemetry Ingestion:** Live OS metrics via `psutil` and ASGI request instrumentation in **Local Environment**, alongside a realistic 5-node cloud topology in **Demo Environment**.
2. **Unsupervised Anomaly Detection:** `IsolationForest` trained strictly on nominal telemetry windows to flag out-of-distribution multi-variate deviations without conflating anomaly scores with failure probabilities.
3. **Supervised 30-Minute Failure Prediction:** A `RandomForestClassifier` trained on temporal sliding-window features (instantaneous values, rolling means, and rate-of-change slopes) to forecast imminent failure categories (`CPU Saturation`, `Memory Exhaustion`, `Network Degradation`, `Disk I/O Bottleneck`, `Service Crash`, `Database Overload`) within a 30-minute horizon.
4. **Transparent Explainability:** Perturbation-based feature sensitivity attribution highlighting which telemetry dimensions drove the model's risk score, explicitly labeled as a pre-SHAP demonstration surrogate that does not claim physical root-cause proof.
5. **Interactive Failure Simulation:** A fault-injection engine that alters actual backend telemetry trajectories so evaluators can observe anomaly triggers, risk escalation, explainability shifts, and audit logging end-to-end.

---

## 2. Problem Statement & Objectives

### Problem Statement
- Reactive threshold alerts fire too late to prevent cascading outages.
- Unsupervised anomaly detectors flag unusual behaviour but do not classify failure modes or predict failure horizons.
- Black-box ML predictions without feature-level explanations lack operator trust during high-stakes SRE triage.

### Core Objectives
1. Monitor live host/cluster telemetry continuously across CPU, Memory, Disk I/O, Network Latency, Request Rate, and Error Rate.
2. Separate **unsupervised anomaly detection** (novelty detection) from **supervised failure prediction** (30-minute risk probability).
3. Provide interpretable feature contribution breakdowns and actionable SRE mitigation recommendations.
4. Enable reproducible fault-injection simulations to validate detection and prediction latency.
5. Enforce strict data integrity: never fabricate evaluation metrics, never equate anomaly scores with failure probabilities, and clearly tag `LIVE HOST`, `DEMO CLUSTER`, and `SIMULATED` records.

---

## 3. System Architecture

```text
+-----------------------------------------------------------------------+
|                Frontend: PULSE Operations Console                     |
|   HTML5 + Modular Vanilla JS + CSS Design Tokens + Chart.js 4         |
|   8 Views: Overview, Live Monitoring, Failure Prediction, Anomaly     |
|   Detection, Failure Simulator, Prediction History, Model Perf,Cfg    |
+----------------------------------+------------------------------------+
                                   | REST / JSON (HTTP)
+----------------------------------v------------------------------------+
|                   Backend: FastAPI Application                        |
|   - ASGI Request Metrics Middleware (RPS & 5xx Error Rate)            |
|   - Async Background MonitorLoop (configurable polling interval)      |
|   - REST API Router (/api/overview, /api/telemetry, /api/simulator..) |
+---------+------------------------+------------------------+-----------+
          |                        |                        |
+---------v----------+   +---------v----------+   +---------v-----------+
| TelemetryEngine    |   | MLPipeline         |   | StorageManager      |
| - psutil (Local OS)|   | - StandardScaler   |   | - telemetry_hist.csv|
| - Demo 5-Node Sim  |   | - IsolationForest  |   | - anomaly_hist.csv  |
| - Fault Injector   |   | - RandomForestClf  |   | - prediction_his.csv|
|   (6 scenarios)    |   | - GradBoost & LogR |   | - events.json       |
|                    |   | - Perturbation XAI |   | - model_eval.json   |
+--------------------+   +--------------------+   +---------------------+
```

---

## 4. Directory & Module Structure

| Path | Responsibility |
| :--- | :--- |
| `app/main.py` | FastAPI lifespan management, ASGI request tracking middleware, static file serving |
| `app/config.py` | Paths, host topologies (`LOCAL_HOSTS`, `DEMO_HOSTS`), metric thresholds, fault scenarios, ML feature schema |
| `app/schemas.py` | Pydantic request/response validation schemas |
| `app/api/routes.py` | REST endpoints for overview, live telemetry, predictions, anomalies, simulator, evaluation, and settings |
| `app/services/telemetry_engine.py` | Live `psutil` collector, demo cluster generator, fault trajectory injection, and alert emission |
| `app/services/ml_pipeline.py` | Feature engineering, `IsolationForest`, `RandomForestClassifier`, perturbation explainability, and 75/25 held-out evaluation |
| `app/services/monitor_loop.py` | Async background task executing periodic collection and inference |
| `app/services/storage.py` | Thread-safe CSV and JSON persistence under `data/` |
| `static/css/` | Design tokens (`tokens.css`), shell layout (`layout.css`), and operational components (`components.css`) |
| `static/js/` | API client (`api.js`), state (`state.js`), Chart.js rendering (`charts.js`), UI helpers (`components.js`), and 8 page modules (`pages/*.js`) |
| `tests/test_api_and_ml.py` | Automated FastAPI `TestClient` suite verifying telemetry, simulator propagation, history, and evaluation integrity |

---

## 5. Telemetry & Feature Engineering

### Monitored Base Metrics
1. **CPU Utilisation (`cpu_pct`, `%`)**: Aggregate execution load across active cores.
2. **Memory Utilisation (`memory_pct`, `%`)**: Physical RAM consumption percentage.
3. **Disk I/O Throughput (`disk_io_mbps`, `MB/s`)**: Combined block read/write rate.
4. **Network Latency (`network_latency_ms`, `ms`)**: Loopback/service transport round-trip latency.
5. **Request Rate (`request_rate`, `req/s`)**: Inbound HTTP/service request throughput.
6. **Error Rate (`error_rate_pct`, `%`)**: HTTP 5xx / timeout failure percentage.

### Derived Temporal Features (14-Feature ML Vector)
To capture pre-failure *trends* rather than isolated snapshots, `MLPipeline.build_feature_vector()` computes:
- 6 instantaneous metrics (`cpu_pct`, `memory_pct`, `disk_io_mbps`, `network_latency_ms`, `request_rate`, `error_rate_pct`)
- 4 rate-of-change slopes (`cpu_slope`, `memory_slope`, `latency_slope`, `error_slope`) over the recent sliding window
- 4 rolling averages (`cpu_rolling_mean`, `memory_rolling_mean`, `disk_rolling_mean`, `latency_rolling_mean`)

---

## 6. Machine Learning & Explainability Methodology

### 6.1 Unsupervised Anomaly Detection (`IsolationForest`)
- **Purpose:** Detects statistically unusual telemetry combinations relative to normal operating envelopes.
- **Training:** Fitted solely on normal operating samples (`y == "Normal"`) with configurable `contamination` (default `0.06`).
- **Output:** Normalized anomaly index (`0.0` to `1.0`) derived from `decision_function()` plus binary outlier flag (`-1` vs `1`).
- **Design Rule:** Anomaly score is never presented as failure probability; unusual behaviour does not guarantee failure.

### 6.2 Supervised Failure Prediction (`RandomForestClassifier`)
- **Purpose:** Predicts probability of an impending failure within a 30-minute horizon across 7 classes (`Normal` + 6 fault categories).
- **Output:** Calibrated class probabilities (`failure_risk_prob = 1 - P(Normal)`), mapped to operational severity tiers (`Low`, `Medium`, `High`, `Critical`) using configurable thresholds.

### 6.3 Explainability (Pre-SHAP Surrogate)
- Computes local feature sensitivity by perturbing each telemetry group (metric + slope + rolling mean) toward nominal baseline values and measuring the resulting drop in `failure_risk_prob`.
- Outputs percentage contribution shares and impact tiers (`High`, `Moderate`, `Low`).
- **Integrity Disclaimer:** Explicitly marked in the UI as a demonstration perturbation surrogate until `SHAP TreeExplainer` is attached, and explicitly states that statistical attribution does not prove physical root cause.

### 6.4 Held-Out Model Evaluation
- Triggered on demand via **Model Performance -> Run Held-Out Evaluation** (`POST /api/evaluation/run`).
- Before evaluation is run, the UI strictly displays **"Not evaluated yet"** rather than fabricated numbers.
- Evaluates `RandomForestClassifier`, `GradientBoostingClassifier`, and `LogisticRegression` on a stratified 75% / 25% train-test split, reporting **Precision**, **Recall**, **F1-Score**, **PR-AUC**, **False-Positive Rate**, **Mean Prediction Lead Time (minutes)**, and **Confusion Matrix**.

---

## 7. Interactive Failure Simulation Scenarios

| Scenario ID | Failure Category | Primary Affected Metrics | Behavioral Pattern |
| :--- | :--- | :--- | :--- |
| `cpu_saturation` | CPU Saturation | CPU %, Network Latency, Error Rate | Compute saturation + request queueing latency spike |
| `memory_leak` | Memory Exhaustion | Memory %, CPU %, Network Latency | Monotonic heap growth + GC pause CPU overhead |
| `network_degradation` | Network Degradation | Network Latency, Error Rate, Request Rate | Congestion jitter + timeout errors + throughput drop |
| `disk_io_overload` | Disk I/O Bottleneck | Disk I/O MB/s, Network Latency, CPU % | Write queue saturation + I/O wait escalation |
| `service_crash` | Service Crash | Error Rate, Request Rate, Network Latency | HTTP 5xx surge + collapsed throughput |
| `database_overload` | Database Overload | CPU %, Memory %, Disk I/O, Latency, Error % | Connection-pool exhaustion and lock contention |

---

## 8. REST API Reference Summary

- `GET /api/health` — System health, environment, monitoring state, loaded models.
- `GET /api/overview?env=&range=&host=` — Complete Overview payload (health summary, 6 time-series metrics, primary prediction, anomaly feed, infrastructure events).
- `GET /api/telemetry?env=&range=&host=` — Per-host live telemetry and thresholds.
- `POST /api/monitoring/toggle` — Start or stop background telemetry collection.
- `POST /api/monitoring/refresh` — Force immediate telemetry sampling and inference cycle.
- `POST /api/environment` — Switch between `local` and `demo` environments.
- `GET /api/predictions/current` — Current risk forecast, timeline, class probabilities, and feature attribution.
- `GET /api/predictions/history` — Paginated, searchable, filterable prediction history.
- `PATCH /api/predictions/{prediction_id}` — Record verified actual incident outcome.
- `GET /api/anomalies` — Isolation Forest diagnostics, deviations, and anomaly history.
- `PATCH /api/anomalies/{anomaly_id}` — Acknowledge or update anomaly status.
- `GET /api/simulator`, `POST /api/simulator/start`, `POST /api/simulator/stop`, `POST /api/simulator/reset` — Fault injection lifecycle.
- `GET /api/evaluation`, `POST /api/evaluation/run` — Check or execute held-out model benchmarking.
- `GET /api/settings`, `PATCH /api/settings`, `POST /api/settings/reset-data` — Thresholds, contamination, polling interval, and persistence management.

---

## 9. Running & Testing the Project

```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. Start the FastAPI server
uvicorn app.main:app --host 127.0.0.1 --port 8000

# 3. Open the dashboard
# Navigate to http://127.0.0.1:8000

# 4. Run automated tests
python -m pytest -v
```

---

## 10. Future Enhancements
- Integrate native `shap.TreeExplainer` for exact Shapley value attribution on tree ensembles.
- Add Prometheus / OpenTelemetry (`OTLP`) exporters and multi-node agent collectors for distributed Kubernetes clusters.
- Incorporate sequence models (LSTM / Temporal Fusion Transformer) trained on public cloud trace datasets (e.g., Google Cluster Traces / Alibaba Cluster Data) for longer multi-horizon forecasting.
- Connect automated remediation webhooks (PagerDuty, Slack, Kubernetes HPA scaling policies) gated by human-in-the-loop approval.
