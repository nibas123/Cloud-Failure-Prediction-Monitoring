"""Thread-safe local CSV and JSON persistence layer."""

from __future__ import annotations

import csv
import json
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import pandas as pd

from app.config import (
    ANOMALY_CSV,
    DEFAULT_SETTINGS,
    EVALUATION_JSON,
    EVENTS_JSON,
    PREDICTION_CSV,
    SETTINGS_JSON,
    TELEMETRY_CSV,
)

TELEMETRY_COLUMNS = [
    "timestamp",
    "environment",
    "host_id",
    "service",
    "source",
    "scenario_id",
    "cpu_pct",
    "memory_pct",
    "disk_io_mbps",
    "network_latency_ms",
    "request_rate",
    "error_rate_pct",
    "anomaly_score",
    "is_anomaly",
    "failure_risk_prob",
    "predicted_category",
    "risk_level",
]

ANOMALY_COLUMNS = [
    "anomaly_id",
    "timestamp",
    "environment",
    "host_id",
    "service",
    "source",
    "metric",
    "metric_label",
    "observed_value",
    "expected_baseline",
    "unit",
    "anomaly_score",
    "severity",
    "status",
    "description",
]

PREDICTION_COLUMNS = [
    "prediction_id",
    "timestamp",
    "first_warned_at",
    "environment",
    "host_id",
    "service",
    "source",
    "scenario_id",
    "predicted_failure",
    "risk_level",
    "probability",
    "horizon_minutes",
    "model_name",
    "actual_outcome",
    "status",
    "recommended_action",
    "explanation_json",
]


