"""Application configuration, host catalogs, metric thresholds, and fault scenarios."""

from __future__ import annotations

import os
import socket
from pathlib import Path
from typing import Dict, List

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
MODELS_DIR = BASE_DIR / "models"
STATIC_DIR = BASE_DIR / "static"

DATA_DIR.mkdir(parents=True, exist_ok=True)
MODELS_DIR.mkdir(parents=True, exist_ok=True)

TELEMETRY_CSV = DATA_DIR / "telemetry_history.csv"
PREDICTION_CSV = DATA_DIR / "prediction_history.csv"
ANOMALY_CSV = DATA_DIR / "anomaly_history.csv"
EVENTS_JSON = DATA_DIR / "events.json"
SETTINGS_JSON = DATA_DIR / "settings.json"
EVALUATION_JSON = DATA_DIR / "model_evaluation.json"

LOCAL_HOSTNAME = socket.gethostname() or "local-workstation"

TELEMETRY_METRICS: Dict[str, Dict] = {
    "cpu_pct": {
        "label": "CPU Utilisation",
        "short": "CPU",
        "unit": "%",
        "warn": 78.0,
        "crit": 92.0,
        "baseline": 28.0,
        "min": 0.0,
        "max": 100.0,
        "description": "Aggregate CPU execution load across active cores.",
    },
    "memory_pct": {
        "label": "Memory Utilisation",
        "short": "MEM",
        "unit": "%",
        "warn": 82.0,
        "crit": 94.0,
        "baseline": 54.0,
        "min": 0.0,
        "max": 100.0,
        "description": "Physical RAM consumption excluding reclaimable page cache.",
    },
    "disk_io_mbps": {
        "label": "Disk I/O Throughput",
        "short": "DISK",
        "unit": "MB/s",
        "warn": 160.0,
        "crit": 260.0,
        "baseline": 24.0,
        "min": 0.0,
        "max": 400.0,
        "description": "Combined read/write block device throughput.",
    },
    "network_latency_ms": {
        "label": "Network Latency",
        "short": "NET",
        "unit": "ms",
        "warn": 45.0,
        "crit": 110.0,
        "baseline": 9.5,
        "min": 0.5,
        "max": 500.0,
        "description": "Round-trip service mesh / loopback transport latency.",
    },
    "request_rate": {
        "label": "Request Rate",
        "short": "RPS",
        "unit": "req/s",
        "warn": 420.0,
        "crit": 580.0,
        "baseline": 125.0,
        "min": 0.0,
        "max": 800.0,
        "description": "Inbound service API requests handled per second.",
    },
    "error_rate_pct": {
        "label": "Error Rate",
        "short": "ERR",
        "unit": "%",
        "warn": 1.8,
        "crit": 5.0,
        "baseline": 0.15,
        "min": 0.0,
        "max": 100.0,
        "description": "Percentage of requests failing with HTTP 5xx or timeouts.",
    },
}

DEMO_HOSTS: List[Dict] = [
    {
        "host_id": "prod-api-01",
        "service": "API Gateway Cluster",
        "role": "ingress-proxy",
        "region": "ap-south-1a",
        "cpu_base": 36.0,
        "mem_base": 58.0,
        "disk_base": 18.0,
        "lat_base": 11.0,
        "rps_base": 245.0,
        "err_base": 0.18,
    },
    {
        "host_id": "prod-db-01",
        "service": "PostgreSQL Primary",
        "role": "relational-store",
        "region": "ap-south-1a",
        "cpu_base": 44.0,
        "mem_base": 71.0,
        "disk_base": 68.0,
        "lat_base": 8.2,
        "rps_base": 165.0,
        "err_base": 0.08,
    },
    {
        "host_id": "cache-redis-02",
        "service": "Session Cache Node",
        "role": "in-memory-cache",
        "region": "ap-south-1b",
        "cpu_base": 22.0,
        "mem_base": 62.0,
        "disk_base": 6.5,
        "lat_base": 3.4,
        "rps_base": 310.0,
        "err_base": 0.04,
    },
    {
        "host_id": "worker-ml-01",
        "service": "Inference Worker Pool",
        "role": "compute-worker",
        "region": "ap-south-1b",
        "cpu_base": 52.0,
        "mem_base": 64.0,
        "disk_base": 31.0,
        "lat_base": 14.5,
        "rps_base": 78.0,
        "err_base": 0.22,
    },
    {
        "host_id": "edge-gw-01",
        "service": "Telemetry Collector",
        "role": "stream-ingestor",
        "region": "ap-south-1c",
        "cpu_base": 29.0,
        "mem_base": 46.0,
        "disk_base": 22.0,
        "lat_base": 12.1,
        "rps_base": 195.0,
        "err_base": 0.12,
    },
]

