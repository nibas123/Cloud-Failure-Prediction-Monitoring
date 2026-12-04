"""PULSE // Infrastructure Intelligence FastAPI entrypoint."""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.api.routes import router as api_router
from app.config import STATIC_DIR
from app.services.ml_pipeline import MLPipeline
from app.services.monitor_loop import MonitorLoop
from app.services.storage import StorageManager
from app.services.telemetry_engine import RequestMetricsTracker, TelemetryEngine


@asynccontextmanager
async def lifespan(app: FastAPI):
    storage = StorageManager()
    ml = MLPipeline(storage)
    req_tracker = RequestMetricsTracker()
    engine = TelemetryEngine(storage, ml, req_tracker)
    monitor_loop = MonitorLoop(storage, engine)

    app.state.storage = storage
    app.state.ml = ml
    app.state.req_tracker = req_tracker
    app.state.engine = engine
    app.state.monitor_loop = monitor_loop

    await monitor_loop.start()
    try:
        yield
    finally:
        await monitor_loop.stop()


app = FastAPI(
    title="PULSE // Infrastructure Intelligence",
    description="AI-Driven Predictive Failure Detection and Explainable Resilience Management",
    version="1.0.0",
    lifespan=lifespan,
)


@app.middleware("http")
async def track_requests(request: Request, call_next):
    response = await call_next(request)
    tracker = getattr(request.app.state, "req_tracker", None)
    if tracker is not None:
        tracker.record(response.status_code)
    return response


app.include_router(api_router)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/", include_in_schema=False)
def serve_index():
    return FileResponse(str(STATIC_DIR / "index.html"))
