"""Machine Learning pipeline: Isolation Forest anomaly detection, Random Forest failure prediction,
perturbation-based explainability, and held-out model evaluation.
"""

from __future__ import annotations

import json
import threading
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import GradientBoostingClassifier, IsolationForest, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    average_precision_score,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
)
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler

from app.config import (
    FAILURE_CATEGORIES,
    FEATURE_COLUMNS,
    MODELS_DIR,
    TELEMETRY_METRICS,
)
from app.services.storage import StorageManager, utc_now_iso

IF_MODEL_PATH = MODELS_DIR / "isolation_forest.joblib"
IF_SCALER_PATH = MODELS_DIR / "if_scaler.joblib"
RF_MODEL_PATH = MODELS_DIR / "failure_rf.joblib"
RF_SCALER_PATH = MODELS_DIR / "rf_scaler.joblib"

NORMAL_BASELINE_VECTOR = {
    "cpu_pct": 32.0,
    "memory_pct": 56.0,
    "disk_io_mbps": 24.0,
    "network_latency_ms": 10.0,
    "request_rate": 160.0,
    "error_rate_pct": 0.15,
    "cpu_slope": 0.0,
    "memory_slope": 0.0,
    "latency_slope": 0.0,
    "error_slope": 0.0,
    "cpu_rolling_mean": 32.0,
    "memory_rolling_mean": 56.0,
    "disk_rolling_mean": 24.0,
    "latency_rolling_mean": 10.0,
}