LOCAL_HOSTS: List[Dict] = [
    {
        "host_id": LOCAL_HOSTNAME,
        "service": "Local Workstation Host",
        "role": "live-os-node",
        "region": "local",
        "cpu_base": 24.0,
        "mem_base": 55.0,
        "disk_base": 15.0,
        "lat_base": 2.1,
        "rps_base": 18.0,
        "err_base": 0.0,
    }
]

FAILURE_CATEGORIES = [
    "Normal",
    "CPU Saturation",
    "Memory Exhaustion",
    "Network Degradation",
    "Disk I/O Bottleneck",
    "Service Crash",
    "Database Overload",
]

FAILURE_SCENARIOS: Dict[str, Dict] = {
    "cpu_saturation": {
        "id": "cpu_saturation",
        "name": "CPU Saturation",
        "category": "CPU Saturation",
        "default_host": "prod-api-01",
        "default_duration_sec": 120,
        "affected_metrics": ["cpu_pct", "network_latency_ms", "error_rate_pct"],
        "description": "Simulates runaway compute threads saturating all logical cores, causing request queueing and tail-latency spikes.",
        "recommended_action": "Inspect hot worker threads, shed non-critical traffic, and scale compute replicas horizontally.",
    },
    "memory_leak": {
        "id": "memory_leak",
        "name": "Gradual Memory Leak",
        "category": "Memory Exhaustion",
        "default_host": "worker-ml-01",
        "default_duration_sec": 150,
        "affected_metrics": ["memory_pct", "cpu_pct", "network_latency_ms"],
        "description": "Injects a monotonic heap allocation leak with escalating GC pause overhead approaching OOM threshold.",
        "recommended_action": "Capture heap profile, drain in-flight jobs, and schedule rolling pod/process restart before OOM kill.",
    },
    "network_degradation": {
        "id": "network_degradation",
        "name": "Network Degradation",
        "category": "Network Degradation",
        "default_host": "edge-gw-01",
        "default_duration_sec": 120,
        "affected_metrics": ["network_latency_ms", "error_rate_pct", "request_rate"],
        "description": "Injects packet loss and congestion jitter across upstream links, elevating RPC latency and timeout errors.",
        "recommended_action": "Verify NIC packet drops, fail over ingress routing to healthy availability zone, and tighten circuit breakers.",
    },
    "disk_io_overload": {
        "id": "disk_io_overload",
        "name": "Disk I/O Overload",
        "category": "Disk I/O Bottleneck",
        "default_host": "prod-db-01",
        "default_duration_sec": 120,
        "affected_metrics": ["disk_io_mbps", "network_latency_ms", "cpu_pct"],
        "description": "Simulates heavy checkpoint flushing and unindexed sequential scans saturating NVMe IOPS and write queues.",
        "recommended_action": "Throttle background compaction/backups, identify high-IOPS queries, and shift read traffic to replica.",
    },
    "service_crash": {
        "id": "service_crash",
        "name": "Service Crash",
        "category": "Service Crash",
        "default_host": "prod-api-01",
        "default_duration_sec": 90,
        "affected_metrics": ["error_rate_pct", "request_rate", "network_latency_ms"],
        "description": "Simulates sudden process instability with cascading HTTP 502/503 responses and collapsed throughput.",
        "recommended_action": "Inspect crash dump / supervisor logs, isolate failing deployment revision, and route traffic to standby.",
    },
    "database_overload": {
        "id": "database_overload",
        "name": "Database Overload",
        "category": "Database Overload",
        "default_host": "prod-db-01",
        "default_duration_sec": 140,
        "affected_metrics": ["cpu_pct", "memory_pct", "disk_io_mbps", "network_latency_ms", "error_rate_pct"],
        "description": "Simulates connection-pool exhaustion and lock contention under burst query volume.",
        "recommended_action": "Enforce PgBouncer connection caps, terminate long-running blocking queries, and enable read-replica offloading.",
    },
}

DEFAULT_SETTINGS = {
    "environment": os.getenv("PULSE_DEFAULT_ENV", "demo"),
    "sampling_interval_sec": 3,
    "monitoring_enabled": True,
    "anomaly_contamination": 0.06,
    "risk_thresholds": {
        "medium": 0.35,
        "high": 0.62,
        "critical": 0.82,
    },
    "metric_thresholds": {
        k: {"warn": v["warn"], "crit": v["crit"]}
        for k, v in TELEMETRY_METRICS.items()
    },
    "prediction_horizon_minutes": 30,
}

FEATURE_COLUMNS = [
    "cpu_pct",
    "memory_pct",
    "disk_io_mbps",
    "network_latency_ms",
    "request_rate",
    "error_rate_pct",
    "cpu_slope",
    "memory_slope",
    "latency_slope",
    "error_slope",
    "cpu_rolling_mean",
    "memory_rolling_mean",
    "disk_rolling_mean",
    "latency_rolling_mean",
]
