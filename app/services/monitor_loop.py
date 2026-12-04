"""Background async monitoring loop with start/stop and dynamic interval support."""

from __future__ import annotations

import asyncio
from typing import Optional

from app.services.storage import StorageManager
from app.services.telemetry_engine import TelemetryEngine


class MonitorLoop:
    """Runs periodic telemetry collection and ML inference when monitoring is enabled."""

    def __init__(self, storage: StorageManager, engine: TelemetryEngine) -> None:
        self.storage = storage
        self.engine = engine
        self._task: Optional[asyncio.Task] = None
        self._stop_event = asyncio.Event()

    async def start(self) -> None:
        if self._task is not None and not self._task.done():
            return
        self._stop_event.clear()
        self._task = asyncio.create_task(self._run(), name="pulse-monitor-loop")

    async def stop(self) -> None:
        self._stop_event.set()
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None

    async def _run(self) -> None:
        while not self._stop_event.is_set():
            settings = self.storage.get_settings()
            interval = max(1, int(settings.get("sampling_interval_sec", 3)))
            if settings.get("monitoring_enabled", True):
                try:
                    await asyncio.to_thread(self.engine.collect_once, None, True)
                except Exception:
                    pass
            try:
                await asyncio.wait_for(self._stop_event.wait(), timeout=interval)
            except asyncio.TimeoutError:
                continue