def generate_training_dataset(seed: int = 42) -> Tuple[pd.DataFrame, np.ndarray, np.ndarray]:
    """Generate labeled multi-variate telemetry sequences with pre-failure lead windows.

    Returns:
        X_df: Feature DataFrame matching FEATURE_COLUMNS.
        y_category: Multi-class failure category labels.
        lead_minutes: Estimated lead time (minutes before failure threshold) for positive episodes.
    """
    rng = np.random.default_rng(seed)
    rows: List[Dict[str, float]] = []
    labels: List[str] = []
    leads: List[float] = []

    # 1. Normal operating samples (diverse host baselines)
    n_normal = 1800
    for _ in range(n_normal):
        cpu_b = rng.uniform(14.0, 56.0)
        mem_b = rng.uniform(35.0, 70.0)
        disk_b = rng.uniform(5.0, 75.0)
        lat_b = rng.uniform(2.0, 22.0)
        rps_b = rng.uniform(20.0, 340.0)
        err_b = rng.uniform(0.01, 0.55)

        cpu = float(np.clip(cpu_b + rng.normal(0, 5.5), 2.0, 75.0))
        mem = float(np.clip(mem_b + rng.normal(0, 3.0), 15.0, 79.0))
        disk = float(np.clip(disk_b + rng.normal(0, 10.0), 1.0, 130.0))
        lat = float(np.clip(lat_b + rng.normal(0, 2.8), 1.0, 36.0))
        rps = float(np.clip(rps_b + rng.normal(0, 22.0), 5.0, 410.0))
        err = float(np.clip(err_b + abs(rng.normal(0, 0.15)), 0.0, 1.2))

        rows.append(
            {
                "cpu_pct": cpu,
                "memory_pct": mem,
                "disk_io_mbps": disk,
                "network_latency_ms": lat,
                "request_rate": rps,
                "error_rate_pct": err,
                "cpu_slope": float(rng.normal(0, 0.8)),
                "memory_slope": float(rng.normal(0, 0.25)),
                "latency_slope": float(rng.normal(0, 0.5)),
                "error_slope": float(rng.normal(0, 0.04)),
                "cpu_rolling_mean": float(np.clip(cpu + rng.normal(0, 2.0), 2.0, 74.0)),
                "memory_rolling_mean": float(np.clip(mem + rng.normal(0, 1.5), 15.0, 78.0)),
                "disk_rolling_mean": float(np.clip(disk + rng.normal(0, 4.0), 1.0, 125.0)),
                "latency_rolling_mean": float(np.clip(lat + rng.normal(0, 1.2), 1.0, 35.0)),
            }
        )
        labels.append("Normal")
        leads.append(0.0)

    # 2. Failure trajectory samples across 6 distinct infrastructure failure classes
    samples_per_class = 260
    for category in FAILURE_CATEGORIES[1:]:
        for _ in range(samples_per_class):
            progress = float(rng.uniform(0.28, 1.0))  # 30-min pre-failure window progression
            lead_min = float(np.clip((1.0 - progress) * 30.0 + rng.uniform(1.0, 5.0), 2.0, 29.0))

            cpu = float(rng.uniform(25.0, 50.0))
            mem = float(rng.uniform(45.0, 68.0))
            disk = float(rng.uniform(12.0, 50.0))
            lat = float(rng.uniform(6.0, 18.0))
            rps = float(rng.uniform(110.0, 280.0))
            err = float(rng.uniform(0.05, 0.5))

            cpu_slope = float(rng.normal(0, 0.6))
            mem_slope = float(rng.normal(0, 0.2))
            lat_slope = float(rng.normal(0, 0.4))
            err_slope = float(rng.normal(0, 0.04))

            if category == "CPU Saturation":
                cpu = float(np.clip(62.0 + 36.0 * progress + rng.normal(0, 3.5), 55.0, 99.8))
                lat = float(np.clip(18.0 + 70.0 * (progress ** 1.4) + rng.normal(0, 5.0), 10.0, 180.0))
                err = float(np.clip(0.4 + 4.8 * (progress ** 1.7) + rng.normal(0, 0.4), 0.1, 14.0))
                cpu_slope = float(np.clip(2.2 + 5.0 * progress + rng.normal(0, 0.7), 0.8, 12.0))
                lat_slope = float(np.clip(1.5 + 4.2 * progress + rng.normal(0, 0.6), 0.2, 10.0))

            elif category == "Memory Exhaustion":
                mem = float(np.clip(70.0 + 27.5 * progress + rng.normal(0, 2.0), 66.0, 99.5))
                cpu = float(np.clip(40.0 + 30.0 * (progress ** 1.3) + rng.normal(0, 4.0), 30.0, 92.0))
                lat = float(np.clip(12.0 + 48.0 * (progress ** 1.5) + rng.normal(0, 4.0), 8.0, 140.0))
                mem_slope = float(np.clip(1.1 + 2.8 * progress + rng.normal(0, 0.3), 0.5, 6.0))
                cpu_slope = float(np.clip(0.8 + 1.8 * progress + rng.normal(0, 0.4), 0.1, 5.0))

            elif category == "Network Degradation":
                lat = float(np.clip(38.0 + 195.0 * progress + rng.normal(0, 12.0), 30.0, 380.0))
                err = float(np.clip(1.2 + 9.5 * (progress ** 1.3) + rng.normal(0, 0.8), 0.6, 24.0))
                rps = float(np.clip(rps * (1.0 - 0.55 * progress) + rng.normal(0, 14.0), 15.0, 350.0))
                lat_slope = float(np.clip(4.5 + 14.0 * progress + rng.normal(0, 1.5), 1.5, 32.0))
                err_slope = float(np.clip(0.3 + 1.2 * progress + rng.normal(0, 0.15), 0.05, 4.0))

            elif category == "Disk I/O Bottleneck":
                disk = float(np.clip(135.0 + 205.0 * progress + rng.normal(0, 14.0), 115.0, 390.0))
                lat = float(np.clip(22.0 + 88.0 * (progress ** 1.3) + rng.normal(0, 6.0), 15.0, 210.0))
                cpu = float(np.clip(48.0 + 32.0 * progress + rng.normal(0, 5.0), 35.0, 95.0))
                lat_slope = float(np.clip(1.8 + 5.0 * progress + rng.normal(0, 0.7), 0.4, 12.0))

            elif category == "Service Crash":
                err = float(np.clip(4.5 + 38.0 * progress + rng.normal(0, 3.0), 3.0, 75.0))
                rps = float(np.clip(rps * max(0.08, 1.0 - 0.88 * progress) + rng.normal(0, 8.0), 2.0, 260.0))
                lat = float(np.clip(32.0 + 210.0 * progress + rng.normal(0, 15.0), 20.0, 420.0))
                err_slope = float(np.clip(1.4 + 4.5 * progress + rng.normal(0, 0.5), 0.4, 12.0))
                lat_slope = float(np.clip(3.5 + 11.0 * progress + rng.normal(0, 1.8), 1.0, 28.0))

            elif category == "Database Overload":
                cpu = float(np.clip(64.0 + 31.0 * progress + rng.normal(0, 3.5), 55.0, 99.0))
                mem = float(np.clip(68.0 + 25.0 * progress + rng.normal(0, 2.5), 62.0, 97.5))
                disk = float(np.clip(125.0 + 185.0 * progress + rng.normal(0, 12.0), 100.0, 360.0))
                lat = float(np.clip(30.0 + 135.0 * progress + rng.normal(0, 9.0), 22.0, 310.0))
                err = float(np.clip(1.0 + 7.5 * (progress ** 1.4) + rng.normal(0, 0.6), 0.4, 22.0))
                cpu_slope = float(np.clip(1.8 + 3.8 * progress + rng.normal(0, 0.6), 0.5, 9.0))
                mem_slope = float(np.clip(0.7 + 1.6 * progress + rng.normal(0, 0.25), 0.2, 4.0))
                lat_slope = float(np.clip(2.8 + 8.5 * progress + rng.normal(0, 1.0), 0.8, 20.0))
                err_slope = float(np.clip(0.25 + 0.9 * progress + rng.normal(0, 0.12), 0.05, 3.0))

            rows.append(
                {
                    "cpu_pct": cpu,
                    "memory_pct": mem,
                    "disk_io_mbps": disk,
                    "network_latency_ms": lat,
                    "request_rate": rps,
                    "error_rate_pct": err,
                    "cpu_slope": cpu_slope,
                    "memory_slope": mem_slope,
                    "latency_slope": lat_slope,
                    "error_slope": err_slope,
                    "cpu_rolling_mean": float(np.clip(cpu - cpu_slope * 1.4, 5.0, 99.0)),
                    "memory_rolling_mean": float(np.clip(mem - mem_slope * 1.6, 15.0, 99.0)),
                    "disk_rolling_mean": float(np.clip(disk * 0.92 + rng.normal(0, 5.0), 2.0, 380.0)),
                    "latency_rolling_mean": float(np.clip(lat - lat_slope * 1.3, 1.5, 380.0)),
                }
            )
            labels.append(category)
            leads.append(lead_min)

    return pd.DataFrame(rows, columns=FEATURE_COLUMNS), np.array(labels), np.array(leads)


