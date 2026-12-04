# PULSE // Infrastructure Intelligence — Feature-Wise Project Documentation Guide

**Project Title:** AI-Driven Predictive Failure Detection and Explainable Resilience Management for Cloud Infrastructure  
**Purpose of This Document:** A non-technical, feature-by-feature guide written to help you prepare your M.Tech project report, thesis chapters, user manual, and viva presentation slides.

---

## 1. What Problem Does PULSE Solve?

In modern cloud environments, servers and microservices generate continuous streams of health measurements (CPU usage, memory consumption, disk activity, network response speed, traffic volume, and error rates). Traditional monitoring tools only raise an alert **after** something breaks or crosses a static limit—by which time users may already be experiencing slowdowns or outages.

**PULSE** acts as an intelligent operations console for Site Reliability Engineers (SREs) and cloud administrators. It helps them answer five practical operational questions from a single screen:
1. **What is happening across the infrastructure right now?**
2. **Which servers or services are behaving unusually compared to normal?**
3. **Which component is at risk of failing in the next 30 minutes?**
4. **Which health metrics contributed most to that warning?**
5. **What corrective action should the administrator take before an outage occurs?**

---

## 2. Overall Look, Feel, and Navigation Experience

PULSE is designed like a real commercial cloud operations console—focused on clarity, fast scanning, and operational precision rather than decorative clutter:
- **Dark-First Workspace:** Uses deep charcoal and muted slate surfaces to reduce eye strain during long monitoring sessions, reserving bright colors strictly for meaning:
  - **Cyan:** Active data streams and primary telemetry focus
  - **Green:** Healthy / normal operation
  - **Amber:** Warnings, unusual activity, or simulated scenarios
  - **Red:** Critical thresholds or high-severity failure alerts
- **Fixed Left Navigation Rail:** Gives one-click access to all **8 operational pages**, while displaying live indicator badges (`ON/OFF` monitoring status, current risk level, active anomaly count, and active simulation count).
- **Top Status Header:** Shows the current page breadcrumb, overall system health pill (`SYSTEM NOMINAL`, `MONITORING PAUSED`, or `ELEVATED RISK`), and a live clock.
- **Slide-Over Inspection Drawer:** Clicking an anomaly or a historical prediction opens a side panel with deeper details without navigating away from the current screen.

---

## 3. Data Modes & Truthfulness Guardrails

A key strength of PULSE—especially for an academic evaluation panel—is **data honesty**. The platform never disguises simulated faults or demo data as real outages:
- **Demo Mode (Default Presenter-Safe Mode):** Simulates a realistic 5-node cloud cluster (`API Gateway Cluster`, `PostgreSQL Primary`, `Session Cache Node`, `Inference Worker Pool`, and `Telemetry Collector`) with 45 minutes of pre-populated baseline telemetry and initial operational events. This ensures a presenter always sees a rich, reliable dashboard during demonstrations.
- **Local Mode:** Monitors the actual physical computer running PULSE in real time (measuring live CPU, RAM, Disk activity, local network latency, and live dashboard request/error rates).
- **Clear Origin Badges:** Every chart point, anomaly, prediction, and event carries an origin tag:
  - `DEMO CLUSTER` — Baseline demonstration cluster telemetry
  - `LIVE HOST` — Real measurements from the local machine
  - `SIMULATED` — Telemetry intentionally altered by the Failure Simulator
- **Separation of Concepts:** Unusual behaviour (*Anomaly Detection*) is kept strictly separate from failure likelihood (*Failure Prediction*), and feature explanations include a clear note explaining that statistical influence does not prove physical root cause.

---

## 4. Feature-by-Feature Breakdown

### Feature 1: Infrastructure Overview (Main Command Center)
The **Overview** page is the primary landing screen designed to summarize system health in seconds.

- **Workspace Controls:** Switch between `Local` and `Demo` modes, inspect the last-updated timestamp, trigger a manual `Refresh`, or toggle automatic background data collection (`Start Monitoring` / `Stop Monitoring`).
- **Simulation Banner:** Automatically displays a clear notice whenever a failure simulation is actively modifying system telemetry.
- **Four Differentiated Health Summary Blocks:**
  1. **Infrastructure Health:** Shows an overall `0–100` composite health score, status badge (`Operational`, `Degraded`, or `Critical`), visual health bar, active mode, and polling cadence.
  2. **Active Anomalies:** Displays the count of unacknowledged anomalies broken down by `Critical`, `High`, and `Medium` severity.
  3. **Predicted Failures (30m):** Highlights how many hosts face elevated risk, naming the highest-risk host, predicted failure type, and forecast probability.
  4. **Monitored Services:** Displays a compact node-status grid showing individual green/amber/red health dots for every monitored service.
