"""REST API endpoints for PULSE // Infrastructure Intelligence."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

import pandas as pd
from fastapi import APIRouter, HTTPException, Query, Request

from app.config import DEMO_HOSTS, LOCAL_HOSTS, TELEMETRY_METRICS
from app.schemas import (
    EnvironmentChangeRequest,
    MonitoringToggleRequest,
    PredictionOutcomeUpdate,
    SettingsUpdateRequest,
    SimulatorStartRequest,
    SimulatorStopRequest,
)
from app.services.storage import utc_now_iso

router = APIRouter(prefix="/api", tags=["pulse"])

RANGE_MINUTES = {
    "15m": 15,
    "30m": 30,
    "1h": 60,
    "6h": 360,
    "24h": 1440,
}


def _ctx(request: Request):
    return (
        request.app.state.storage,
        request.app.state.ml,
        request.app.state.engine,
    )


def _format_timeseries(df: pd.DataFrame, host_id: str) -> Dict[str, Any]:
    if df.empty:
        return {
            "timestamps": [],
            "sources": [],
            "anomaly_flags": [],
            "anomaly_scores": [],
            "series": {k: [] for k in TELEMETRY_METRICS},
        }

    if host_id == "all":
        # Aggregate across hosts by timestamp bucket
        grouped = (
            df.groupby("timestamp", sort=True)
            .agg(
                {
                    "cpu_pct": "mean",
                    "memory_pct": "mean",
                    "disk_io_mbps": "mean",
                    "network_latency_ms": "mean",
                    "request_rate": "sum",
                    "error_rate_pct": "mean",
                    "anomaly_score": "max",
                    "is_anomaly": "max",
                    "source": lambda s: "simulated" if "simulated" in set(s) else s.iloc[-1],
                }
            )
            .reset_index()
        )
        work = grouped.tail(140)
    else:
        work = df[df["host_id"] == host_id].tail(140)

    return {
        "timestamps": work["timestamp"].astype(str).tolist(),
        "sources": work["source"].astype(str).tolist(),
        "anomaly_flags": [bool(v) for v in work["is_anomaly"].tolist()],
        "anomaly_scores": [round(float(v), 3) for v in work["anomaly_score"].tolist()],
        "series": {
            k: [round(float(v), 2) for v in work[k].tolist()]
            for k in TELEMETRY_METRICS
        },
    }


def _compute_health_score(snapshots: List[Dict[str, Any]]) -> int:
    if not snapshots:
        return 100
    penalties = []
    for s in snapshots:
        p = 0.0
        p += max(0.0, float(s["cpu_pct"]) - 72.0) * 0.7
        p += max(0.0, float(s["memory_pct"]) - 76.0) * 0.8
        p += max(0.0, float(s["network_latency_ms"]) - 40.0) * 0.25
        p += float(s["error_rate_pct"]) * 3.5
        p += float(s["failure_risk_prob"]) * 32.0
        if s["is_anomaly"]:
            p += 9.0
        penalties.append(min(92.0, p))
    avg_penalty = sum(penalties) / len(penalties)
    return int(max(8, min(100, round(100.0 - avg_penalty))))


def _select_primary_prediction(snapshots: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    if not snapshots:
        return None
    ranked = sorted(
        snapshots,
        key=lambda s: (float(s["failure_risk_prob"]), float(s["anomaly_score"])),
        reverse=True,
    )
    top = ranked[0]
    risk = top["risk_level"]
    status = (
        "Simulated Fault Active"
        if top["source"] == "simulated"
        else "Action Recommended"
        if risk in ("High", "Critical")
        else "Elevated Watch"
        if risk == "Medium"
        else "Nominal Monitoring"
    )

    timeline = []
    if top.get("first_warned_at"):
        timeline.append(
            {
                "stage": "First Warning",
                "timestamp": top["first_warned_at"],
                "detail": f"Model risk crossed watch threshold on {top['host_id']}.",
            }
        )
    timeline.append(
        {
            "stage": "Latest Evaluation",
            "timestamp": top["timestamp"],
            "detail": f"{top['predicted_category']} ({risk}, p={top['failure_risk_prob']:.2f}).",
        }
    )
    timeline.append(
        {
            "stage": "Forecast Horizon",
            "timestamp": f"+{top['horizon_minutes']}m window",
            "detail": top["recommended_action"],
        }
    )

    return {
        "host_id": top["host_id"],
        "service": top["service"],
        "source": top["source"],
        "scenario_id": top["scenario_id"],
        "predicted_category": top["predicted_category"],
        "risk_level": risk,
        "probability": top["failure_risk_prob"],
        "horizon_minutes": top["horizon_minutes"],
        "timestamp": top["timestamp"],
        "first_warned_at": top.get("first_warned_at") or None,
        "status": status,
        "model_name": top["model_name"],
        "recommended_action": top["recommended_action"],
        "explanation": top["explanation"],
        "class_probabilities": top["class_probabilities"],
        "timeline": timeline,
    }


@router.get("/health")
def get_health(request: Request) -> Dict[str, Any]:
    storage, ml, _ = _ctx(request)
    settings = storage.get_settings()
    return {
        "status": "healthy",
        "environment": settings.get("environment", "local"),
        "monitoring_enabled": settings.get("monitoring_enabled", True),
        "timestamp": utc_now_iso(),
        "models_loaded": {
            "isolation_forest": ml.if_model is not None,
            "failure_classifier": ml.rf_model is not None,
        },
    }


@router.get("/overview")
def get_overview(
    request: Request,
    env: Optional[str] = Query(default=None),
    range: str = Query(default="1h"),
    host: str = Query(default="all"),
) -> Dict[str, Any]:
    storage, _, engine = _ctx(request)
    settings = storage.get_settings()
    active_env = env or settings.get("environment", "local")
    minutes = RANGE_MINUTES.get(range, 60)

    snapshots = engine.get_latest_snapshots(environment=active_env)
    hosts_meta = LOCAL_HOSTS if active_env == "local" else DEMO_HOSTS
    if host != "all" and host not in {h["host_id"] for h in hosts_meta}:
        host = hosts_meta[0]["host_id"]

    df = storage.get_telemetry(environment=active_env, minutes=minutes, limit=1200)
    timeseries = _format_timeseries(df, host)

    anomalies = storage.get_anomalies(environment=active_env, limit=25)
    active_anomalies = [a for a in anomalies if a.get("status") == "Active"]
    events = storage.get_events(environment=active_env, limit=16)

    health_score = _compute_health_score(snapshots)
    health_status = (
        "Critical"
        if health_score < 55
        else "Degraded"
        if health_score < 80
        else "Operational"
    )

    predicted_failures_count = sum(
        1 for s in snapshots if s["risk_level"] in ("Medium", "High", "Critical")
    )
    healthy_services_count = sum(
        1 for s in snapshots if s["risk_level"] == "Low" and not s["is_anomaly"]
    )

    sim_status = engine.get_simulator_status()

    return {
        "environment": active_env,
        "monitoring_enabled": settings.get("monitoring_enabled", True),
        "sampling_interval_sec": settings.get("sampling_interval_sec", 3),
        "last_updated": snapshots[0]["timestamp"] if snapshots else utc_now_iso(),
        "range": range,
        "selected_host": host,
        "hosts": [
            {
                "host_id": s["host_id"],
                "service": s["service"],
                "role": s["role"],
                "region": s["region"],
                "source": s["source"],
                "risk_level": s["risk_level"],
                "is_anomaly": s["is_anomaly"],
                "anomaly_score": s["anomaly_score"],
                "failure_risk_prob": s["failure_risk_prob"],
                "cpu_pct": s["cpu_pct"],
                "memory_pct": s["memory_pct"],
                "disk_io_mbps": s["disk_io_mbps"],
                "network_latency_ms": s["network_latency_ms"],
                "request_rate": s["request_rate"],
                "error_rate_pct": s["error_rate_pct"],
            }
            for s in snapshots
        ],
        "metric_definitions": TELEMETRY_METRICS,
        "summary": {
            "health_score": health_score,
            "health_status": health_status,
            "active_anomalies": len(active_anomalies),
            "anomaly_severity_counts": {
                "Critical": sum(1 for a in active_anomalies if a.get("severity") == "Critical"),
                "High": sum(1 for a in active_anomalies if a.get("severity") == "High"),
                "Medium": sum(1 for a in active_anomalies if a.get("severity") == "Medium"),
            },
            "predicted_failures": predicted_failures_count,
            "monitored_services_total": len(snapshots),
            "monitored_services_healthy": healthy_services_count,
            "active_simulations": sim_status["active_count"],
        },
        "timeseries": timeseries,
        "primary_prediction": _select_primary_prediction(snapshots),
        "recent_anomalies": anomalies[:10],
        "recent_events": events[:12],
    }


@router.get("/telemetry")
def get_live_telemetry(
    request: Request,
    env: Optional[str] = Query(default=None),
    range: str = Query(default="30m"),
    host: str = Query(default="all"),
) -> Dict[str, Any]:
    storage, _, engine = _ctx(request)
    settings = storage.get_settings()
    active_env = env or settings.get("environment", "local")
    minutes = RANGE_MINUTES.get(range, 30)
    snapshots = engine.get_latest_snapshots(environment=active_env)

    target_host = host
    if target_host == "all" and snapshots:
        target_host = snapshots[0]["host_id"]

    df = storage.get_telemetry(environment=active_env, minutes=minutes, limit=1000)
    timeseries = _format_timeseries(df, target_host)
    selected_snap = next((s for s in snapshots if s["host_id"] == target_host), snapshots[0] if snapshots else None)
    events = storage.get_events(environment=active_env, host_id=target_host, limit=20)

    return {
        "environment": active_env,
        "monitoring_enabled": settings.get("monitoring_enabled", True),
        "selected_host": target_host,
        "range": range,
        "hosts": snapshots,
        "current": selected_snap,
        "metric_definitions": TELEMETRY_METRICS,
        "thresholds": settings.get("metric_thresholds"),
        "timeseries": timeseries,
        "events": events,
    }


@router.post("/monitoring/toggle")
def toggle_monitoring(request: Request, body: MonitoringToggleRequest) -> Dict[str, Any]:
    storage, _, _ = _ctx(request)
    updated = storage.update_settings({"monitoring_enabled": body.enabled})
    return {
        "monitoring_enabled": updated["monitoring_enabled"],
        "timestamp": utc_now_iso(),
    }


@router.post("/monitoring/refresh")
def refresh_monitoring(request: Request, env: Optional[str] = Query(default=None)) -> Dict[str, Any]:
    storage, _, engine = _ctx(request)
    active_env = env or storage.get_settings().get("environment", "local")
    snapshots = engine.collect_once(environment=active_env, persist=True)
    return {
        "refreshed": True,
        "environment": active_env,
        "count": len(snapshots),
        "timestamp": utc_now_iso(),
    }


@router.post("/environment")
def change_environment(request: Request, body: EnvironmentChangeRequest) -> Dict[str, Any]:
    storage, _, engine = _ctx(request)
    storage.update_settings({"environment": body.environment})
    engine.collect_once(environment=body.environment, persist=False)
    return {"environment": body.environment, "timestamp": utc_now_iso()}


@router.get("/predictions/current")
def get_current_prediction(
    request: Request,
    env: Optional[str] = Query(default=None),
    host: Optional[str] = Query(default=None),
) -> Dict[str, Any]:
    storage, _, engine = _ctx(request)
    active_env = env or storage.get_settings().get("environment", "local")
    snapshots = engine.get_latest_snapshots(environment=active_env)
    if host and host != "all":
        target = next((s for s in snapshots if s["host_id"] == host), None)
    else:
        target = sorted(
            snapshots,
            key=lambda s: (float(s["failure_risk_prob"]), float(s["anomaly_score"])),
            reverse=True,
        )[0] if snapshots else None

    if not target:
        raise HTTPException(status_code=404, detail="No host snapshots available.")

    df = storage.get_telemetry(environment=active_env, host_id=target["host_id"], minutes=60, limit=180)
    timeseries = _format_timeseries(df, target["host_id"])
    primary = _select_primary_prediction([target])

    return {
        "environment": active_env,
        "hosts": [
            {
                "host_id": s["host_id"],
                "service": s["service"],
                "risk_level": s["risk_level"],
                "failure_risk_prob": s["failure_risk_prob"],
                "predicted_category": s["predicted_category"],
            }
            for s in snapshots
        ],
        "prediction": primary,
        "pre_failure_trends": timeseries,
        "current_metrics": {k: target[k] for k in TELEMETRY_METRICS},
        "metric_definitions": TELEMETRY_METRICS,
    }


@router.get("/predictions/history")
def get_prediction_history(
    request: Request,
    env: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    severity: Optional[str] = Query(default="all"),
    date_from: Optional[str] = Query(default=None),
    date_to: Optional[str] = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=12, ge=5, le=100),
) -> Dict[str, Any]:
    storage, _, _ = _ctx(request)
    active_env = env if env in ("local", "demo") else None
    return storage.get_predictions(
        environment=active_env,
        search=search,
        severity=severity,
        date_from=date_from,
        date_to=date_to,
        page=page,
        page_size=page_size,
    )


@router.patch("/predictions/{prediction_id}")
def update_prediction(
    request: Request, prediction_id: str, body: PredictionOutcomeUpdate
) -> Dict[str, Any]:
    storage, _, _ = _ctx(request)
    ok = storage.update_prediction_outcome(prediction_id, body.actual_outcome, body.status)
    if not ok:
        raise HTTPException(status_code=404, detail="Prediction record not found.")
    return {"updated": True, "prediction_id": prediction_id}


@router.get("/anomalies")
def get_anomalies_workspace(
    request: Request,
    env: Optional[str] = Query(default=None),
    host: str = Query(default="all"),
    severity: str = Query(default="all"),
) -> Dict[str, Any]:
    storage, _, engine = _ctx(request)
    settings = storage.get_settings()
    active_env = env or settings.get("environment", "local")
    snapshots = engine.get_latest_snapshots(environment=active_env)
    target = (
        next((s for s in snapshots if s["host_id"] == host), snapshots[0] if snapshots else None)
        if host != "all"
        else sorted(snapshots, key=lambda s: float(s["anomaly_score"]), reverse=True)[0]
        if snapshots
        else None
    )

    df = storage.get_telemetry(environment=active_env, minutes=60, limit=300)
    target_id = target["host_id"] if target else "all"
    timeseries = _format_timeseries(df, target_id)
    history = storage.get_anomalies(environment=active_env, host_id=host, severity=severity, limit=60)

    return {
        "environment": active_env,
        "model_info": {
            "algorithm": "Isolation Forest (Unsupervised Novelty Detection)",
            "estimators": 160,
            "contamination": settings.get("anomaly_contamination", 0.06),
            "note": (
                "Isolation Forest identifies statistically unusual multi-variate telemetry behaviour "
                "relative to the normal operating envelope. An anomaly score is NOT a failure probability "
                "and does not independently establish that a failure will occur."
            ),
        },
        "hosts": [
            {
                "host_id": s["host_id"],
                "service": s["service"],
                "anomaly_score": s["anomaly_score"],
                "if_decision_function": s["if_decision_function"],
                "is_anomaly": s["is_anomaly"],
                "source": s["source"],
            }
            for s in snapshots
        ],
        "selected_host": target_id,
        "current_snapshot": target,
        "timeseries": timeseries,
        "history": history,
    }


@router.patch("/anomalies/{anomaly_id}")
def acknowledge_anomaly(request: Request, anomaly_id: str, status: str = Query(default="Acknowledged")) -> Dict[str, Any]:
    storage, _, _ = _ctx(request)
    ok = storage.update_anomaly_status(anomaly_id, status)
    if not ok:
        raise HTTPException(status_code=404, detail="Anomaly not found.")
    return {"updated": True, "anomaly_id": anomaly_id, "status": status}


@router.get("/simulator")
def get_simulator(request: Request) -> Dict[str, Any]:
    _, _, engine = _ctx(request)
    return engine.get_simulator_status()


@router.post("/simulator/start")
def start_simulator(request: Request, body: SimulatorStartRequest) -> Dict[str, Any]:
    _, _, engine = _ctx(request)
    try:
        return engine.start_simulation(
            scenario_id=body.scenario_id,
            host_id=body.host_id,
            duration_sec=body.duration_sec,
            intensity=body.intensity,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/simulator/stop")
def stop_simulator(request: Request, body: SimulatorStopRequest) -> Dict[str, Any]:
    _, _, engine = _ctx(request)
    return engine.stop_simulation(scenario_id=body.scenario_id)


@router.post("/simulator/reset")
def reset_simulator(request: Request) -> Dict[str, Any]:
    _, _, engine = _ctx(request)
    return engine.reset_simulations()


@router.get("/evaluation")
def get_evaluation(request: Request) -> Dict[str, Any]:
    storage, _, _ = _ctx(request)
    ev = storage.get_evaluation()
    if ev is None:
        return {
            "evaluated": False,
            "message": "Models have not been evaluated on the held-out benchmark split yet.",
        }
    return ev


@router.post("/evaluation/run")
def run_evaluation(request: Request) -> Dict[str, Any]:
    _, ml, _ = _ctx(request)
    return ml.run_evaluation()


@router.get("/settings")
def get_settings(request: Request) -> Dict[str, Any]:
    storage, _, _ = _ctx(request)
    return {
        "settings": storage.get_settings(),
        "metric_definitions": TELEMETRY_METRICS,
    }


@router.patch("/settings")
def update_settings(request: Request, body: SettingsUpdateRequest) -> Dict[str, Any]:
    storage, ml, _ = _ctx(request)
    patch = body.model_dump(exclude_none=True)
    retrain_needed = "anomaly_contamination" in patch
    updated = storage.update_settings(patch)
    if retrain_needed:
        ml.retrain_anomaly_contamination(float(updated["anomaly_contamination"]))
    return {"settings": updated, "retrained_anomaly_model": retrain_needed}


@router.post("/settings/reset-data")
def reset_runtime_data(request: Request, clear_evaluation: bool = Query(default=False)) -> Dict[str, Any]:
    storage, _, engine = _ctx(request)
    engine.reset_simulations()
    storage.reset_simulated_and_runtime_data(clear_evaluation=clear_evaluation)
    engine.collect_once(persist=True)
    return {"reset": True, "timestamp": utc_now_iso()}
