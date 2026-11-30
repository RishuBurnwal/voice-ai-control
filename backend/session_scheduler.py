"""Background auto-sync of provider call sessions into local storage.

Runs inside the FastAPI lifespan. Which provider is polled, and whether it can be polled
at all, is decided by `backend.session_sync`, so this loop stays provider-agnostic.
Failures are logged and retried on the next tick; they never crash the app.
"""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone
from pathlib import Path

from backend.config import Settings
from backend.session_sync import sync_available

logger = logging.getLogger(__name__)


class SessionSyncScheduler:
    """Poll the active provider for new calls and refresh local date-wise folders."""

    def __init__(
        self,
        settings: Settings,
        root: Path,
        interval_seconds: int = 60,
        limit: int = 50,
        pool=None,
    ) -> None:
        self._settings = settings
        self._root = root
        self._interval = max(15, interval_seconds)
        self._limit = limit
        self._pool = pool
        self._task: asyncio.Task | None = None
        self._stop = asyncio.Event()
        self.last_run_at: str | None = None
        self.last_result: str = "never-run"
        self.last_synced: int = 0
        self.run_count: int = 0

    @property
    def enabled(self) -> bool:
        # The question is whether the active provider can sync, not whether some provider
        # happens to have a credential sitting in the environment.
        return sync_available(self._settings)

    def status(self) -> dict:
        return {
            "enabled": self.enabled,
            "running": self._task is not None and not self._task.done(),
            "interval_seconds": self._interval,
            "last_run_at": self.last_run_at,
            "last_result": self.last_result,
            "last_synced": self.last_synced,
            "run_count": self.run_count,
        }

    async def _tick(self) -> int:
        from backend.session_sync import sync_sessions

        result = await asyncio.to_thread(
            sync_sessions, self._settings, self._root, self._limit, self._pool
        )
        return result["synced"]

    async def _run_once(self) -> None:
        """One sync attempt. Never raises, so the loop can keep running."""
        try:
            written = await self._tick()
            self.last_synced = written
            self.last_result = "ok"
            self.run_count += 1
        except Exception as error:  # noqa: BLE001 - scheduler must never die
            self.last_result = f"error: {type(error).__name__}"
            logger.warning("Session auto-sync failed (%s)", type(error).__name__)
        self.last_run_at = datetime.now(timezone.utc).isoformat()

    async def _loop(self) -> None:
        while not self._stop.is_set():
            await self._run_once()
            try:
                await asyncio.wait_for(self._stop.wait(), timeout=self._interval)
            except asyncio.TimeoutError:
                continue

    def start(self) -> None:
        if not self.enabled or self._task is not None:
            return
        self._task = asyncio.create_task(self._loop(), name="session-sync")

    async def stop(self) -> None:
        self._stop.set()
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except (asyncio.CancelledError, Exception):  # noqa: BLE001
                pass
            self._task = None