class StorageManager:
    """Manages local CSV/JSON persistence with locking and bounded history retention."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._ensure_files()

    def _ensure_files(self) -> None:
        with self._lock:
            self._ensure_csv(TELEMETRY_CSV, TELEMETRY_COLUMNS)
            self._ensure_csv(ANOMALY_CSV, ANOMALY_COLUMNS)
            self._ensure_csv(PREDICTION_CSV, PREDICTION_COLUMNS)
            if not EVENTS_JSON.exists():
                self._write_json(EVENTS_JSON, [])
            if not SETTINGS_JSON.exists():
                self._write_json(SETTINGS_JSON, DEFAULT_SETTINGS)

    @staticmethod
    def _ensure_csv(path: Path, columns: List[str]) -> None:
        if not path.exists() or path.stat().st_size == 0:
            with path.open("w", newline="", encoding="utf-8") as f:
                writer = csv.DictWriter(f, fieldnames=columns)
                writer.writeheader()

    @staticmethod
    def _read_json(path: Path, default: Any) -> Any:
        if not path.exists():
            return default
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return default

    @staticmethod
    def _write_json(path: Path, data: Any) -> None:
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
        tmp.replace(path)

    # --- Settings ---
    def get_settings(self) -> Dict[str, Any]:
        with self._lock:
            stored = self._read_json(SETTINGS_JSON, {})
            merged = json.loads(json.dumps(DEFAULT_SETTINGS))
            for k, v in stored.items():
                if isinstance(v, dict) and isinstance(merged.get(k), dict):
                    merged[k].update(v)
                else:
                    merged[k] = v
            return merged

    def update_settings(self, patch: Dict[str, Any]) -> Dict[str, Any]:
        with self._lock:
            current = self.get_settings()
            for k, v in patch.items():
                if v is None:
                    continue
                if isinstance(v, dict) and isinstance(current.get(k), dict):
                    current[k].update(v)
                else:
                    current[k] = v
            self._write_json(SETTINGS_JSON, current)
            return current

    # --- Telemetry ---
    def append_telemetry(self, rows: List[Dict[str, Any]], max_rows: int = 4500) -> None:
        if not rows:
            return
        with self._lock:
            self._ensure_csv(TELEMETRY_CSV, TELEMETRY_COLUMNS)
            with TELEMETRY_CSV.open("a", newline="", encoding="utf-8") as f:
                writer = csv.DictWriter(f, fieldnames=TELEMETRY_COLUMNS, extrasaction="ignore")
                for row in rows:
                    writer.writerow(row)
            # Trim periodically if file exceeds retention cap
            try:
                df = pd.read_csv(TELEMETRY_CSV)
                if len(df) > max_rows:
                    df.tail(max_rows).to_csv(TELEMETRY_CSV, index=False)
            except Exception:
                pass

    def get_telemetry(
        self,
        environment: Optional[str] = None,
        host_id: Optional[str] = None,
        minutes: Optional[int] = None,
        limit: int = 1200,
    ) -> pd.DataFrame:
        with self._lock:
            if not TELEMETRY_CSV.exists():
                return pd.DataFrame(columns=TELEMETRY_COLUMNS)
            try:
                df = pd.read_csv(TELEMETRY_CSV)
            except Exception:
                return pd.DataFrame(columns=TELEMETRY_COLUMNS)

        if df.empty:
            return df

        if environment:
            df = df[df["environment"] == environment]
        if host_id and host_id != "all":
            df = df[df["host_id"] == host_id]
        if minutes is not None and not df.empty:
            ts = pd.to_datetime(df["timestamp"], utc=True, errors="coerce")
            cutoff = pd.Timestamp.now(tz="UTC") - pd.Timedelta(minutes=minutes)
            df = df[ts >= cutoff]

        if len(df) > limit:
            df = df.tail(limit)
        return df.reset_index(drop=True)

    # --- Anomalies ---
    def append_anomaly(self, record: Dict[str, Any], max_rows: int = 1000) -> None:
        with self._lock:
            self._ensure_csv(ANOMALY_CSV, ANOMALY_COLUMNS)
            with ANOMALY_CSV.open("a", newline="", encoding="utf-8") as f:
                writer = csv.DictWriter(f, fieldnames=ANOMALY_COLUMNS, extrasaction="ignore")
                writer.writerow(record)
            try:
                df = pd.read_csv(ANOMALY_CSV)
                if len(df) > max_rows:
                    df.tail(max_rows).to_csv(ANOMALY_CSV, index=False)
            except Exception:
                pass

    def get_anomalies(
        self,
        environment: Optional[str] = None,
        host_id: Optional[str] = None,
        severity: Optional[str] = None,
        limit: int = 100,
    ) -> List[Dict[str, Any]]:
        with self._lock:
            if not ANOMALY_CSV.exists():
                return []
            try:
                df = pd.read_csv(ANOMALY_CSV)
            except Exception:
                return []

        if df.empty:
            return []
        if environment:
            df = df[df["environment"] == environment]
        if host_id and host_id != "all":
            df = df[df["host_id"] == host_id]
        if severity and severity != "all":
            df = df[df["severity"].str.lower() == severity.lower()]

        df = df.iloc[::-1].head(limit).fillna("")
        return df.to_dict(orient="records")

    def update_anomaly_status(self, anomaly_id: str, status: str) -> bool:
        with self._lock:
            if not ANOMALY_CSV.exists():
                return False
            df = pd.read_csv(ANOMALY_CSV)
            mask = df["anomaly_id"] == anomaly_id
            if not mask.any():
                return False
            df.loc[mask, "status"] = status
            df.to_csv(ANOMALY_CSV, index=False)
            return True

    # --- Predictions ---
    def append_prediction(self, record: Dict[str, Any], max_rows: int = 1500) -> None:
        with self._lock:
            self._ensure_csv(PREDICTION_CSV, PREDICTION_COLUMNS)
            with PREDICTION_CSV.open("a", newline="", encoding="utf-8") as f:
                writer = csv.DictWriter(f, fieldnames=PREDICTION_COLUMNS, extrasaction="ignore")
                writer.writerow(record)
            try:
                df = pd.read_csv(PREDICTION_CSV)
                if len(df) > max_rows:
                    df.tail(max_rows).to_csv(PREDICTION_CSV, index=False)
            except Exception:
                pass

    def get_predictions(
        self,
        environment: Optional[str] = None,
        search: Optional[str] = None,
        severity: Optional[str] = None,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
        page: int = 1,
        page_size: int = 15,
    ) -> Dict[str, Any]:
        with self._lock:
            if not PREDICTION_CSV.exists():
                return {"items": [], "total": 0, "page": page, "page_size": page_size}
            try:
                df = pd.read_csv(PREDICTION_CSV)
            except Exception:
                return {"items": [], "total": 0, "page": page, "page_size": page_size}

        if df.empty:
            return {"items": [], "total": 0, "page": page, "page_size": page_size}

        if environment:
            df = df[df["environment"] == environment]
        if severity and severity != "all":
            df = df[df["risk_level"].str.lower() == severity.lower()]
        if date_from:
            ts = pd.to_datetime(df["timestamp"], utc=True, errors="coerce")
            df = df[ts >= pd.to_datetime(date_from, utc=True)]
        if date_to:
            ts = pd.to_datetime(df["timestamp"], utc=True, errors="coerce")
            df = df[ts <= pd.to_datetime(date_to, utc=True) + pd.Timedelta(days=1)]
        if search:
            q = search.strip().lower()
            mask = (
                df["host_id"].astype(str).str.lower().str.contains(q, na=False)
                | df["service"].astype(str).str.lower().str.contains(q, na=False)
                | df["predicted_failure"].astype(str).str.lower().str.contains(q, na=False)
                | df["prediction_id"].astype(str).str.lower().str.contains(q, na=False)
                | df["model_name"].astype(str).str.lower().str.contains(q, na=False)
            )
            df = df[mask]

        df = df.iloc[::-1].fillna("")
        total = int(len(df))
        start = max(0, (page - 1) * page_size)
        end = start + page_size
        items = df.iloc[start:end].to_dict(orient="records")
        for item in items:
            raw_exp = item.get("explanation_json", "")
            if isinstance(raw_exp, str) and raw_exp.startswith("{"):
                try:
                    item["explanation"] = json.loads(raw_exp)
                except json.JSONDecodeError:
                    item["explanation"] = None
            else:
                item["explanation"] = None
        return {
            "items": items,
            "total": total,
            "page": page,
            "page_size": page_size,
            "total_pages": max(1, (total + page_size - 1) // page_size),
        }

    def update_prediction_outcome(
        self, prediction_id: str, actual_outcome: str, status: str
    ) -> bool:
        with self._lock:
            if not PREDICTION_CSV.exists():
                return False
            df = pd.read_csv(PREDICTION_CSV)
            mask = df["prediction_id"] == prediction_id
            if not mask.any():
                return False
            df.loc[mask, "actual_outcome"] = actual_outcome
            df.loc[mask, "status"] = status
            df.to_csv(PREDICTION_CSV, index=False)
            return True

    # --- Events ---
    def append_event(self, event: Dict[str, Any], max_events: int = 300) -> None:
        with self._lock:
            events = self._read_json(EVENTS_JSON, [])
            events.insert(0, event)
            events = events[:max_events]
            self._write_json(EVENTS_JSON, events)

    def get_events(
        self,
        environment: Optional[str] = None,
        host_id: Optional[str] = None,
        limit: int = 40,
    ) -> List[Dict[str, Any]]:
        with self._lock:
            events = self._read_json(EVENTS_JSON, [])
        if environment:
            events = [e for e in events if e.get("environment") == environment]
        if host_id and host_id != "all":
            events = [e for e in events if e.get("host_id") == host_id]
        return events[:limit]

    # --- Model Evaluation ---
    def get_evaluation(self) -> Optional[Dict[str, Any]]:
        with self._lock:
            if not EVALUATION_JSON.exists():
                return None
            return self._read_json(EVALUATION_JSON, None)

    def save_evaluation(self, payload: Dict[str, Any]) -> None:
        with self._lock:
            self._write_json(EVALUATION_JSON, payload)

    def reset_simulated_and_runtime_data(self, clear_evaluation: bool = False) -> None:
        with self._lock:
            for path, cols in [
                (TELEMETRY_CSV, TELEMETRY_COLUMNS),
                (ANOMALY_CSV, ANOMALY_COLUMNS),
                (PREDICTION_CSV, PREDICTION_COLUMNS),
            ]:
                if path.exists():
                    path.unlink()
                self._ensure_csv(path, cols)
            self._write_json(EVENTS_JSON, [])
            if clear_evaluation and EVALUATION_JSON.exists():
                EVALUATION_JSON.unlink()


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")
