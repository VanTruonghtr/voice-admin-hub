"""Tiles: auto-seeding of config/shortcuts.json, hot reload, client view."""
from __future__ import annotations

import logging
import os
from pathlib import Path

from .util import fold, read_json, slug, write_json

log = logging.getLogger("hub.tiles")

ICONS = {"globe", "code", "chat", "play", "app", "lock", "refresh", "power", "clock", "bell", "folder", "music", "layers", "moon", "camera"}

POWER_TILES = [
    {"id": "power-sleep", "label": "Ngủ", "icon": "moon", "group": "power", "kind": "power", "action": "sleep"},
    {"id": "power-lock", "label": "Khóa", "icon": "lock", "group": "power", "kind": "power", "action": "lock"},
    {"id": "power-restart", "label": "Khởi động lại", "icon": "refresh", "group": "power", "kind": "power", "action": "restart"},
    {"id": "power-shutdown", "label": "Tắt máy", "icon": "power", "group": "power", "kind": "power", "action": "shutdown"},
]

BROWSER_DIRS = {
    "chrome": ("Google", "Chrome", "User Data"),
    "coccoc": ("CocCoc", "Browser", "User Data"),
}


def local_appdata(override: Path | None = None) -> Path:
    if override is not None:
        return Path(override)
    return Path(os.environ.get("LOCALAPPDATA") or (Path.home() / "AppData" / "Local"))


def read_profiles(browser: str, local_app: Path) -> list[dict]:
    """Return [{'dir','name','last_used'}] from the browser's Local State (UTF-8)."""
    parts = BROWSER_DIRS.get(browser)
    if not parts:
        return []
    state = Path(local_app).joinpath(*parts, "Local State")
    try:
        data = read_json(state, None)
    except Exception as e:
        log.warning("cannot read %s: %s", state, e)
        return []
    if not isinstance(data, dict):
        return []
    prof = data.get("profile") or {}
    info = prof.get("info_cache") or {}
    last = prof.get("last_used") or ""
    out = []
    for d, v in info.items():
        name = (v or {}).get("name") or (v or {}).get("gaia_name") or d
        out.append({"dir": d, "name": name, "last_used": d == last})

    def key(p):
        digits = "".join(c for c in p["dir"] if c.isdigit())
        return (p["dir"] != "Default", int(digits) if digits else 0)

    return sorted(out, key=key)


def resolve_profile(browser: str, profile: str, local_app: Path) -> tuple[str, str]:
    """Map a profile directory or display name to (dir, display name)."""
    profs = read_profiles(browser, local_app)
    want = fold(profile or "")
    for p in profs:
        if fold(p["dir"]) == want:
            return p["dir"], p["name"]
    for p in profs:
        if fold(p["name"]) == want:
            return p["dir"], p["name"]
    for p in profs:
        if want and want in fold(p["name"]):
            return p["dir"], p["name"]
    return (profile or "Default"), (profile or "Default")


