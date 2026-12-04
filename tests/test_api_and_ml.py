"""End-to-end backend, ML pipeline, and API tests for PULSE."""

from __future__ import annotations

from pathlib import Path
from fastapi.testclient import TestClient

from app.config import EVALUATION_JSON
from app.main import app


def test_health_and_static_shell():
    with TestClient(app) as client:
        r = client.get("/")
        assert r.status_code == 200
        assert "PULSE" in r.text

        h = client.get("/api/health")
        assert h.status_code == 200
        payload = h.json()
        assert payload["status"] == "healthy"
        assert payload["models_loaded"]["isolation_forest"] is True
        assert payload["models_loaded"]["failure_classifier"] is True


def test_overview_local_and_demo_modes():
    with TestClient(app) as client:
        ov_local = client.get("/api/overview?env=local&range=1h&host=all")
        assert ov_local.status_code == 200
        d1 = ov_local.json()
        assert d1["environment"] == "local"
        assert len(d1["hosts"]) == 1
        assert d1["hosts"][0]["source"] in ("live_os", "simulated")
        assert "cpu_pct" in d1["timeseries"]["series"]

        ov_demo = client.get("/api/overview?env=demo&range=30m&host=all")
        assert ov_demo.status_code == 200
        d2 = ov_demo.json()
        assert d2["environment"] == "demo"
        assert len(d2["hosts"]) == 5
        assert len(d2["timeseries"]["timestamps"]) > 5


def test_simulator_affects_telemetry_and_ml_predictions():
    with TestClient(app) as client:
        # Switch to demo for deterministic multi-host fault testing
        client.post("/api/environment", json={"environment": "demo"})

        start_res = client.post(
            "/api/simulator/start",
            json={"scenario_id": "memory_leak", "host_id": "worker-ml-01", "duration_sec": 60, "intensity": 1.2},
        )
        assert start_res.status_code == 200
        sim_data = start_res.json()
        assert sim_data["active_count"] >= 1

        # Collect a couple of cycles to let slope & rolling features ramp
        client.post("/api/monitoring/refresh?env=demo")
        client.post("/api/monitoring/refresh?env=demo")

        ov = client.get("/api/overview?env=demo&range=15m&host=worker-ml-01").json()
        host_snap = next(h for h in ov["hosts"] if h["host_id"] == "worker-ml-01")
        assert host_snap["source"] == "simulated"
        assert host_snap["memory_pct"] >= 70.0

        # Check prediction history logged simulated warning
        hist = client.get("/api/predictions/history?env=demo&search=worker-ml-01").json()
        assert hist["total"] >= 1
        assert any(item["source"] == "simulated" for item in hist["items"])

        # Reset simulator and restore local environment
        reset_res = client.post("/api/simulator/reset")
        assert reset_res.status_code == 200
        assert reset_res.json()["active_count"] == 0
        client.post("/api/environment", json={"environment": "local"})


def test_evaluation_integrity_and_real_metrics():
    if Path(EVALUATION_JSON).exists():
        Path(EVALUATION_JSON).unlink()

    with TestClient(app) as client:
        before = client.get("/api/evaluation")
        assert before.status_code == 200
        assert before.json()["evaluated"] is False

        run = client.post("/api/evaluation/run")
        assert run.status_code == 200
        ev = run.json()
        assert ev["evaluated"] is True
        assert 0.0 <= ev["primary_model"]["precision"] <= 1.0
        assert 0.0 <= ev["primary_model"]["recall"] <= 1.0
        assert 0.0 <= ev["primary_model"]["pr_auc"] <= 1.0
        assert len(ev["model_comparison"]) == 3
        cm = ev["primary_model"]["confusion_matrix"]
        assert cm["tn"] + cm["fp"] + cm["fn"] + cm["tp"] == ev["dataset_info"]["test_samples"]
