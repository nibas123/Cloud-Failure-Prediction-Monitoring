"""Telemetry collector (real psutil for Local OS + multi-node Demo cluster) and Fault Injection engine."""

from __future__ import annotations

import json
import math
import random
import socket
import threading
import time
import uuid
from collections import deque
from datetime import datetime, timedelta, timezone
from typing import Any, Deque, Dict, List, Optional

import psutil

from app.config import (
    DEMO_HOSTS,
    FAILURE_SCENARIOS,
    LOCAL_HOSTS,
    TELEMETRY_METRICS,
)
from app.services.ml_pipeline import MLPipeline
from app.services.storage import StorageManager, utc_now_iso


class RequestMetricsTracker:
    """Tracks real FastAPI HTTP request throughput and 5xx error rate over a sliding 15s window."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._events: Deque[tuple[float, int]] = deque(maxlen=4000)

    def record(self, status_code: int) -> None:
        now = time.monotonic()
        with self._lock:
            self._events.append((now, status_code))

    def snapshot(self, window_sec: float = 15.0) -> tuple[float, float]:
        now = time.monotonic()
        cutoff = now - window_sec
        with self._lock:
            while self._events and self._events[0][0] < cutoff:
                self._events.popleft()
            total = len(self._events)
            errors = sum(1 for _, code in self._events if code >= 500)
        rps = round(total / window_sec, 2)
        err_pct = round((errors / total * 100.0) if total > 0 else 0.0, 2)
        return rps, err_pct


class TelemetryEngine:
    """Collects telemetry, applies active failure simulations, and runs ML anomaly & prediction inference."""

    def __init__(self, storage: StorageManager, ml: MLPipeline, req_tracker: RequestMetricsTracker) -> None:
        self.storage = storage
        self.ml = ml
        self.req_tracker = req_tracker
        self._lock = threading.RLock()

        # Recent rolling window per (env, host_id)
        self._recent_windows: Dict[tuple[str, str], Deque[Dict[str, float]]] = {}
        # Latest inference snapshot per (env, host_id)
        self._latest_snapshots: Dict[tuple[str, str], Dict[str, Any]] = {}
        # First warning timestamp tracking for active risk episodes
        self._first_warned: Dict[tuple[str, str], str] = {}
        # Cooldowns to avoid spamming identical prediction/anomaly CSV rows every 3 seconds
        self._last_pred_logged: Dict[tuple[str, str], float] = {}
        self._last_anom_logged: Dict[tuple[str, str, str], float] = {}

        # Active fault simulations: key = scenario_id -> state dict
        self._active_simulations: Dict[str, Dict[str, Any]] = {}

        # psutil delta baseline for disk I/O
        self._last_disk_counters = psutil.disk_io_counters()
        self._last_disk_time = time.monotonic()
        psutil.cpu_percent(interval=None)  # prime cpu_percent

        self._bootstrap_initial_history()

    def _hosts_for_env(self, env: str) -> List[Dict[str, Any]]:
        return LOCAL_HOSTS if env == "local" else DEMO_HOSTS

    def _bootstrap_initial_history(self) -> None:
        """Ensure recent demo baseline history exists and collect an initial live sample for local."""
        recent_demo = self.storage.get_telemetry(environment="demo", minutes=30, limit=10)
        if recent_demo.empty:
            self._seed_demo_history(minutes=45, step_sec=60)

        # Populate recent windows from stored telemetry
        for env in ("local", "demo"):
            df = self.storage.get_telemetry(environment=env, limit=180)
            if not df.empty:
                for host in self._hosts_for_env(env):
                    hid = host["host_id"]
                    hdf = df[df["host_id"] == hid].tail(10)
                    win: Deque[Dict[str, float]] = deque(maxlen=15)
                    for _, row in hdf.iterrows():
                        win.append(
                            {
                                "cpu_pct": float(row["cpu_pct"]),
                                "memory_pct": float(row["memory_pct"]),
                                "disk_io_mbps": float(row["disk_io_mbps"]),
                                "network_latency_ms": float(row["network_latency_ms"]),
                                "request_rate": float(row["request_rate"]),
                                "error_rate_pct": float(row["error_rate_pct"]),
                            }
                        )
                    self._recent_windows[(env, hid)] = win

        # Collect fresh startup snapshots so both environments have current data
        self.collect_once(environment="local", persist=True)
        self.collect_once(environment="demo", persist=True)

    def _seed_demo_history(self, minutes: int = 45, step_sec: int = 60) -> None:
        """Generate realistic baseline demo telemetry points over the last 45 minutes."""
        now = datetime.now(timezone.utc)
        rng = random.Random(101)
        rows: List[Dict[str, Any]] = []
        steps = max(10, (minutes * 60) // step_sec)

        for i in range(steps):
            ts = (now - timedelta(seconds=(steps - i) * step_sec)).isoformat(timespec="seconds")
            phase = i / 8.0
            for host in DEMO_HOSTS:
                hid = host["host_id"]
                wave = math.sin(phase + hash(hid) % 5) * 4.5
                sample = {
                    "cpu_pct": round(max(3.0, min(88.0, host["cpu_base"] + wave + rng.gauss(0, 2.5))), 2),
                    "memory_pct": round(max(15.0, min(88.0, host["mem_base"] + wave * 0.35 + rng.gauss(0, 1.2))), 2),
                    "disk_io_mbps": round(max(1.0, host["disk_base"] + abs(wave) * 1.8 + rng.gauss(0, 3.5)), 2),
                    "network_latency_ms": round(max(1.2, host["lat_base"] + abs(wave) * 0.4 + rng.gauss(0, 1.1)), 2),
                    "request_rate": round(max(8.0, host["rps_base"] + wave * 6.0 + rng.gauss(0, 9.0)), 2),
                    "error_rate_pct": round(max(0.0, host["err_base"] + abs(rng.gauss(0, 0.06))), 3),
                }
                win = self._recent_windows.setdefault(("demo", hid), deque(maxlen=15))
                win.append(sample)
                feats = self.ml.build_feature_vector(sample, list(win))
                baselines = self._host_baselines(host)
                inf = self.ml.infer(feats, baselines, include_explanation=False)
                rows.append(
                    {
                        "timestamp": ts,
                        "environment": "demo",
                        "host_id": hid,
                        "service": host["service"],
                        "source": "demo_telemetry",
                        "scenario_id": "",
                        **sample,
                        "anomaly_score": inf["anomaly_score"],
                        "is_anomaly": inf["is_anomaly"],
                        "failure_risk_prob": inf["failure_risk_prob"],
                        "predicted_category": inf["predicted_category"],
                        "risk_level": inf["risk_level"],
                    }
                )
        self.storage.append_telemetry(rows)
        if not self.storage.get_events(environment="demo", limit=1):
            baseline_events = [
                {
                    "event_id": f"EVT-{uuid.uuid4().hex[:8].upper()}",
                    "timestamp": (now - timedelta(minutes=12)).isoformat(timespec="seconds"),
                    "environment": "demo",
                    "host_id": "prod-api-01",
                    "service": "API Gateway Cluster",
                    "severity": "Low",
                    "source": "demo_telemetry",
                    "title": "Cluster baseline verified",
                    "description": "All 5 demo cluster nodes operating within nominal latency and throughput envelopes.",
                },
                {
                    "event_id": f"EVT-{uuid.uuid4().hex[:8].upper()}",
                    "timestamp": (now - timedelta(minutes=6)).isoformat(timespec="seconds"),
                    "environment": "demo",
                    "host_id": "prod-db-01",
                    "service": "PostgreSQL Primary",
                    "severity": "Low",
                    "source": "demo_telemetry",
                    "title": "Isolation Forest baseline calibrated",
                    "description": "Unsupervised novelty detector synchronized against normal operating telemetry window.",
                },
                {
                    "event_id": f"EVT-{uuid.uuid4().hex[:8].upper()}",
                    "timestamp": (now - timedelta(minutes=2)).isoformat(timespec="seconds"),
                    "environment": "demo",
                    "host_id": "worker-ml-01",
                    "service": "Inference Worker Pool",
                    "severity": "Low",
                    "source": "demo_telemetry",
                    "title": "30-minute failure forecast active",
                    "description": "RandomForest risk predictor active across CPU, memory, disk I/O, network latency, and error streams.",
                },
            ]
            for ev in baseline_events:
                self.storage.append_event(ev)

    @staticmethod
    def _host_baselines(host: Dict[str, Any]) -> Dict[str, float]:
        return {
            "cpu_pct": float(host["cpu_base"]),
            "memory_pct": float(host["mem_base"]),
            "disk_io_mbps": float(host["disk_base"]),
            "network_latency_ms": float(host["lat_base"]),
            "request_rate": float(host["rps_base"]),
            "error_rate_pct": float(host["err_base"]),
        }

    def _measure_local_os(self) -> Dict[str, float]:
        """Measure actual local workstation metrics via psutil and ASGI request tracker."""
        cpu = float(psutil.cpu_percent(interval=None))
        mem = float(psutil.virtual_memory().percent)

        now = time.monotonic()
        disk_counters = psutil.disk_io_counters()
        dt = max(0.2, now - self._last_disk_time)
        if disk_counters is not None and self._last_disk_counters is not None:
            delta_bytes = max(
                0,
                (disk_counters.read_bytes - self._last_disk_counters.read_bytes)
                + (disk_counters.write_bytes - self._last_disk_counters.write_bytes),
            )
            disk_mbps = float(delta_bytes / (1024.0 * 1024.0) / dt)
        else:
            disk_mbps = 0.0
        self._last_disk_counters = disk_counters
        self._last_disk_time = now

        # Measure real TCP loopback round-trip latency
        t0 = time.perf_counter()
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(0.2)
            sock.connect_ex(("127.0.0.1", 8000))
            sock.close()
        except OSError:
            pass
        lat_ms = max(0.4, (time.perf_counter() - t0) * 1000.0)

        rps, err_pct = self.req_tracker.snapshot()
        return {
            "cpu_pct": round(cpu, 2),
            "memory_pct": round(mem, 2),
            "disk_io_mbps": round(disk_mbps, 2),
            "network_latency_ms": round(lat_ms, 2),
            "request_rate": round(rps, 2),
            "error_rate_pct": round(err_pct, 3),
        }

    def _generate_demo_sample(self, host: Dict[str, Any]) -> Dict[str, float]:
        t = time.time()
        phase = t / 18.0 + (hash(host["host_id"]) % 7)
        wave = math.sin(phase) * 4.0 + math.cos(phase * 0.5) * 2.0
        return {
            "cpu_pct": round(max(2.0, min(95.0, host["cpu_base"] + wave + random.gauss(0, 2.2))), 2),
            "memory_pct": round(max(12.0, min(95.0, host["mem_base"] + wave * 0.3 + random.gauss(0, 0.9))), 2),
            "disk_io_mbps": round(max(0.8, host["disk_base"] + abs(wave) * 1.6 + random.gauss(0, 3.0)), 2),
            "network_latency_ms": round(max(1.0, host["lat_base"] + abs(wave) * 0.45 + random.gauss(0, 1.0)), 2),
            "request_rate": round(max(5.0, host["rps_base"] + wave * 5.5 + random.gauss(0, 8.0)), 2),
            "error_rate_pct": round(max(0.0, host["err_base"] + abs(random.gauss(0, 0.05))), 3),
        }

    def _apply_simulations(
        self, env: str, host_id: str, sample: Dict[str, float]
    ) -> tuple[Dict[str, float], Optional[str]]:
        """Apply active fault injection trajectories to target host telemetry."""
        now_mono = time.monotonic()
        expired: List[str] = []
        active_scenario: Optional[str] = None
        modified = dict(sample)

        for sid, sim in list(self._active_simulations.items()):
            elapsed = now_mono - sim["started_mono"]
            if elapsed >= sim["duration_sec"]:
                expired.append(sid)
                continue
            if sim["environment"] != env or sim["target_host"] != host_id:
                continue

            active_scenario = sid
            progress = min(1.0, max(0.08, elapsed / sim["duration_sec"]))
            intensity = float(sim.get("intensity", 1.0))
            p = min(1.0, progress * intensity)

            if sid == "cpu_saturation":
                modified["cpu_pct"] = round(min(99.6, max(modified["cpu_pct"], 66.0 + 32.0 * p) + random.gauss(0, 1.4)), 2)
                modified["network_latency_ms"] = round(modified["network_latency_ms"] + 62.0 * (p ** 1.3), 2)
                modified["error_rate_pct"] = round(modified["error_rate_pct"] + 4.4 * (p ** 1.5), 3)
            elif sid == "memory_leak":
                modified["memory_pct"] = round(min(99.4, max(modified["memory_pct"], 71.0 + 27.0 * p) + random.gauss(0, 0.7)), 2)
                modified["cpu_pct"] = round(min(94.0, modified["cpu_pct"] + 26.0 * (p ** 1.2)), 2)
                modified["network_latency_ms"] = round(modified["network_latency_ms"] + 42.0 * (p ** 1.4), 2)
            elif sid == "network_degradation":
                modified["network_latency_ms"] = round(modified["network_latency_ms"] + 185.0 * p + abs(random.gauss(0, 9.0)), 2)
                modified["error_rate_pct"] = round(modified["error_rate_pct"] + 9.2 * (p ** 1.2), 3)
                modified["request_rate"] = round(max(12.0, modified["request_rate"] * max(0.32, 1.0 - 0.58 * p)), 2)
            elif sid == "disk_io_overload":
                modified["disk_io_mbps"] = round(modified["disk_io_mbps"] + 235.0 * p + abs(random.gauss(0, 10.0)), 2)
                modified["network_latency_ms"] = round(modified["network_latency_ms"] + 78.0 * (p ** 1.2), 2)
                modified["cpu_pct"] = round(min(96.0, modified["cpu_pct"] + 28.0 * p), 2)
            elif sid == "service_crash":
                modified["error_rate_pct"] = round(min(85.0, modified["error_rate_pct"] + 36.0 * p + abs(random.gauss(0, 2.0))), 3)
                modified["request_rate"] = round(max(1.0, modified["request_rate"] * max(0.05, 1.0 - 0.88 * p)), 2)
                modified["network_latency_ms"] = round(modified["network_latency_ms"] + 210.0 * p, 2)
            elif sid == "database_overload":
                modified["cpu_pct"] = round(min(98.8, max(modified["cpu_pct"], 68.0 + 28.0 * p)), 2)
                modified["memory_pct"] = round(min(97.5, max(modified["memory_pct"], 70.0 + 24.0 * p)), 2)
                modified["disk_io_mbps"] = round(modified["disk_io_mbps"] + 195.0 * p, 2)
                modified["network_latency_ms"] = round(modified["network_latency_ms"] + 130.0 * p, 2)
                modified["error_rate_pct"] = round(modified["error_rate_pct"] + 7.2 * (p ** 1.3), 3)

        for sid in expired:
            sim = self._active_simulations.pop(sid, None)
            if sim:
                self.storage.append_event(
                    {
                        "event_id": f"EVT-{uuid.uuid4().hex[:8].upper()}",
                        "timestamp": utc_now_iso(),
                        "environment": sim["environment"],
                        "host_id": sim["target_host"],
                        "service": sim["service"],
                        "severity": "Low",
                        "source": "simulated",
                        "title": "Service recovery",
                        "description": f"Simulation '{FAILURE_SCENARIOS[sid]['name']}' completed; telemetry returning to baseline.",
                    }
                )
        return modified, active_scenario

    def collect_once(self, environment: Optional[str] = None, persist: bool = True) -> List[Dict[str, Any]]:
        """Collect one cycle of telemetry across all hosts in the environment and run ML inference."""
        with self._lock:
            settings = self.storage.get_settings()
            env = environment or settings.get("environment", "local")
            hosts = self._hosts_for_env(env)
            ts = utc_now_iso()
            now_mono = time.monotonic()

            telemetry_rows: List[Dict[str, Any]] = []
            snapshots: List[Dict[str, Any]] = []

            for host in hosts:
                hid = host["host_id"]
                if env == "local":
                    raw_sample = self._measure_local_os()
                    base_source = "live_os"
                else:
                    raw_sample = self._generate_demo_sample(host)
                    base_source = "demo_telemetry"

                sample, active_scenario = self._apply_simulations(env, hid, raw_sample)
                source = "simulated" if active_scenario else base_source

                win = self._recent_windows.setdefault((env, hid), deque(maxlen=15))
                win.append(sample)
                features = self.ml.build_feature_vector(sample, list(win))
                baselines = self._host_baselines(host)
                inf = self.ml.infer(features, baselines)

                # Track warning start timestamp
                key = (env, hid)
                if inf["risk_level"] in ("Medium", "High", "Critical"):
                    if key not in self._first_warned:
                        self._first_warned[key] = ts
                else:
                    self._first_warned.pop(key, None)

                first_warned_at = self._first_warned.get(key, "")

                row = {
                    "timestamp": ts,
                    "environment": env,
                    "host_id": hid,
                    "service": host["service"],
                    "source": source,
                    "scenario_id": active_scenario or "",
                    **sample,
                    "anomaly_score": inf["anomaly_score"],
                    "is_anomaly": inf["is_anomaly"],
                    "failure_risk_prob": inf["failure_risk_prob"],
                    "predicted_category": inf["predicted_category"],
                    "risk_level": inf["risk_level"],
                }
                telemetry_rows.append(row)

                recommended_action = (
                    FAILURE_SCENARIOS[active_scenario]["recommended_action"]
                    if active_scenario and active_scenario in FAILURE_SCENARIOS
                    else self._default_recommendation(inf["predicted_category"], inf["risk_level"])
                )

                snapshot = {
                    **row,
                    "role": host["role"],
                    "region": host["region"],
                    "first_warned_at": first_warned_at,
                    "if_decision_function": inf["if_decision_function"],
                    "class_probabilities": inf["class_probabilities"],
                    "deviations": inf["deviations"],
                    "explanation": inf["explanation"],
                    "model_name": inf["model_name"],
                    "anomaly_model_name": inf["anomaly_model_name"],
                    "recommended_action": recommended_action,
                    "horizon_minutes": settings.get("prediction_horizon_minutes", 30),
                }
                self._latest_snapshots[key] = snapshot
                snapshots.append(snapshot)

                if persist:
                    self._persist_findings(snapshot, now_mono)

            if persist and telemetry_rows:
                self.storage.append_telemetry(telemetry_rows)

            return snapshots

    def _persist_findings(self, snap: Dict[str, Any], now_mono: float) -> None:
        env = snap["environment"]
        hid = snap["host_id"]
        ts = snap["timestamp"]

        # Log anomaly record when Isolation Forest flags anomaly (throttled per metric)
        if snap["is_anomaly"] and snap["deviations"]:
            top_dev = snap["deviations"][0]
            metric = top_dev["metric"]
            anom_key = (env, hid, metric)
            if now_mono - self._last_anom_logged.get(anom_key, 0.0) >= 18.0:
                self._last_anom_logged[anom_key] = now_mono
                sev = (
                    "Critical"
                    if snap["anomaly_score"] >= 0.78 or top_dev["breached"]
                    else "High"
                    if snap["anomaly_score"] >= 0.60
                    else "Medium"
                )
                anom_rec = {
                    "anomaly_id": f"ANM-{uuid.uuid4().hex[:8].upper()}",
                    "timestamp": ts,
                    "environment": env,
                    "host_id": hid,
                    "service": snap["service"],
                    "source": snap["source"],
                    "metric": metric,
                    "metric_label": top_dev["label"],
                    "observed_value": top_dev["observed"],
                    "expected_baseline": top_dev["expected"],
                    "unit": top_dev["unit"],
                    "anomaly_score": snap["anomaly_score"],
                    "severity": sev,
                    "status": "Active",
                    "description": (
                        f"Isolation Forest flagged multi-variate deviation on {hid} "
                        f"({top_dev['label']}: {top_dev['observed']}{top_dev['unit']} vs baseline {top_dev['expected']}{top_dev['unit']})."
                    ),
                }
                self.storage.append_anomaly(anom_rec)
                self.storage.append_event(
                    {
                        "event_id": f"EVT-{uuid.uuid4().hex[:8].upper()}",
                        "timestamp": ts,
                        "environment": env,
                        "host_id": hid,
                        "service": snap["service"],
                        "severity": sev,
                        "source": snap["source"],
                        "title": f"{top_dev['label']} anomaly detected",
                        "description": anom_rec["description"],
                    }
                )

        # Log prediction history when risk >= Medium (throttled per host)
        if snap["risk_level"] in ("Medium", "High", "Critical"):
            pred_key = (env, hid)
            if now_mono - self._last_pred_logged.get(pred_key, 0.0) >= 20.0:
                self._last_pred_logged[pred_key] = now_mono
                pred_rec = {
                    "prediction_id": f"PRD-{uuid.uuid4().hex[:8].upper()}",
                    "timestamp": ts,
                    "first_warned_at": snap["first_warned_at"] or ts,
                    "environment": env,
                    "host_id": hid,
                    "service": snap["service"],
                    "source": snap["source"],
                    "scenario_id": snap["scenario_id"],
                    "predicted_failure": snap["predicted_category"],
                    "risk_level": snap["risk_level"],
                    "probability": snap["failure_risk_prob"],
                    "horizon_minutes": snap["horizon_minutes"],
                    "model_name": snap["model_name"],
                    "actual_outcome": "Simulated Fault" if snap["source"] == "simulated" else "Pending",
                    "status": "Active Warning" if snap["risk_level"] in ("High", "Critical") else "Monitoring",
                    "recommended_action": snap["recommended_action"],
                    "explanation_json": json.dumps(snap["explanation"]),
                }
                self.storage.append_prediction(pred_rec)
                self.storage.append_event(
                    {
                        "event_id": f"EVT-{uuid.uuid4().hex[:8].upper()}",
                        "timestamp": ts,
                        "environment": env,
                        "host_id": hid,
                        "service": snap["service"],
                        "severity": snap["risk_level"],
                        "source": snap["source"],
                        "title": "Failure prediction generated",
                        "description": (
                            f"{snap['predicted_category']} predicted on {hid} "
                            f"within {snap['horizon_minutes']}m (p={snap['failure_risk_prob']:.2f}, {snap['risk_level']})."
                        ),
                    }
                )

    @staticmethod
    def _default_recommendation(category: str, risk_level: str) -> str:
        if risk_level == "Low" or category == "Normal":
            return "All telemetry dimensions operating within nominal bounds. Continue standard passive observation."
        for sc in FAILURE_SCENARIOS.values():
            if sc["category"] == category:
                return sc["recommended_action"]
        return "Inspect host resource utilization, correlate recent deployments, and verify downstream service health."

    # --- Simulator Controls ---
    def start_simulation(
        self,
        scenario_id: str,
        host_id: Optional[str] = None,
        duration_sec: Optional[int] = None,
        intensity: float = 1.0,
    ) -> Dict[str, Any]:
        if scenario_id not in FAILURE_SCENARIOS:
            raise ValueError(f"Unknown scenario: {scenario_id}")
        with self._lock:
            settings = self.storage.get_settings()
            env = settings.get("environment", "local")
            hosts = self._hosts_for_env(env)
            valid_ids = {h["host_id"]: h for h in hosts}

            sc = FAILURE_SCENARIOS[scenario_id]
            if env == "local":
                target = LOCAL_HOSTS[0]["host_id"]
            else:
                target = host_id if host_id in valid_ids else sc["default_host"]
                if target not in valid_ids:
                    target = hosts[0]["host_id"]

            service_name = valid_ids[target]["service"]
            dur = duration_sec or sc["default_duration_sec"]

            sim_state = {
                "scenario_id": scenario_id,
                "name": sc["name"],
                "category": sc["category"],
                "environment": env,
                "target_host": target,
                "service": service_name,
                "duration_sec": dur,
                "intensity": intensity,
                "started_at": utc_now_iso(),
                "started_mono": time.monotonic(),
                "status": "Running",
            }
            self._active_simulations[scenario_id] = sim_state
            # Clear cooldowns so immediate telemetry triggers visible alert/prediction
            self._last_pred_logged.pop((env, target), None)
            for m in sc["affected_metrics"]:
                self._last_anom_logged.pop((env, target, m), None)

            self.storage.append_event(
                {
                    "event_id": f"EVT-{uuid.uuid4().hex[:8].upper()}",
                    "timestamp": sim_state["started_at"],
                    "environment": env,
                    "host_id": target,
                    "service": service_name,
                    "severity": "High",
                    "source": "simulated",
                    "title": f"Simulation started: {sc['name']}",
                    "description": f"Injecting {sc['name']} fault pattern onto {target} for {dur}s (intensity {intensity:.1f}x).",
                }
            )
            # Trigger immediate collection steps so impact appears synchronously
            self.collect_once(environment=env, persist=True)
            return self.get_simulator_status()

    def stop_simulation(self, scenario_id: Optional[str] = None) -> Dict[str, Any]:
        with self._lock:
            targets = [scenario_id] if scenario_id else list(self._active_simulations.keys())
            for sid in targets:
                sim = self._active_simulations.pop(sid, None)
                if sim:
                    self.storage.append_event(
                        {
                            "event_id": f"EVT-{uuid.uuid4().hex[:8].upper()}",
                            "timestamp": utc_now_iso(),
                            "environment": sim["environment"],
                            "host_id": sim["target_host"],
                            "service": sim["service"],
                            "severity": "Low",
                            "source": "simulated",
                            "title": "Simulation stopped",
                            "description": f"Stopped '{sim['name']}' fault injection on {sim['target_host']}.",
                        }
                    )
            self.collect_once(persist=True)
            return self.get_simulator_status()

    def reset_simulations(self) -> Dict[str, Any]:
        with self._lock:
            self._active_simulations.clear()
            self._first_warned.clear()
            self._last_pred_logged.clear()
            self._last_anom_logged.clear()
            self.collect_once(persist=True)
            return self.get_simulator_status()

    def get_simulator_status(self) -> Dict[str, Any]:
        with self._lock:
            settings = self.storage.get_settings()
            env = settings.get("environment", "local")
            hosts = self._hosts_for_env(env)
            now_mono = time.monotonic()
            scenarios_list = []
            for sid, sc in FAILURE_SCENARIOS.items():
                active = self._active_simulations.get(sid)
                remaining = 0
                elapsed = 0
                state = "Idle"
                target_host = LOCAL_HOSTS[0]["host_id"] if env == "local" else sc["default_host"]
                if active:
                    elapsed = int(now_mono - active["started_mono"])
                    remaining = max(0, int(active["duration_sec"] - elapsed))
                    if remaining > 0:
                        state = "Running"
                        target_host = active["target_host"]
                    else:
                        self._active_simulations.pop(sid, None)

                scenarios_list.append(
                    {
                        **sc,
                        "metric_labels": [TELEMETRY_METRICS[m]["label"] for m in sc["affected_metrics"]],
                        "state": state,
                        "target_host": target_host,
                        "elapsed_sec": elapsed,
                        "remaining_sec": remaining,
                        "started_at": active["started_at"] if active and state == "Running" else None,
                    }
                )
            return {
                "environment": env,
                "available_hosts": [{"host_id": h["host_id"], "service": h["service"]} for h in hosts],
                "active_count": sum(1 for s in scenarios_list if s["state"] == "Running"),
                "scenarios": scenarios_list,
            }

    def get_latest_snapshots(self, environment: Optional[str] = None) -> List[Dict[str, Any]]:
        with self._lock:
            env = environment or self.storage.get_settings().get("environment", "local")
            hosts = self._hosts_for_env(env)
            result = []
            for h in hosts:
                snap = self._latest_snapshots.get((env, h["host_id"]))
                if snap is None:
                    self.collect_once(environment=env, persist=False)
                    snap = self._latest_snapshots.get((env, h["host_id"]))
                if snap:
                    result.append(snap)
            return result
