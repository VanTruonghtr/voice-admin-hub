"""Reminders and scheduled actions, persisted in config/timers.json."""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta
from pathlib import Path
from typing import Awaitable, Callable

from .util import read_json, write_json

log = logging.getLogger("hub.timers")

STALE_ACTION = timedelta(seconds=60)


class TimerManager:
    def __init__(
        self,
        path: Path,
        *,
        now: Callable[[], datetime] = datetime.now,
        on_reminder: Callable[[dict], Awaitable[None]] | None = None,
        on_action: Callable[[dict], Awaitable[None]] | None = None,
        on_change: Callable[[], Awaitable[None]] | None = None,
    ) -> None:
        self.path = Path(path)
        self.now = now
        self.on_reminder = on_reminder
        self.on_action = on_action
        self.on_change = on_change
        try:
            data = read_json(self.path, {"items": []}) or {}
            self.items: list[dict] = [i for i in data.get("items", []) if isinstance(i, dict)]
        except Exception as e:
            log.error("timers.json invalid, starting empty: %s", e)
            self.items = []

    def _save(self) -> None:
        write_json(self.path, {"items": self.items})

    def _next_id(self, prefix: str) -> str:
        nums = [int(i["id"][1:]) for i in self.items if i["id"].startswith(prefix) and i["id"][1:].isdigit()]
        return f"{prefix}{max(nums, default=0) + 1}"

    def add_reminder(self, label: str, delay_seconds: float) -> dict:
        item = {"id": self._next_id("r"), "kind": "reminder", "label": label or "Nhắc nhở",
                "at": (self.now() + timedelta(seconds=max(0, delay_seconds))).isoformat()}
        self.items.append(item)
        self._save()
        return item

    def add_action(self, tool: str, args: dict, delay_seconds: float) -> dict:
        item = {"id": self._next_id("a"), "kind": "action", "tool": tool, "args": args or {},
                "label": tool, "at": (self.now() + timedelta(seconds=max(0, delay_seconds))).isoformat()}
        self.items.append(item)
        self._save()
        return item

    def cancel(self, which: str) -> list[dict]:
        if which == "all":
            removed, self.items = self.items, []
        else:
            removed = [i for i in self.items if i["id"] == which]
            self.items = [i for i in self.items if i["id"] != which]
        if removed:
            self._save()
        return removed

    def cancel_where(self, pred: Callable[[dict], bool]) -> int:
        keep = [i for i in self.items if not pred(i)]
        n = len(self.items) - len(keep)
        if n:
            self.items = keep
            self._save()
        return n

    def reminders_public(self) -> list[dict]:
        out = []
        for i in sorted(self.items, key=lambda x: x["at"]):
            if i["kind"] == "reminder":
                out.append({"id": i["id"], "label": i["label"], "at": i["at"][:19]})
        return out

    def describe(self) -> list[str]:
        lines = []
        for i in sorted(self.items, key=lambda x: x["at"]):
            when = i["at"][11:16]
            what = i["label"] if i["kind"] == "reminder" else f"lệnh {i['tool']}"
            lines.append(f"{i['id']}: {what} lúc {when}")
        return lines

    async def poll(self) -> int:
        now = self.now()
        due = [i for i in self.items if datetime.fromisoformat(i["at"]) <= now]
        if not due:
            return 0
        self.items = [i for i in self.items if i not in due]
        self._save()
        for i in due:
            try:
                if i["kind"] == "reminder":
                    if self.on_reminder:
                        await self.on_reminder(i)
                else:
                    if now - datetime.fromisoformat(i["at"]) > STALE_ACTION:
                        log.warning("dropping stale scheduled action %s", i)
                        continue
                    if self.on_action:
                        await self.on_action(i)
            except Exception:
                log.exception("timer %s failed", i.get("id"))
        if self.on_change:
            await self.on_change()
        return len(due)

    async def run(self, interval: float = 0.5) -> None:
        while True:
            try:
                await self.poll()
            except Exception:
                log.exception("timer poll failed")
            await asyncio.sleep(interval)
