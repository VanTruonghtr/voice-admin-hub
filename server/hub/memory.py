"""Persistent long-term memory for Mimi (learned rules, preferences, aliases, corrections)."""
from __future__ import annotations

import logging
import uuid
from datetime import datetime
from pathlib import Path

from .util import fold, read_json, write_json

log = logging.getLogger("hub.memory")

MAX_MEMORIES = 50


class MemoryStore:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.items: list[dict] = self._load()

    def _load(self) -> list[dict]:
        data = read_json(self.path, {"items": []})
        raw = data.get("items") if isinstance(data, dict) else data
        if not isinstance(raw, list):
            return []
        out: list[dict] = []
        for x in raw:
            if isinstance(x, dict) and str(x.get("rule", "")).strip():
                out.append(
                    {
                        "id": str(x.get("id") or uuid.uuid4().hex[:8]),
                        "rule": str(x["rule"]).strip()[:280],
                        "at": str(x.get("at") or ""),
                    }
                )
        return out[:MAX_MEMORIES]

    def _save(self) -> None:
        write_json(self.path, {"items": self.items})

    def list(self) -> list[dict]:
        return list(self.items)

    def prompt_lines(self) -> list[str]:
        return [x["rule"] for x in self.items]

    def add(self, rule: str) -> dict:
        clean = " ".join((rule or "").split()).strip()[:280]
        if not clean:
            raise ValueError("Nội dung cần ghi nhớ đang trống")
        key = fold(clean)
        # Replace near-identical rule instead of duplicating
        for item in self.items:
            if fold(item["rule"]) == key:
                item["rule"] = clean
                item["at"] = datetime.now().strftime("%Y-%m-%d %H:%M")
                self._save()
                return item
        entry = {
            "id": uuid.uuid4().hex[:8],
            "rule": clean,
            "at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        }
        self.items.append(entry)
        if len(self.items) > MAX_MEMORIES:
            self.items = self.items[-MAX_MEMORIES:]
        self._save()
        log.info("remembered rule: %s", clean)
        return entry

    def remove_by_id(self, mid: str) -> bool:
        before = len(self.items)
        self.items = [x for x in self.items if x["id"] != mid]
        if len(self.items) != before:
            self._save()
            return True
        return False

    def forget_matching(self, keyword: str) -> list[str]:
        kw = fold(keyword or "").strip()
        if not kw:
            return []
        if kw in ("all", "tat ca", "het", "toan bo"):
            removed = [x["rule"] for x in self.items]
            self.items = []
            if removed:
                self._save()
            return removed
        kept: list[dict] = []
        removed: list[str] = []
        for x in self.items:
            if kw in fold(x["rule"]) or kw == x["id"].lower():
                removed.append(x["rule"])
            else:
                kept.append(x)
        if removed:
            self.items = kept
            self._save()
        return removed
