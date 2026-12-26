"""Power operations with countdown. All real operations honor dry-run."""
from __future__ import annotations

import asyncio
import contextlib
import logging
import subprocess
import sys
from typing import Awaitable, Callable

log = logging.getLogger("hub.power")


class SystemOps:
    def __init__(self, dry_run: bool) -> None:
        self.dry_run = dry_run
        self.executed: list[str] = []

    def run(self, action: str) -> None:
        self.executed.append(action)
        if self.dry_run:
            log.info("[dry-run] power action: %s", action)
            return
        log.warning("executing power action: %s", action)
        if action == "shutdown":
            subprocess.run(["shutdown", "/s", "/t", "0"], check=False)
        elif action == "restart":
            subprocess.run(["shutdown", "/r", "/t", "0"], check=False)
        elif action == "lock":
            if sys.platform == "win32":
                import ctypes
                ctypes.windll.user32.LockWorkStation()  # type: ignore[attr-defined]
        elif action == "sleep":
            subprocess.run(["rundll32.exe", "powrprof.dll,SetSuspendState", "0,1,0"], check=False)
        else:
            raise ValueError(action)


class PowerManager:
    def __init__(self, ops: SystemOps, broadcast: Callable[[dict], Awaitable[None]], total: int = 8, tick: float = 1.0) -> None:
        self.ops = ops
        self.broadcast = broadcast
        self.total = total
        self.tick = tick
        self._task: asyncio.Task | None = None
        self.action: str | None = None

    @property
    def active(self) -> bool:
        return self.action is not None

    async def start(self, action: str) -> bool:
        if action not in ("shutdown", "restart"):
            raise ValueError(action)
        if self.active:
            return False
        self.action = action
        self._task = asyncio.create_task(self._run(action))
        return True

    async def _run(self, action: str) -> None:
        try:
            for remaining in range(self.total, 0, -1):
                await self.broadcast({"t": "countdown", "action": action, "total": self.total, "remaining": remaining})
                await asyncio.sleep(self.tick)
            self.action = None  # point of no return
            self.ops.run(action)
            await self.broadcast({"t": "countdown", "action": None})
        except asyncio.CancelledError:
            raise

    async def cancel(self) -> bool:
        if not self.active or self._task is None:
            return False
        task, self._task = self._task, None
        self.action = None
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task
        await self.broadcast({"t": "countdown", "action": None})
        log.info("countdown cancelled")
        return True

    async def close(self) -> None:
        if self._task and not self._task.done():
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._task