- **Infrastructure Telemetry & Interactive Metric Inspector:**
  - Displays **6 real-time time-series charts**: *CPU Utilisation (%)*, *Memory Utilisation (%)*, *Disk I/O Throughput (MB/s)*, *Network Latency (ms)*, *Request Rate (req/s)*, and *Error Rate (%)*.
  - Includes a **Host Selector** (`All Hosts` or individual node) and **Time Window Filters** (`15m`, `30m`, `1h`, `6h`, `24h`).
  - Highlights abnormal periods directly on the graphs with warning/critical reference lines and shaded alert bands.
  - Clicking any of the 6 metric charts opens it in the **Metric Inspector** below for closer reading of Current, Window Mean, Window Peak, and Warning/Critical limits.
- **Failure Prediction Intelligence Panel:**
  - Summarizes the highest-risk component, predicted failure category, risk tier (`Low`, `Medium`, `High`, `Critical`), model probability, 30-minute horizon, first warning timestamp, and a plain-language **Recommended SRE Action**.
  - Includes a 3-step **Warning Timeline** (*First Warning -> Latest Evaluation -> Forecast Horizon*) and a direct shortcut to inspect explainability.
- **Recent Anomaly Activity & Infrastructure Events:**
  - Left side lists recent anomalies (Timestamp, Host, Metric, Observed Value vs. Expected Baseline, Severity, Status). Clicking any row opens the detail drawer where an operator can acknowledge it.
  - Right side displays a chronological feed of system events (e.g., anomaly alerts, failure predictions generated, simulation start/stop, and service recovery).

---

### Feature 2: Live Monitoring
Built for deep, host-by-host inspection when an engineer wants to focus on a single server or service.

- **Host & Time Controls:** Select any monitored host, switch time windows (`15m`, `30m`, `1h`, `6h`), and start or pause monitoring.
- **Node Posture Summary Strip:** Shows host name, service role, data origin badge, risk level, envelope status (`Normal Envelope` or `Anomaly Flagged`), region, live request rate, and error rate.
- **Four Detailed Threshold Charts:** Enlarged charts for *CPU Utilisation*, *Memory Utilisation*, *Disk I/O Throughput*, and *Network Latency*, each displaying explicit `NORMAL`, `WARNING`, or `CRITICAL` status badges and dashed threshold lines.
- **Host-Specific Event Stream:** Filters recent operational events down to only the selected host.

---

### Feature 3: Failure Prediction & Explainability
A dedicated predictive analysis workspace explaining **what might fail**, **when**, and **which metrics drove the warning**.

- **Host Focus Selector:** Automatically focuses on the highest-risk host or allows selecting any specific node manually.
- **Forecast Summary & Warning Timeline:** Displays the predicted failure category, probability percentage, risk level, 30-minute forecast window, first warning time, and recommended mitigation action.
- **Feature Contribution Attribution (Explainability):**
  - Visualizes how much each telemetry area (*CPU Utilisation & Slope*, *Memory Utilisation & Growth*, *Disk I/O Pressure*, *Network Latency & Trend*, *Error Rate & Escalation*, *Request Throughput*) contributed to the risk score using horizontal contribution bars and impact tiers (`High`, `Moderate`, `Low`).
  - Clearly tagged as **`DEMO EXPLAINABILITY`** with a prominent notice explaining that these weights measure model sensitivity (not confirmed physical root cause).
- **Class Probability Breakdown:** Shows how the AI distributes likelihood across normal operation and all 6 failure categories.
- **Pre-Prediction Metric Trends:** Displays historical charts for CPU, Memory, Network Latency, and Error Rate leading up to the current prediction.

---

### Feature 4: Anomaly Detection
Dedicated to identifying unusual system behaviour early—before or independent of full failure classification.

- **Clear Scope Notice:** Explicitly informs administrators that anomaly detection flags statistically unusual behaviour and does **not** by itself guarantee that a failure will occur.
- **Anomaly Score Timeline:** Plots the unsupervised anomaly index (`0.0` to `1.0`) over time with threshold markers and highlighted anomalous windows.
- **Detected Metric Deviations:** Ranks all 6 metrics by how far their current observed value deviates from the node's normal baseline.
- **Filterable Anomaly History:** Filter past anomalies by host or severity (`Critical`, `High`, `Medium`) and click **Acknowledge** once an operator reviews an alert.

---

### Feature 5: Failure Simulator (Interactive Live Demo Console)
One of the standout demonstration features for an M.Tech evaluation panel. Instead of faking warning labels on screen, the simulator injects realistic fault patterns into the **live telemetry stream**, causing the entire monitoring, anomaly detection, failure prediction, and logging pipeline to respond naturally.

- **Six Realistic Failure Scenarios:**
  1. **CPU Saturation:** Simulates runaway processing load causing latency spikes and request errors.
  2. **Gradual Memory Leak:** Simulates steadily climbing memory consumption approaching exhaustion.
  3. **Network Degradation:** Simulates network congestion, high latency jitter, dropped throughput, and timeout errors.
  4. **Disk I/O Overload:** Simulates heavy storage read/write bottlenecks slowing down host responsiveness.
  5. **Service Crash:** Simulates sudden service instability with surging error rates and collapsed request throughput.
  6. **Database Overload:** Simulates combined CPU, memory, disk, and latency pressure caused by query contention.
