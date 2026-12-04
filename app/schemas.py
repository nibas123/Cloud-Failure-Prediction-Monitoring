"""Pydantic schemas for PULSE API requests and responses."""

from __future__ import annotations

from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class MonitoringToggleRequest(BaseModel):
    enabled: bool


class EnvironmentChangeRequest(BaseModel):
    environment: str = Field(..., pattern="^(local|demo)$")


class SimulatorStartRequest(BaseModel):
    scenario_id: str
    host_id: Optional[str] = None
    duration_sec: Optional[int] = Field(default=None, ge=15, le=600)
    intensity: float = Field(default=1.0, ge=0.4, le=1.5)


class SimulatorStopRequest(BaseModel):
    scenario_id: Optional[str] = None


class SettingsUpdateRequest(BaseModel):
    environment: Optional[str] = Field(default=None, pattern="^(local|demo)$")
    sampling_interval_sec: Optional[int] = Field(default=None, ge=1, le=30)
    anomaly_contamination: Optional[float] = Field(default=None, ge=0.01, le=0.25)
    risk_thresholds: Optional[Dict[str, float]] = None
    metric_thresholds: Optional[Dict[str, Dict[str, float]]] = None


class PredictionOutcomeUpdate(BaseModel):
    actual_outcome: str
    status: str = "Verified"


class HealthResponse(BaseModel):
    status: str
    environment: str
    monitoring_enabled: bool
    timestamp: str
    models_loaded: Dict[str, bool]