def seed_tiles(local_app: Path | None = None, appdata: Path | None = None, programdata: Path | None = None) -> list[dict]:
    la = local_appdata(local_app)
    appdata = Path(appdata or os.environ.get("APPDATA") or (Path.home() / "AppData" / "Roaming"))
    programdata = Path(programdata or os.environ.get("PROGRAMDATA") or "C:/ProgramData")
    tiles: list[dict] = []
    used: set[str] = set()

    def add(t: dict) -> None:
        base, n = t["id"], 2
        while t["id"] in used:
            t["id"] = f"{base}-{n}"
            n += 1
        used.add(t["id"])
        tiles.append(t)

    profs = read_profiles("chrome", la)
    if not profs:
        profs = [
            {"dir": "Profile 2", "name": "Johnny", "last_used": False},
            {"dir": "Profile 1", "name": "Văn Trường", "last_used": False},
        ]
    for p in profs:
        add({"id": "chrome-" + slug(p["name"]), "label": "Chrome " + p["name"], "icon": "globe",
             "group": "app", "kind": "browser", "browser": "chrome", "profile": p["dir"]})

    if (la / "CocCoc" / "Browser").exists():
        cc = read_profiles("coccoc", la)
        add({"id": "coccoc", "label": "Cốc Cốc", "icon": "globe", "group": "app", "kind": "browser",
             "browser": "coccoc", "profile": cc[0]["dir"] if cc else "Default"})

    ag = la / "Programs" / "Antigravity" / "Antigravity.exe"
    if ag.exists():
        add({"id": "antigravity", "label": "Antigravity", "icon": "code", "group": "app", "kind": "exe", "path": str(ag)})

    for base in (appdata / "Microsoft" / "Windows" / "Start Menu" / "Programs",
                 programdata / "Microsoft" / "Windows" / "Start Menu" / "Programs"):
        try:
            found = next(base.rglob("Gemini.lnk"), None) if base.exists() else None
        except OSError:
            found = None
        if found:
            add({"id": "gemini", "label": "Gemini", "icon": "chat", "group": "app", "kind": "lnk", "path": str(found)})
            break

    default_prof = next((p for p in profs if p["last_used"]), None) or profs[0]
    add({"id": "youtube", "label": "YouTube", "icon": "play", "group": "app", "kind": "browser",
         "browser": "chrome", "profile": default_prof["dir"], "url": "https://www.youtube.com"})

    # Seed a ready-to-use multi-app Work macro if Antigravity exists
    work_steps = [t["id"] for t in tiles if t["id"] in ("antigravity", "gemini")]
    if work_steps:
        work_steps.insert(0, "chrome-" + slug(default_prof["name"]))
        add({"id": "macro-work", "label": "Làm việc", "icon": "layers", "group": "app", "kind": "macro", "steps": work_steps})

    for t in POWER_TILES:
        add(dict(t))
    return tiles


class TileStore:
    def __init__(self, path: Path, local_app: Path | None = None) -> None:
        self.path = Path(path)
        self.local_app = local_app
        self.tiles: list[dict] = []
        self._mtime = 0.0
        if not self.path.exists():
            self.tiles = seed_tiles(self.local_app)
            write_json(self.path, {"tiles": self.tiles})
            log.info("seeded %s with %d tiles", self.path, len(self.tiles))
        else:
            self._load(initial=True)
        self._mtime = self._stat()

    def _stat(self) -> float:
        try:
            return self.path.stat().st_mtime
        except OSError:
            return 0.0

    def _load(self, initial: bool = False) -> bool:
        try:
            data = read_json(self.path, {})
            raw = data.get("tiles") if isinstance(data, dict) else data
            if not isinstance(raw, list):
                raise ValueError("'tiles' must be a list")
            tiles = [dict(t) for t in raw if isinstance(t, dict) and t.get("id") and t.get("label")]
        except Exception as e:
            log.error("shortcuts.json invalid (%s); keeping previous tiles", e)
            if initial:
                self.tiles = seed_tiles(self.local_app)
            return False
        ids = {t["id"] for t in tiles}
        for pt in POWER_TILES:
            if pt["id"] not in ids:
                tiles.append(dict(pt))
        self.tiles = tiles
        return True

    def reload_if_changed(self) -> bool:
        m = self._stat()
        if m and m != self._mtime:
            self._mtime = m
            return self._load()
        return False

    def get(self, tile_id: str) -> dict | None:
        return next((t for t in self.tiles if t["id"] == tile_id), None)

    def save_all(self, tiles: list[dict]) -> None:
        clean = [dict(t) for t in tiles if isinstance(t, dict) and t.get("id") and t.get("label")]
        ids = {t["id"] for t in clean}
        for pt in POWER_TILES:
            if pt["id"] not in ids:
                clean.append(dict(pt))
        self.tiles = clean
        write_json(self.path, {"tiles": self.tiles})
        self._mtime = self._stat()

    def client_view(self) -> list[dict]:
        out = []
        for t in self.tiles:
            icon = t.get("icon") if t.get("icon") in ICONS else "app"
            group = "power" if t.get("kind") == "power" or t["id"].startswith("power-") else "app"
            out.append({"id": t["id"], "label": t["label"], "icon": icon, "group": group})
        out.sort(key=lambda t: t["group"] == "power")
        return out