class MLPipeline:
    """Manages Isolation Forest anomaly detection, failure risk prediction, explainability, and evaluation."""

    def __init__(self, storage: StorageManager) -> None:
        self.storage = storage
        self._lock = threading.RLock()
        self.if_model: Optional[IsolationForest] = None
        self.if_scaler: Optional[StandardScaler] = None
        self.rf_model: Optional[RandomForestClassifier] = None
        self.rf_scaler: Optional[StandardScaler] = None
        self.models_ready = False
        self._load_or_bootstrap_models()

    def _load_or_bootstrap_models(self) -> None:
        with self._lock:
            if (
                IF_MODEL_PATH.exists()
                and IF_SCALER_PATH.exists()
                and RF_MODEL_PATH.exists()
                and RF_SCALER_PATH.exists()
            ):
                try:
                    self.if_model = joblib.load(IF_MODEL_PATH)
                    self.if_scaler = joblib.load(IF_SCALER_PATH)
                    self.rf_model = joblib.load(RF_MODEL_PATH)
                    self.rf_scaler = joblib.load(RF_SCALER_PATH)
                    self.models_ready = True
                    return
                except Exception:
                    pass
            self._train_runtime_models()

    def _train_runtime_models(self) -> None:
        settings = self.storage.get_settings()
        contamination = float(settings.get("anomaly_contamination", 0.06))
        X_df, y_cat, _ = generate_training_dataset(seed=42)

        # Train Isolation Forest strictly on normal operating telemetry
        normal_mask = y_cat == "Normal"
        X_normal = X_df[normal_mask].values
        if_scaler = StandardScaler()
        X_normal_scaled = if_scaler.fit_transform(X_normal)
        if_model = IsolationForest(
            n_estimators=160,
            contamination=contamination,
            random_state=42,
            n_jobs=1,
        )
        if_model.fit(X_normal_scaled)

        # Train RandomForest multi-class failure risk predictor
        rf_scaler = StandardScaler()
        X_all_scaled = rf_scaler.fit_transform(X_df.values)
        rf_model = RandomForestClassifier(
            n_estimators=180,
            max_depth=14,
            min_samples_leaf=3,
            class_weight="balanced",
            random_state=42,
            n_jobs=1,
        )
        rf_model.fit(X_all_scaled, y_cat)

        joblib.dump(if_model, IF_MODEL_PATH)
        joblib.dump(if_scaler, IF_SCALER_PATH)
        joblib.dump(rf_model, RF_MODEL_PATH)
        joblib.dump(rf_scaler, RF_SCALER_PATH)

        self.if_model = if_model
        self.if_scaler = if_scaler
        self.rf_model = rf_model
        self.rf_scaler = rf_scaler
        self.models_ready = True

    def retrain_anomaly_contamination(self, contamination: float) -> None:
        with self._lock:
            self.storage.update_settings({"anomaly_contamination": contamination})
            self._train_runtime_models()

    def build_feature_vector(
        self, current: Dict[str, float], recent_history: List[Dict[str, float]]
    ) -> Dict[str, float]:
        """Compute instantaneous + temporal slope + rolling mean features from recent host telemetry."""
        hist = recent_history[-6:] if recent_history else [current]
        cpus = [float(h.get("cpu_pct", current["cpu_pct"])) for h in hist]
        mems = [float(h.get("memory_pct", current["memory_pct"])) for h in hist]
        disks = [float(h.get("disk_io_mbps", current["disk_io_mbps"])) for h in hist]
        lats = [float(h.get("network_latency_ms", current["network_latency_ms"])) for h in hist]
        errs = [float(h.get("error_rate_pct", current["error_rate_pct"])) for h in hist]

        def slope(vals: List[float]) -> float:
            if len(vals) < 2:
                return 0.0
            return float((vals[-1] - vals[0]) / max(1, len(vals) - 1))

        return {
            "cpu_pct": float(current["cpu_pct"]),
            "memory_pct": float(current["memory_pct"]),
            "disk_io_mbps": float(current["disk_io_mbps"]),
            "network_latency_ms": float(current["network_latency_ms"]),
            "request_rate": float(current["request_rate"]),
            "error_rate_pct": float(current["error_rate_pct"]),
            "cpu_slope": slope(cpus),
            "memory_slope": slope(mems),
            "latency_slope": slope(lats),
            "error_slope": slope(errs),
            "cpu_rolling_mean": float(np.mean(cpus)),
            "memory_rolling_mean": float(np.mean(mems)),
            "disk_rolling_mean": float(np.mean(disks)),
            "latency_rolling_mean": float(np.mean(lats)),
        }

    def infer(
        self,
        features: Dict[str, float],
        host_baselines: Optional[Dict[str, float]] = None,
        include_explanation: bool = True,
    ) -> Dict[str, Any]:
        """Run both Isolation Forest anomaly scoring and Random Forest 30m failure prediction."""
        with self._lock:
            if not self.models_ready:
                self._train_runtime_models()

            vec = np.array([[features[c] for c in FEATURE_COLUMNS]], dtype=float)

            # 1. Isolation Forest (Anomaly Detection — NOT failure probability)
            assert self.if_scaler is not None and self.if_model is not None
            x_if = self.if_scaler.transform(vec)
            raw_decision = float(self.if_model.decision_function(x_if)[0])
            if_pred = int(self.if_model.predict(x_if)[0])  # -1 anomaly, 1 normal
            # Convert decision_function (typically [-0.35, +0.25]) into a 0..1 anomaly severity index
            anomaly_score = float(np.clip(0.5 - raw_decision * 2.1, 0.0, 1.0))
            is_anomaly = bool(if_pred == -1)

            # 2. Random Forest Classifier (30-min Failure Prediction)
            assert self.rf_scaler is not None and self.rf_model is not None
            x_rf = self.rf_scaler.transform(vec)
            probs = self.rf_model.predict_proba(x_rf)[0]
            classes = list(self.rf_model.classes_)
            class_probs = {cls: float(p) for cls, p in zip(classes, probs)}
            normal_prob = class_probs.get("Normal", 0.0)
            failure_risk_prob = float(np.clip(1.0 - normal_prob, 0.0, 1.0))

            non_normal = {k: v for k, v in class_probs.items() if k != "Normal"}
            top_category = max(non_normal, key=non_normal.get) if non_normal else "Normal"

            settings = self.storage.get_settings()
            thresholds = settings.get("risk_thresholds", {"medium": 0.35, "high": 0.62, "critical": 0.82})
            if failure_risk_prob >= float(thresholds.get("critical", 0.82)):
                risk_level = "Critical"
            elif failure_risk_prob >= float(thresholds.get("high", 0.62)):
                risk_level = "High"
            elif failure_risk_prob >= float(thresholds.get("medium", 0.35)):
                risk_level = "Medium"
            else:
                risk_level = "Low"
                if failure_risk_prob < 0.25:
                    top_category = "Normal"

            # 3. Metric deviations for anomaly diagnostics
            deviations = self._compute_deviations(features, host_baselines) if include_explanation else []

            # 4. Perturbation-based feature attributions (explicitly labeled Demo / Pre-SHAP)
            explanation = self.explain_prediction(features, failure_risk_prob) if include_explanation else None

            return {
                "anomaly_score": round(anomaly_score, 4),
                "if_decision_function": round(raw_decision, 4),
                "is_anomaly": is_anomaly,
                "failure_risk_prob": round(failure_risk_prob, 4),
                "predicted_category": top_category,
                "risk_level": risk_level,
                "class_probabilities": {k: round(v, 4) for k, v in class_probs.items()},
                "deviations": deviations,
                "explanation": explanation,
                "model_name": "RandomForestClassifier (180 trees)",
                "anomaly_model_name": "IsolationForest (160 trees)",
            }

    @staticmethod
    def _compute_deviations(
        features: Dict[str, float], host_baselines: Optional[Dict[str, float]] = None
    ) -> List[Dict[str, Any]]:
        baselines = host_baselines or {}
        deviations: List[Dict[str, Any]] = []
        for metric_key, meta in TELEMETRY_METRICS.items():
            obs = float(features.get(metric_key, 0.0))
            expected = float(baselines.get(metric_key, meta["baseline"]))
            warn = float(meta["warn"])
            crit = float(meta["crit"])
            scale = max(1.0, (warn - expected) * 0.5)
            # For request_rate, both surges and sudden collapses (service crash) matter
            if metric_key == "request_rate":
                ratio = abs(obs - expected) / max(15.0, expected * 0.45)
            else:
                ratio = max(0.0, (obs - expected) / scale)
            deviations.append(
                {
                    "metric": metric_key,
                    "label": meta["label"],
                    "unit": meta["unit"],
                    "observed": round(obs, 2),
                    "expected": round(expected, 2),
                    "warn": warn,
                    "crit": crit,
                    "deviation_index": round(ratio, 2),
                    "breached": obs >= crit or (metric_key == "request_rate" and obs < expected * 0.25),
                }
            )
        deviations.sort(key=lambda d: d["deviation_index"], reverse=True)
        return deviations

    def explain_prediction(
        self, features: Dict[str, float], base_failure_prob: float
    ) -> Dict[str, Any]:
        """Compute local feature sensitivity contributions by baseline perturbation."""
        assert self.rf_scaler is not None and self.rf_model is not None
        classes = list(self.rf_model.classes_)
        normal_idx = classes.index("Normal")

        feature_groups = [
            ("cpu_pct", "CPU Utilisation & Slope", ["cpu_pct", "cpu_slope", "cpu_rolling_mean"]),
            ("memory_pct", "Memory Utilisation & Growth", ["memory_pct", "memory_slope", "memory_rolling_mean"]),
            ("disk_io_mbps", "Disk I/O Pressure", ["disk_io_mbps", "disk_rolling_mean"]),
            ("network_latency_ms", "Network Latency & Trend", ["network_latency_ms", "latency_slope", "latency_rolling_mean"]),
            ("error_rate_pct", "Error Rate & Escalation", ["error_rate_pct", "error_slope"]),
            ("request_rate", "Request Throughput", ["request_rate"]),
        ]

        contributions: List[Dict[str, Any]] = []
        raw_deltas: List[float] = []
        for key, label, cols in feature_groups:
            perturbed = dict(features)
            for c in cols:
                perturbed[c] = NORMAL_BASELINE_VECTOR[c]
            vec = np.array([[perturbed[c] for c in FEATURE_COLUMNS]], dtype=float)
            x_scaled = self.rf_scaler.transform(vec)
            p_normal = float(self.rf_model.predict_proba(x_scaled)[0][normal_idx])
            p_fail_perturbed = 1.0 - p_normal
            delta = float(base_failure_prob - p_fail_perturbed)
            raw_deltas.append(delta)
            contributions.append(
                {
                    "feature": key,
                    "label": label,
                    "observed_value": round(float(features[key]), 2),
                    "unit": TELEMETRY_METRICS[key]["unit"],
                    "raw_delta": round(delta, 4),
                }
            )

        total_pos = sum(max(0.0, d["raw_delta"]) for d in contributions)
        for c in contributions:
            pos = max(0.0, c["raw_delta"])
            share = (pos / total_pos * 100.0) if total_pos > 1e-6 else 0.0
            c["contribution_pct"] = round(share, 1)
            if share >= 35.0:
                c["impact_tier"] = "High"
            elif share >= 15.0:
                c["impact_tier"] = "Moderate"
            else:
                c["impact_tier"] = "Low"

        contributions.sort(key=lambda x: x["contribution_pct"], reverse=True)
        return {
            "method": "Perturbation Sensitivity (Demo Surrogate — Pre-SHAP)",
            "is_demonstration": True,
            "baseline_failure_prob": round(base_failure_prob, 4),
            "contributions": contributions,
            "disclaimer": (
                "Feature attribution reflects local sensitivity of the demonstration classifier to "
                "individual telemetry perturbations (SHAP TreeExplainer not yet attached). "
                "Attribution does not independently prove the physical root cause of a failure."
            ),
        }

    def run_evaluation(self) -> Dict[str, Any]:
        """Train and evaluate multiple models on a held-out 25% stratified split and persist results."""
        with self._lock:
            X_df, y_cat, leads = generate_training_dataset(seed=42)
            y_bin = (y_cat != "Normal").astype(int)

            X_train, X_test, y_train_cat, y_test_cat, y_train_bin, y_test_bin, _, lead_test = (
                train_test_split(
                    X_df.values,
                    y_cat,
                    y_bin,
                    leads,
                    test_size=0.25,
                    stratify=y_cat,
                    random_state=42,
                )
            )

            scaler = StandardScaler()
            X_train_s = scaler.fit_transform(X_train)
            X_test_s = scaler.transform(X_test)

            candidates = [
                (
                    "RandomForestClassifier",
                    RandomForestClassifier(
                        n_estimators=180,
                        max_depth=14,
                        min_samples_leaf=3,
                        class_weight="balanced",
                        random_state=42,
                        n_jobs=1,
                    ),
                ),
                (
                    "GradientBoostingClassifier",
                    GradientBoostingClassifier(
                        n_estimators=120,
                        learning_rate=0.08,
                        max_depth=4,
                        random_state=42,
                    ),
                ),
                (
                    "LogisticRegression",
                    LogisticRegression(
                        max_iter=800,
                        class_weight="balanced",
                        random_state=42,
                    ),
                ),
            ]

            model_results: List[Dict[str, Any]] = []
            primary_summary: Optional[Dict[str, Any]] = None

            for name, clf in candidates:
                clf.fit(X_train_s, y_train_cat)
                classes = list(clf.classes_)
                normal_idx = classes.index("Normal")
                probs = clf.predict_proba(X_test_s)
                fail_probs = 1.0 - probs[:, normal_idx]
                y_pred_bin = (fail_probs >= 0.50).astype(int)

                prec = float(precision_score(y_test_bin, y_pred_bin, zero_division=0))
                rec = float(recall_score(y_test_bin, y_pred_bin, zero_division=0))
                f1 = float(f1_score(y_test_bin, y_pred_bin, zero_division=0))
                pr_auc = float(average_precision_score(y_test_bin, fail_probs))
                cm = confusion_matrix(y_test_bin, y_pred_bin, labels=[0, 1])
                tn, fp, fn, tp = [int(v) for v in cm.ravel()]
                fpr = float(fp / max(1, fp + tn))

                # Lead time among true positive pre-failure windows
                tp_mask = (y_test_bin == 1) & (y_pred_bin == 1)
                mean_lead = float(np.mean(lead_test[tp_mask])) if tp_mask.any() else 0.0

                entry = {
                    "model_name": name,
                    "precision": round(prec, 4),
                    "recall": round(rec, 4),
                    "f1_score": round(f1, 4),
                    "pr_auc": round(pr_auc, 4),
                    "false_positive_rate": round(fpr, 4),
                    "mean_lead_time_min": round(mean_lead, 1),
                    "confusion_matrix": {
                        "tn": tn,
                        "fp": fp,
                        "fn": fn,
                        "tp": tp,
                    },
                }
                model_results.append(entry)
                if name == "RandomForestClassifier":
                    primary_summary = entry

            # Isolation Forest held-out anomaly separation metrics (unsupervised baseline check)
            X_train_norm = X_train[y_train_bin == 0]
            if_scaler = StandardScaler()
            X_train_norm_s = if_scaler.fit_transform(X_train_norm)
            if_clf = IsolationForest(n_estimators=160, contamination=0.06, random_state=42, n_jobs=1)
            if_clf.fit(X_train_norm_s)
            if_pred_test = (if_clf.predict(if_scaler.transform(X_test)) == -1).astype(int)
            if_fpr = float(
                np.sum((if_pred_test == 1) & (y_test_bin == 0)) / max(1, np.sum(y_test_bin == 0))
            )
            if_recall = float(
                np.sum((if_pred_test == 1) & (y_test_bin == 1)) / max(1, np.sum(y_test_bin == 1))
            )

            evaluation_payload = {
                "evaluated": True,
                "evaluated_at": utc_now_iso(),
                "dataset_info": {
                    "source": "Synthetic Benchmark Pre-Failure Trajectory Dataset (7 classes)",
                    "total_samples": int(len(X_df)),
                    "train_samples": int(len(X_train)),
                    "test_samples": int(len(X_test)),
                    "split_strategy": "Stratified 75% / 25% holdout (seed=42)",
                    "decision_threshold": 0.50,
                },
                "primary_model": primary_summary,
                "model_comparison": model_results,
                "isolation_forest_baseline": {
                    "model_name": "IsolationForest (160 trees)",
                    "normal_false_alarm_rate": round(if_fpr, 4),
                    "deviation_detection_rate": round(if_recall, 4),
                    "note": "Evaluated as an unsupervised novelty detector on normal vs abnormal telemetry; not a failure classifier.",
                },
            }

            self.storage.save_evaluation(evaluation_payload)
            return evaluation_payload
