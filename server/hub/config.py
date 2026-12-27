"""Paths, settings, secrets."""
from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from pathlib import Path

from .util import read_json

log = logging.getLogger("hub.config")

DEFAULT_SETTINGS = {
    "port": 8765,
    "discovery_port": 8766,
    "direct_connect": True,
    "assistant_name": "Mimi",
    "model": "gemini-3.5-flash-lite",
    "tts_model": "gemini-3.8-flash-tts",
    "tts_voice": "vi-vn-assistant-8",
    "wake": ["mimi", "mi mi", "mimi ơi", "trợ lý"],
    "free_listen": True,
    "voice_reply": True,
    "owner_only": True,
    "owner_strictness": "medium",
    "countdown_seconds": 8,
    "followup_seconds": 25,
    "silence_seconds": 0.8,
    "max_utterance_seconds": 12,
    "vad_min_rms": 650,
    "ai_timeout_seconds": 25,
    "alarm_max_seconds": 120,
}

CANCEL_WORDS = ["hủy", "thôi", "dừng", "cancel", "stop"]
DISMISS_WORDS = ["ok", "tắt", "dừng", "biết rồi", "xong", "được rồi", "dismiss", "stop"]


@dataclass
class Paths:
    root: Path

    def __post_init__(self) -> None:
        self.root = Path(self.root)

    @property
    def config(self) -> Path:
        return self.root / "config"

    @property
    def logs(self) -> Path:
        return self.root / "logs"

    @property
    def settings(self) -> Path:
        return self.config / "settings.json"

    @property
    def shortcuts(self) -> Path:
        return self.config / "shortcuts.json"

    @property
    def paired(self) -> Path:
        return self.config / "paired_devices.json"

    @property
    def timers(self) -> Path:
        return self.config / "timers.json"

    @property
    def memory(self) -> Path:
        return self.config / "memory.json"

    @property
    def voiceprint(self) -> Path:
        return self.config / "voiceprint.json"

    @property
    def owner_wav(self) -> Path:
        return self.config / "owner_voice.wav"

    @property
    def secrets(self) -> Path:
        return self.config / "secrets.env"


def default_root() -> Path:
    env = os.environ.get("VAH_ROOT")
    if env:
        return Path(env)
    return Path(__file__).resolve().parents[2]


def is_dry_run() -> bool:
    return os.environ.get("VAH_DRY_RUN", "").strip().lower() in ("1", "true", "yes")


def load_settings(paths: Paths) -> dict:
    data = dict(DEFAULT_SETTINGS)
    try:
        user = read_json(paths.settings, {}) or {}
        if isinstance(user, dict):
            data.update(user)
    except Exception as e:  # bad JSON must not stop the server
        log.error("settings.json invalid, using defaults: %s", e)
    return data


def load_api_key(paths: Paths) -> str | None:
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    if key:
        return key
    try:
        for line in paths.secrets.read_text(encoding="utf-8-sig").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            if k.strip() == "GEMINI_API_KEY":
                v = v.strip().strip('"').strip("'")
                return v or None
    except FileNotFoundError:
        pass
    return None
