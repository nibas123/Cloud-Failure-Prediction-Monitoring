# PULSE // Infrastructure Intelligence
**AI-Driven Predictive Failure Detection and Explainable Resilience Management for Cloud Infrastructure**

PULSE is a FastAPI + scikit-learn + Chart.js infrastructure intelligence platform combining real-time telemetry collection (`psutil` for Local OS + 5-node Demo Cluster), unsupervised Isolation Forest anomaly detection, supervised 30-minute failure prediction, perturbation-based explainability, and an interactive failure simulator.

## Quick Start (Local)

```bash
pip install -r requirements.txt
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000`.

## Cloud Deployment (Presenter-Safe Demo Default)

By default, `PULSE_DEFAULT_ENV=demo` boots the dashboard into the **Demo Cluster (5 nodes)** with 45 minutes of pre-seeded baseline telemetry so presenters have an immediately populated console (while still allowing a 1-click toggle to `Local` mode).

### Deploy on Render (Blueprint / Free Tier)
1. Sign in at https://dashboard.render.com and choose **New + -> Blueprint** (or **Web Service**).
2. Connect `nibas123/Cloud-Failure-Prediction-Monitoring` (`master` branch).
3. Render automatically reads `render.yaml` (`uvicorn app.main:app --host 0.0.0.0 --port $PORT`).

### Deploy on Hugging Face Spaces (Docker)
1. Create a new Space at https://huggingface.co/spaces using the **Docker** SDK (blank template).
2. Connect or push this repository; `Dockerfile` exposes port `7860` and defaults to `PULSE_DEFAULT_ENV=demo`.

## Documentation & Tests

- Full M.Tech report reference: `PROJECT_DOCUMENTATION.md`
- Automated test suite: `python -m pytest -v`