- **Interactive Controls per Scenario:** Choose target host, adjust simulation duration (`20–600 seconds`), and use **Start Simulation**, **Stop**, **Reset**, or **Reset All Simulations**.
- **Live Pipeline Impact Table:** Shows real-time CPU, Memory, Disk, Network Latency, Error Rate, Anomaly Score, and Predicted Risk across all hosts immediately after a fault is triggered.

---

### Feature 6: Prediction History (Audit & Verification Log)
Maintains a persistent, searchable log of every elevated risk prediction generated by the platform.

- **Search & Multi-Filter Bar:** Filter records by keyword (host, service, failure type, or prediction ID), risk severity (`Critical`, `High`, `Medium`), and date range (`From` / `To`).
- **Structured Audit Table:** Displays Timestamp, Host/Service, Predicted Failure + Origin badge, Risk Level, Score/Probability, Model Name, Actual Outcome, and Status with pagination (`Previous` / `Next`).
- **Outcome Verification Drawer:** Clicking any row opens its full saved details and feature contributions, allowing an administrator to record what actually happened (`Confirmed Failure`, `False Alarm`, or `Mitigated Early`).

---

### Feature 7: Model Performance (Evaluation & Benchmarking)
Provides honest, verifiable proof of how accurately the predictive models perform.

- **No Fabricated Numbers:** Before evaluation is run, the screen explicitly states **`NOT EVALUATED YET`** instead of showing hardcoded or made-up accuracy scores.
- **On-Demand Held-Out Evaluation:** Clicking **Run Held-Out Evaluation Now** evaluates the trained models on an unseen test split and reveals:
  - **Precision:** How often failure warnings were truly followed by pre-failure conditions.
  - **Recall (Sensitivity):** What share of actual pre-failure windows were successfully caught in advance.
  - **F1-Score:** Overall balance between Precision and Recall.
  - **PR-AUC:** Threshold-independent warning quality score.
  - **False-Positive Rate:** How often normal behaviour triggered false alarms.
  - **Mean Prediction Lead Time:** Average advance warning time (in minutes) before failure thresholds are crossed.
- **3-Model Comparison Table & Confusion Matrix:** Compares three classifiers side by side alongside a clear 2x2 Confusion Matrix (*True Negative, False Positive, False Negative, True Positive*) and an unsupervised anomaly baseline summary.

---

### Feature 8: Settings (Configuration & Data Management)
Allows operators to tailor PULSE to different environments and demonstration needs.

- **Environment & Sampling Settings:** Choose default mode (`demo` or `local`), set telemetry polling frequency (`1–30 seconds`), and adjust anomaly detection sensitivity.
- **Custom Metric Thresholds:** Edit Warning and Critical limits for all 6 telemetry metrics.
- **Data Reset Controls:** Clear accumulated telemetry, anomaly, prediction, and event logs—or reset logs together with model evaluation state—to start a fresh demonstration cleanly.

---

## 5. Suggested Structure for Your M.Tech Report Chapters

You can map the sections above directly into your M.Tech documentation:
- **Chapter 1 — Introduction & Motivation:** Section 1 (*What Problem Does PULSE Solve?*) + Section 3 (*Data Modes & Truthfulness Guardrails*).
- **Chapter 2 — System Overview & User Interface Design:** Section 2 (*Overall Look, Feel, and Navigation Experience*).
- **Chapter 3 — Functional Modules & Working:** Section 4 (*Features 1 through 8*), accompanied by screenshots of each page during normal operation and during a simulated Memory Leak or CPU Saturation event.
- **Chapter 4 — Experimental Validation & Demo Walkthrough:** Section 4 (*Feature 5: Failure Simulator*, *Feature 6: Prediction History*, and *Feature 7: Model Performance*).
- **Chapter 5 — Conclusion & Future Scope:** Summary of proactive prediction + explainability benefits, plus future integration with real production telemetry agents and automated remediation workflows.

---

## 6. Recommended Live Presentation Flow (5-Minute Viva Script)

1. **Start on Overview (`Demo` mode):** Point out the 4 health summary zones, the 6 live charts, and the `DEMO CLUSTER` origin tags. Click one chart to show the **Metric Inspector**.
2. **Show Anomaly Detection & Live Monitoring:** Briefly show per-host thresholds and explain why an anomaly alone does not guarantee failure.
3. **Trigger a Live Fault in Failure Simulator:** Start **Gradual Memory Leak** on `worker-ml-01` (or **CPU Saturation** on `prod-api-01`). Point out the live impact table updating immediately.
4. **Return to Overview & Failure Prediction:** Show the warning banner, the escalated 30-minute risk forecast, the warning timeline, and the **Feature Contribution Attribution** showing memory/CPU driving the alert.
5. **Show Prediction History & Model Performance:** Open the newly logged `SIMULATED` prediction in History, verify an outcome in the side drawer, and run **Held-Out Evaluation** on Model Performance to display real Precision, Recall, Lead Time, and Confusion Matrix results.
