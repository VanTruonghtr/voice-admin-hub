"""Hub core: shared state, client fan-out, tool execution, voice pipeline, telemetry."""
from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import socket
import time
from collections import deque
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Callable

from .actions import ALLOWED_TOOLS, ActionError, Actions, collect_metrics
from .ai import AIProvider, AIResult, PromptContext
from .config import CANCEL_WORDS, DISMISS_WORDS, Paths, load_settings
from .lockstate import is_locked
from .memory import MemoryStore
from .pairing import PairingManager
from .power import PowerManager, SystemOps
from .tiles import TileStore, read_profiles
from .timers import TimerManager
from .tts import configure_tts, synthesize_mimi
from .util import contains_word, write_json
from .vad import Vad, pcm_to_wav
from .voiceprint import ENROLL_PROMPTS, VoiceprintStore, extract_features

log = logging.getLogger("hub.core")

LOCKED_MSG = "Laptop đang khóa, mở khóa máy để chạy lệnh này"
NEEDS_UNLOCK = {
    "open_app",
    "open_browser_profile",
    "open_url",
    "play_youtube",
    "youtube_control",
    "search_youtube",
    "search_web",
    "open_folder",
    "take_screenshot",
    "inspect_screen",
    "press_hotkey",
    "toggle_always_on_top",
    "restart_explorer",
    "close_app",
}


@dataclass
class Outcome:
    ok: bool
    line: str
    kind: str = ""  # "open" for launches
    speak: str | None = None


def _cute_confirm(outcomes: list[Outcome]) -> str:
    if len(outcomes) == 1:
        o = outcomes[0]
        line = o.line.strip()
        if o.kind == "open":
            if line.lower().startswith("mở "):
                return f"Dạ, Mimi {line[0].lower()}{line[1:]} cho anh rồi nè!"
            return f"Dạ, Mimi mở {line} cho anh rồi nè!"
        if line.lower().startswith("đã "):
            return f"Dạ, Mimi {line[0].lower()}{line[1:]} ạ!"
        return f"Dạ, {line} xong rồi nè anh!"
    opened = [o.line.strip() for o in outcomes if o.kind == "open"]
    if opened:
        return f"Dạ, Mimi đã mở {', '.join(opened)} cho anh rồi nè!"
    return f"Dạ, Mimi làm xong hết {len(outcomes)} việc cho anh rồi ạ!"


class Client:
    def __init__(self, ws, vad: Vad) -> None:
        self.ws = ws
        self.vad = vad
        self.device = ""
        self.mic = True
        self.tts = False
        self.ignore_until = 0.0

    async def send(self, msg: dict) -> None:
        try:
            await self.ws.send_str(json.dumps(msg, ensure_ascii=False))
        except Exception:
            pass


class Hub:
    def __init__(
        self,
        paths: Paths,
        *,
        ai: AIProvider | None,
        dry_run: bool,
        lock_check: Callable[[], bool] = is_locked,
        tick: float = 1.0,
        local_app: Path | None = None,
        timer_poll: float = 0.5,
        lock_poll: float = 2.0,
        tiles_poll: float = 2.0,
        metrics_poll: float = 3.0,
        on_pin: Callable[[str], None] | None = None,
    ) -> None:
        self.paths = paths
        self.settings = load_settings(paths)
        self.ai = ai
        self.dry_run = dry_run
        self.lock_check = lock_check
        self.local_app = local_app
        self.timer_poll = timer_poll
        self.lock_poll = lock_poll
        self.tiles_poll = tiles_poll
        self.metrics_poll = metrics_poll
        self.clients: set[Client] = set()
        self.status = "idle"
        self.locked = False
        self.free_listen = bool(self.settings.get("free_listen", False))
        self.listen_now_until = 0.0
        self.followup_until = 0.0
        self.alarms: dict[str, str] = {}
        self.metrics: dict = {"cpu": 0, "ram": 0, "bat": None, "charging": False}
        self.history: deque[dict] = deque(maxlen=40)
        self._dialog: deque[tuple[float, str, str]] = deque(maxlen=20)
        self._tasks: set[asyncio.Task] = set()
        self._idle_handle: asyncio.TimerHandle | None = None
        self._proc_lock = asyncio.Lock()
        self.host = socket.gethostname()

        self.pairing = PairingManager(paths.paired, on_pin=on_pin)
        self.memory = MemoryStore(paths.memory)
        self.voiceprint = VoiceprintStore(paths.voiceprint, paths.owner_wav)
        self._enrolling = False
        self._enroll_samples: list[bytes] = []
        self._last_verify: dict = {}
        self.tiles = TileStore(paths.shortcuts, local_app)
        self.actions = Actions(dry_run, local_app)
        self.ops = SystemOps(dry_run)
        self.power = PowerManager(self.ops, self.broadcast, int(self.settings["countdown_seconds"]), tick)
        self.timers = TimerManager(
            paths.timers,
            on_reminder=self._on_reminder,
            on_action=self._on_scheduled_action,
            on_change=self._send_reminders,
        )

    def _record(self, source: str, text: str, result: str, ok: bool) -> None:
        self.history.appendleft(
            {
                "at": datetime.now().strftime("%H:%M:%S"),
                "source": source,
                "text": text,
                "result": result,
                "ok": ok,
            }
        )

    # ------------------------------------------------------------ lifecycle
    async def start(self) -> None:
        self.locked = self._check_lock()
        self.metrics = collect_metrics(dry_run=self.dry_run, awake=self.actions.awake, brightness=self.actions.brightness)
        for coro in (
            self.timers.run(self.timer_poll),
            self._lock_loop(),
            self._tiles_loop(),
            self._metrics_loop(),
        ):
            self._spawn(coro)

    async def close(self) -> None:
        for t in list(self._tasks):
            t.cancel()
        for t in list(self._tasks):
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await t
        await self.power.close()

    def _spawn(self, coro) -> asyncio.Task:
        t = asyncio.create_task(coro)
        self._tasks.add(t)
        t.add_done_callback(self._tasks.discard)
        return t

    def _check_lock(self) -> bool:
        try:
            return bool(self.lock_check())
        except Exception:
            log.exception("lock check failed")
            return self.locked

    async def _lock_loop(self) -> None:
        while True:
            await asyncio.sleep(self.lock_poll)
            now = self._check_lock()
            if now != self.locked:
                self.locked = now
                log.info("locked=%s", now)
                await self.send_state()

    async def _tiles_loop(self) -> None:
        while True:
            await asyncio.sleep(self.tiles_poll)
            if self.tiles.reload_if_changed():
                log.info("shortcuts.json reloaded")
                await self.broadcast(self.config_message())

    async def _metrics_loop(self) -> None:
        tick = 0
        while True:
            await asyncio.sleep(self.metrics_poll)
            if not self.clients:
                continue
            heavy = (tick % 3 == 0)
            tick += 1
            m = await asyncio.to_thread(
                collect_metrics,
                dry_run=self.dry_run,
                awake=self.actions.awake,
                brightness=self.actions.brightness,
                include_heavy=heavy,
            )
            if not heavy:
                # Preserve previous heavy fields so UI pills don't flicker empty
                for k in ("gpu", "audio_apps", "top_procs"):
                    if not m.get(k) and self.metrics.get(k):
                        m[k] = self.metrics[k]
            self.metrics = m
            await self.broadcast({"t": "metrics", **self.metrics})

    # ------------------------------------------------------------ settings update
    async def update_settings(self, patch: dict) -> dict:
        allowed = {
            "assistant_name",
            "wake",
            "free_listen",
            "voice_reply",
            "tts_voice",
            "owner_only",
            "owner_strictness",
            "direct_connect",
            "countdown_seconds",
            "followup_seconds",
            "model",
            "vad_min_rms",
        }
        for k, v in patch.items():
            if k in allowed:
                self.settings[k] = v
        if "free_listen" in patch:
            self.free_listen = bool(self.settings["free_listen"])
        if "tts_voice" in patch and self.settings.get("tts_voice"):
            configure_tts(voice=str(self.settings["tts_voice"]))
        if "countdown_seconds" in patch:
            self.power.total = max(3, min(30, int(self.settings["countdown_seconds"])))
        write_json(self.paths.settings, self.settings)
        await self.broadcast(self.config_message())
        await self.send_state()
        return self.settings

    # ------------------------------------------------------------ messaging
    def config_message(self) -> dict:
        return {
            "t": "config",
            "tiles": self.tiles.client_view(),
            "wake": self.settings["wake"],
            "host": self.host,
            "free_listen": self.free_listen,
        }

    def state_message(self, client: Client | None = None) -> dict:
        return {
            "t": "state",
            "status": self.status,
            "locked": self.locked,
            "mic": client.mic if client else True,
            "free_listen": self.free_listen,
            "listen_now": time.monotonic() < self.listen_now_until,
        }

    async def broadcast(self, msg: dict) -> None:
        for c in list(self.clients):
            await c.send(msg)

    async def _speak(self, text: str | None) -> None:
        msg = (text or "").strip()
        if not msg or not self.settings.get("voice_reply", True):
            return
        payload: dict[str, object] = {"t": "speak", "text": msg}
        if not self.dry_run:
            audio_b64 = await synthesize_mimi(msg)
            if audio_b64:
                payload["audio_b64"] = audio_b64
                payload["mime"] = "audio/mpeg"
        await self.broadcast(payload)

    def _push_dialog(self, role: str, text: str) -> None:
        cleaned = (text or "").strip()
        if cleaned:
            self._dialog.append((time.monotonic(), role, cleaned[:320]))

    def _recent_dialog(self) -> list[tuple[str, str]]:
        cutoff = time.monotonic() - 900.0
        return [(role, txt) for ts, role, txt in self._dialog if ts >= cutoff][-12:]

    def voiceprint_info(self) -> dict:
        step = len(self._enroll_samples)
        prompt = ENROLL_PROMPTS[step] if (self._enrolling and step < len(ENROLL_PROMPTS)) else ""
        return {
            **self.voiceprint.status_dict(),
            "owner_only": bool(self.settings.get("owner_only", True)),
            "strictness": str(self.settings.get("owner_strictness", "medium")),
            "enrolling": self._enrolling,
            "enroll_step": step,
            "enroll_total": len(ENROLL_PROMPTS),
            "enroll_prompt": prompt,
            "last_verify": self._last_verify,
        }

    async def start_voice_enrollment(self) -> dict:
        self._enrolling = True
        self._enroll_samples = []
        prompt = ENROLL_PROMPTS[0]
        msg = f"Mẫu 1/{len(ENROLL_PROMPTS)} · Đọc: {prompt}"
        await self.broadcast({"t": "said", "text": "Bắt đầu học giọng chủ nhân"})
        await self.broadcast({"t": "result", "ok": True, "lines": [msg], "summary": "Học giọng 1/3"})
        self._spawn(self._speak("Dạ, Mimi bắt đầu học giọng của anh nhé! Anh đọc to rõ câu thứ nhất giúp Mimi nha."))
        return self.voiceprint_info()

    async def cancel_voice_enrollment(self) -> dict:
        self._enrolling = False
        self._enroll_samples = []
        await self.broadcast({"t": "result", "ok": True, "lines": ["Đã hủy học giọng"], "summary": "Đã hủy"})
        return self.voiceprint_info()

    async def clear_voiceprint(self) -> dict:
        self._enrolling = False
        self._enroll_samples = []
        self._last_verify = {}
        self.voiceprint.clear()
        await self.broadcast({"t": "result", "ok": True, "lines": ["Đã xóa mẫu giọng chủ nhân"], "summary": "Đã xóa mẫu giọng"})
        return self.voiceprint_info()

    async def send_state(self) -> None:
        for c in list(self.clients):
            await c.send(self.state_message(c))

    async def set_status(self, status: str) -> None:
        self.status = status
        await self.send_state()
        if self._idle_handle:
            self._idle_handle.cancel()
            self._idle_handle = None
        if status in ("done", "error"):
            loop = asyncio.get_running_loop()
            self._idle_handle = loop.call_later(1.5, lambda: self._spawn(self._to_idle(status)))

    async def _to_idle(self, was: str) -> None:
        if self.status == was:
            await self.set_status("idle")

    def _reminders_msg(self) -> dict:
        return {"t": "reminders", "items": self.timers.reminders_public()}

    async def _send_reminders(self) -> None:
        await self.broadcast(self._reminders_msg())

    async def add_client(self, client: Client) -> None:
        self.clients.add(client)
        await client.send(self.config_message())
        await client.send(self.state_message(client))
        await client.send(self._reminders_msg())
        await client.send({"t": "metrics", **self.metrics})
        if self.power.active:
            await client.send({"t": "countdown", "action": self.power.action, "total": self.power.total, "remaining": self.power.total})
        for aid, label in self.alarms.items():
            await client.send({"t": "alarm", "id": aid, "label": label})
        if self.ai is None:
            await client.send({"t": "error", "message": "Chưa có GEMINI_API_KEY nên giọng nói đang tắt; các nút vẫn hoạt động."})

    def remove_client(self, client: Client) -> None:
        self.clients.discard(client)

    # ------------------------------------------------------------ phone messages
    async def on_message(self, client: Client, raw: str) -> None:
        try:
            msg = json.loads(raw)
            t = msg.get("t")
        except (ValueError, AttributeError):
            await client.send({"t": "error", "message": "Tin nhắn không hợp lệ"})
            return
        if t == "tap":
            await self.handle_tap(str(msg.get("id", "")))
        elif t == "media":
            action = str(msg.get("action", ""))
            out = await self.execute_tool("system_control", {"action": action, "value": msg.get("value")})
            self._record("media", action, out.line, out.ok)
            await self.broadcast({"t": "result", "ok": out.ok, "lines": [out.line], "summary": out.line})
        elif t == "hotkey":
            keys = str(msg.get("keys", ""))
            out = await self.execute_tool("press_hotkey", {"keys": keys})
            self._record("hotkey", keys, out.line, out.ok)
            await self.broadcast({"t": "result", "ok": out.ok, "lines": [out.line], "summary": out.line})
        elif t == "always_on_top":
            out = await self.execute_tool("toggle_always_on_top", {})
            await self._push_metrics_now()
            await self.broadcast({"t": "result", "ok": out.ok, "lines": [out.line], "summary": out.line})
        elif t == "app_vol":
            out = await self.execute_tool(
                "set_app_volume",
                {"name": msg.get("name", ""), "delta": msg.get("delta"), "level": msg.get("level"), "toggle_mute": bool(msg.get("mute", False))},
            )
            await self._push_metrics_now()
            await self.broadcast({"t": "result", "ok": out.ok, "lines": [out.line], "summary": out.line})
        elif t == "audio_output":
            out = await self.execute_tool("cycle_audio_output", {})
            await self._push_metrics_now()
            await self.broadcast({"t": "result", "ok": out.ok, "lines": [out.line], "summary": out.line})
        elif t == "pc_mic":
            out = await self.execute_tool("toggle_pc_mic", {"mute": msg.get("mute")})
            await self._push_metrics_now()
            await self.broadcast({"t": "result", "ok": out.ok, "lines": [out.line], "summary": out.line})
        elif t == "seek":
            out = await self.execute_tool("media_seek", {"seconds": int(msg.get("seconds", 10))})
            await self.broadcast({"t": "result", "ok": out.ok, "lines": [out.line], "summary": out.line})
        elif t == "restart_explorer":
            out = await self.execute_tool("restart_explorer", {})
            await self.broadcast({"t": "result", "ok": out.ok, "lines": [out.line], "summary": out.line})
        elif t == "awake":
            out = await self.execute_tool("toggle_awake", {"on": msg.get("on")})
            await self._push_metrics_now()
            await self.broadcast({"t": "result", "ok": out.ok, "lines": [out.line], "summary": out.line})
        elif t == "close_app":
            out = await self.execute_tool("close_app", {"name": str(msg.get("name", ""))})
            await self._push_metrics_now()
            await self.broadcast({"t": "result", "ok": out.ok, "lines": [out.line], "summary": out.line})
        elif t == "admin_tool":
            try:
                line = self.actions.open_admin_tool(str(msg.get("tool", "")))
                await self.broadcast({"t": "result", "ok": True, "lines": [line], "summary": line})
            except ActionError as e:
                await self.broadcast({"t": "result", "ok": False, "lines": [str(e)], "summary": str(e)})
        elif t == "open_folder":
            out = await self.execute_tool("open_folder", {"target": str(msg.get("target", "screenshots"))})
            await self.broadcast({"t": "result", "ok": out.ok, "lines": [out.line], "summary": out.line})
        elif t == "vision":
            self._spawn(self._run_vision(str(msg.get("question", ""))))
        elif t == "brightness":
            out = await self.execute_tool("set_brightness", {"level": msg.get("level"), "delta": msg.get("delta")})
            await self._push_metrics_now()
            await self.broadcast({"t": "result", "ok": out.ok, "lines": [out.line], "summary": out.line})
        elif t == "monitor_off":
            out = await self.execute_tool("monitor_off", {})
            await self.broadcast({"t": "result", "ok": out.ok, "lines": [out.line], "summary": out.line})
        elif t == "screenshot":
            out = await self.execute_tool("take_screenshot", {})
            await self.broadcast({"t": "result", "ok": out.ok, "lines": [out.line], "summary": out.line})
        elif t == "listen_now":
            self.listen_now_until = time.monotonic() + 10.0
            client.mic = True
            client.vad.reset()
            await self.set_status("listening")
        elif t == "free_listen":
            self.free_listen = bool(msg.get("on", False))
            self.settings["free_listen"] = self.free_listen
            await self.send_state()
        elif t == "cancel":
            await self.cancel_all()
        elif t == "dismiss":
            await self.dismiss_alarms()
        elif t == "mic":
            client.mic = bool(msg.get("on", True))
            client.vad.reset()
            await client.send(self.state_message(client))
        elif t == "tts":
            client.tts = bool(msg.get("playing"))
            if not client.tts:
                client.ignore_until = time.monotonic() + 0.5
            client.vad.reset()
        elif t == "hello":
            client.device = str(msg.get("device", ""))[:80]
            log.info("hello from %s", client.device)

    async def cancel_all(self) -> bool:
        did = await self.power.cancel()
        n = self.timers.cancel_where(lambda i: i["kind"] == "action" and i.get("tool") == "system_power")
        if n:
            await self._send_reminders()
        return did or bool(n)

    async def dismiss_alarms(self) -> None:
        for aid in list(self.alarms):
            self.alarms.pop(aid, None)
            await self.broadcast({"t": "alarm_end", "id": aid})

    async def _on_reminder(self, item: dict) -> None:
        self.alarms[item["id"]] = item["label"]
        log.info("alarm %s %s", item["id"], item["label"])
        await self.broadcast({"t": "alarm", "id": item["id"], "label": item["label"]})
        aid = item["id"]
        limit = float(self.settings["alarm_max_seconds"])

        async def auto_end():
            await asyncio.sleep(limit)
            if self.alarms.pop(aid, None) is not None:
                await self.broadcast({"t": "alarm_end", "id": aid})

        self._spawn(auto_end())

    async def _on_scheduled_action(self, item: dict) -> None:
        out = await self.execute_tool(item["tool"], item.get("args") or {})
        log.info("scheduled %s -> %s", item["tool"], out)
        self._record("timer", item["tool"], out.line, out.ok)
        await self.broadcast({"t": "result", "ok": out.ok, "lines": [out.line], "summary": out.line})

    # ------------------------------------------------------------ tool execution
    async def handle_tap(self, tile_id: str) -> None:
        tile = self.tiles.get(tile_id)
        if tile is None:
            await self.broadcast({"t": "result", "ok": False, "lines": ["Không tìm thấy mục"], "summary": "Không tìm thấy mục"})
            return
        out = await self.run_tile(tile)
        log.info("tap %s -> %s", tile_id, out)
        self._record("tap", tile.get("label", tile_id), out.line, out.ok)
        await self.broadcast({"t": "result", "ok": out.ok, "lines": [out.line], "summary": out.line})

    async def run_tile(self, tile: dict) -> Outcome:
        if tile.get("kind") == "power":
            return await self.system_power(tile.get("action", ""), 0)
        if self.locked:
            return Outcome(False, LOCKED_MSG)
        if tile.get("kind") == "macro":
            steps = tile.get("steps") or []
            if not isinstance(steps, list) or not steps:
                return Outcome(False, f"Macro {tile['label']} chưa có bước nào")
            opened: list[str] = []
            for step_id in steps:
                sub = self.tiles.get(str(step_id))
                if sub and sub.get("kind") != "macro":
                    res = await self.run_tile(sub)
                    if res.ok:
                        opened.append(res.line)
            if not opened:
                return Outcome(False, f"Không mở được mục nào trong {tile['label']}")
            return Outcome(True, f"{tile['label']}: {', '.join(opened)}", "open")
        try:
            return Outcome(True, self.actions.run_tile(tile), "open")
        except ActionError as e:
            return Outcome(False, str(e))

    async def system_power(self, action: str, delay: float) -> Outcome:
        action = (action or "").lower()
        if action == "cancel":
            did = await self.cancel_all()
            return Outcome(True, "Đã hủy" if did else "Không có lệnh nào để hủy")
        if action not in ("shutdown", "restart", "sleep", "lock"):
            return Outcome(False, f"Hành động nguồn không hợp lệ: {action}")
        if delay and float(delay) > 0:
            self.timers.add_action("system_power", {"action": action}, float(delay))
            await self._send_reminders()
            return Outcome(True, f"Đã hẹn {self._power_label(action)} sau {int(float(delay))} giây")
        if action in ("shutdown", "restart"):
            if not await self.power.start(action):
                return Outcome(False, "Đang đếm ngược, nói hủy để dừng")
            return Outcome(True, f"{self._power_label(action).capitalize()} sau {self.power.total} giây (nói hủy để dừng)")
        self.ops.run(action)
        return Outcome(True, self._power_label(action).capitalize())

    @staticmethod
    def _power_label(action: str) -> str:
        return {"shutdown": "tắt máy", "restart": "khởi động lại", "sleep": "ngủ", "lock": "khóa máy"}[action]

    async def execute_tool(self, name: str, args: dict | None) -> Outcome:
        args = args if isinstance(args, dict) else {}
        try:
            if name in NEEDS_UNLOCK and self.locked:
                return Outcome(False, LOCKED_MSG)
            if name == "open_app":
                tile = self.tiles.get(str(args.get("id", "")))
                if tile is None:
                    return Outcome(False, f"Không tìm thấy mục {args.get('id')}")
                return await self.run_tile(tile)
            if name == "open_browser_profile":
                line = self.actions.open_browser_profile(args.get("browser", "chrome"), args.get("profile"), args.get("url"))
                return Outcome(True, line, "open")
            if name == "open_url":
                return Outcome(True, self.actions.open_url(args.get("url", ""), args.get("browser"), args.get("profile")), "open")
            if name == "play_youtube":
                line = await asyncio.to_thread(
                    self.actions.play_youtube, args.get("query", ""), args.get("browser"), args.get("profile")
                )
                return Outcome(True, line, "open")
            if name == "youtube_control":
                line = await asyncio.to_thread(self.actions.youtube_control, str(args.get("action", "play_pause")))
                return Outcome(True, line)
            if name == "search_youtube":
                return Outcome(True, self.actions.search_youtube(args.get("query", ""), args.get("browser"), args.get("profile")), "open")
            if name == "search_web":
                return Outcome(True, self.actions.search_web(args.get("query", ""), args.get("browser"), args.get("profile")), "open")
            if name == "open_folder":
                return Outcome(True, self.actions.open_folder(args.get("target", "downloads")), "open")
            if name == "take_screenshot":
                line = await asyncio.to_thread(self.actions.take_screenshot, True)
                return Outcome(True, line)
            if name == "inspect_screen":
                if self.ai is None:
                    return Outcome(False, "Chưa có GEMINI_API_KEY để phân tích màn hình")
                png = await asyncio.to_thread(self.actions.capture_screen_png_bytes)
                ans = await self.ai.inspect_screen(png, str(args.get("question", "")))
                return Outcome(True, ans, speak=ans)
            if name == "press_hotkey":
                return Outcome(True, self.actions.press_hotkey(str(args.get("keys", ""))))
            if name == "toggle_always_on_top":
                _, line = await asyncio.to_thread(self.actions.toggle_always_on_top)
                return Outcome(True, line)
            if name == "set_app_volume":
                line = await asyncio.to_thread(
                    self.actions.set_app_volume,
                    str(args.get("name", "")),
                    args.get("delta"),
                    args.get("level"),
                    bool(args.get("toggle_mute", False)),
                )
                return Outcome(True, line)
            if name == "cycle_audio_output":
                line = await asyncio.to_thread(self.actions.cycle_audio_output)
                return Outcome(True, line)
            if name == "toggle_pc_mic":
                _, line = await asyncio.to_thread(self.actions.toggle_pc_mic, args.get("mute"))
                return Outcome(True, line)
            if name == "media_seek":
                return Outcome(True, self.actions.media_seek(int(args.get("seconds", 10))))
            if name == "restart_explorer":
                line = await asyncio.to_thread(self.actions.restart_explorer)
                return Outcome(True, line)
            if name == "toggle_awake":
                _, line = await asyncio.to_thread(self.actions.toggle_awake, args.get("on"))
                return Outcome(True, line)
            if name == "set_brightness":
                line = await asyncio.to_thread(self.actions.set_brightness, args.get("level"), args.get("delta"))
                return Outcome(True, line)
            if name == "monitor_off":
                return Outcome(True, self.actions.monitor_off())
            if name == "system_status":
                m = await asyncio.to_thread(
                    collect_metrics, dry_run=self.dry_run, awake=self.actions.awake, brightness=self.actions.brightness
                )
                self.metrics = m
                gpu_s = f", GPU {m['gpu']}%" if m.get("gpu") is not None else ""
                bat_s = f", pin {m['bat']}%{' đang sạc' if m['charging'] else ''}" if m["bat"] is not None else ""
                disk_s = f", ổ C còn {m['disk_free_gb']} GB" if m.get("disk_free_gb") else ""
                text = f"CPU {m['cpu']}%, RAM {m['ram']}%{gpu_s}{bat_s}{disk_s}"
                return Outcome(True, text, speak=text)
            if name == "system_power":
                return await self.system_power(args.get("action", ""), args.get("delay_seconds") or 0)
            if name == "system_control":
                return Outcome(True, self.actions.system_control(args.get("action", ""), args.get("value")))
            if name == "close_app":
                return Outcome(True, self.actions.close_app(args.get("name", "")))
            if name == "open_admin_tool":
                return Outcome(True, self.actions.open_admin_tool(str(args.get("tool", ""))), "open")
            if name == "remember_instruction":
                rule = str(args.get("rule", "")).strip()
                item = self.memory.add(rule)
                return Outcome(True, f"Đã ghi nhớ: {item['rule']}")
            if name == "forget_instruction":
                removed = self.memory.forget_matching(str(args.get("keyword", "")))
                if not removed:
                    return Outcome(False, "Mimi không thấy quy tắc nào khớp để xóa")
                return Outcome(True, f"Đã quên {len(removed)} quy tắc")
            if name == "list_memories":
                rules = self.memory.prompt_lines()
                if not rules:
                    text = "Mimi chưa có ghi nhớ riêng nào, anh cứ dặn Mimi nhé"
                else:
                    text = "Mimi đang nhớ " + "; ".join(rules[:5])
                return Outcome(True, text, speak=text)
            if name == "start_voice_enroll":
                await self.start_voice_enrollment()
                return Outcome(True, f"Bắt đầu học giọng · Mẫu 1/{len(ENROLL_PROMPTS)}: {ENROLL_PROMPTS[0]}")
            if name == "set_reminder":
                delay = float(args.get("delay_seconds") or 0)
                item = self.timers.add_reminder(str(args.get("label", "")), delay)
                await self._send_reminders()
                return Outcome(True, f"Nhắc: {item['label']} lúc {item['at'][11:16]}")
            if name == "list_timers":
                lines = self.timers.describe()
                text = "; ".join(lines) if lines else "Không có hẹn giờ nào"
                return Outcome(True, text, speak=text)
            if name == "cancel_timer":
                removed = self.timers.cancel(str(args.get("id", "all")))
                await self._send_reminders()
                return Outcome(bool(removed), f"Đã hủy {len(removed)} hẹn giờ" if removed else "Không thấy hẹn giờ")
            if name == "schedule_action":
                tool = args.get("tool")
                if tool not in ALLOWED_TOOLS:
                    return Outcome(False, "Không thể hẹn lệnh này")
                self.timers.add_action(tool, args.get("args") or {}, float(args.get("delay_seconds") or 0))
                await self._send_reminders()
                return Outcome(True, f"Đã hẹn {tool} sau {int(float(args.get('delay_seconds') or 0))} giây")
            return Outcome(False, f"Lệnh không hỗ trợ: {name}")
        except ActionError as e:
            return Outcome(False, str(e))
        except (TypeError, ValueError) as e:
            return Outcome(False, f"Tham số không hợp lệ ({e})")
        except Exception as e:
            log.exception("tool %s failed", name)
            return Outcome(False, f"Lỗi: {e}")

    async def _push_metrics_now(self) -> None:
        self.metrics = await asyncio.to_thread(
            collect_metrics, dry_run=self.dry_run, awake=self.actions.awake, brightness=self.actions.brightness
        )
        await self.broadcast({"t": "metrics", **self.metrics})

    async def _run_vision(self, question: str) -> None:
        if self.locked:
            await self.broadcast({"t": "result", "ok": False, "lines": [LOCKED_MSG], "summary": LOCKED_MSG})
            return
        if self.ai is None:
            await self.broadcast({"t": "result", "ok": False, "lines": ["Chưa có GEMINI_API_KEY"], "summary": "Thiếu API key"})
            return
        await self.set_status("thinking")
        try:
            png = await asyncio.to_thread(self.actions.capture_screen_png_bytes)
            ans = await self.ai.inspect_screen(png, question)
            self._record("vision", question or "Nhìn màn hình", ans, True)
            await self.broadcast({"t": "said", "text": question or "Nhìn màn hình laptop"})
            await self.broadcast({"t": "result", "ok": True, "lines": [ans], "summary": "Mimi nhìn màn hình"})
            self._push_dialog("user", question or "Nhìn màn hình laptop")
            self._push_dialog("mimi", ans)
            self._spawn(self._speak(ans))
            await self.set_status("done")
        except Exception as e:
            log.exception("vision failed")
            await self.broadcast({"t": "result", "ok": False, "lines": [f"Lỗi nhìn màn hình: {e}"], "summary": "Lỗi phân tích"})
            await self.set_status("error")

    # ------------------------------------------------------------ voice pipeline
    def new_vad(self) -> Vad:
        s = self.settings
        return Vad(min_rms=float(s["vad_min_rms"]), silence_s=float(s["silence_seconds"]), max_s=float(s["max_utterance_seconds"]))

    async def on_audio(self, client: Client, data: bytes) -> None:
        if self.ai is None or not client.mic or client.tts or time.monotonic() < client.ignore_until:
            return
        was = client.vad.speaking
        utts = client.vad.feed(data)
        if client.vad.speaking and not was and self.status == "idle":
            await self.set_status("listening")
        elif was and not client.vad.speaking and not utts and self.status == "listening":
            if time.monotonic() >= self.listen_now_until:
                await self.set_status("idle")
        for u in utts:
            self._spawn(self.handle_utterance(u))

    def _context(self, countdown: bool, alarm_active: bool, forced_free: bool) -> PromptContext:
        from .tiles import local_appdata

        base = local_appdata(self.local_app)
        use_owner_ref = (
            bool(self.settings.get("owner_only", True))
            and self.voiceprint.enrolled
            and not (countdown or alarm_active)
        )
        return PromptContext(
            wake=list(self.settings["wake"]),
            tiles=self.tiles.client_view(),
            profiles={b: read_profiles(b, base) for b in ("chrome", "coccoc")},
            now=datetime.now().strftime("%A %Y-%m-%d %H:%M:%S"),
            assistant_name=str(self.settings.get("assistant_name", "Mimi")),
            recent_turns=self._recent_dialog(),
            memories=self.memory.prompt_lines(),
            active_window=str(self.metrics.get("active") or ""),
            now_playing=str(self.metrics.get("now_playing") or ""),
            output_device=str(self.metrics.get("output_device") or ""),
            owner_voice_b64=self.voiceprint.owner_wav_b64 if use_owner_ref else None,
            locked=self.locked,
            followup=time.monotonic() < self.followup_until,
            free_listen=self.free_listen or forced_free,
            countdown=countdown,
            alarm_active=alarm_active,
        )

    async def _handle_enroll_clip(self, pcm: bytes) -> None:
        feat = await asyncio.to_thread(extract_features, pcm)
        step = len(self._enroll_samples)
        if feat is None or feat.duration_s < 0.7 or feat.speech_band_ratio < 0.35:
            prompt = ENROLL_PROMPTS[min(step, len(ENROLL_PROMPTS) - 1)]
            msg = f"Nghe chưa rõ, anh đọc lại mẫu {step + 1}/{len(ENROLL_PROMPTS)}: {prompt}"
            await self.broadcast({"t": "result", "ok": False, "lines": [msg], "summary": "Đọc lại nhé"})
            self._spawn(self._speak("Ủa hơi nhỏ hoặc ngắn quá, anh đọc lại câu này rõ hơn giúp Mimi nha!"))
            await self.set_status("idle")
            return
        self._enroll_samples.append(pcm)
        done = len(self._enroll_samples)
        total = len(ENROLL_PROMPTS)
        if done < total:
            nxt = ENROLL_PROMPTS[done]
            msg = f"Mẫu {done + 1}/{total} · Đọc: {nxt}"
            await self.broadcast({"t": "said", "text": f"Đã thu mẫu giọng {done}/{total}"})
            await self.broadcast({"t": "result", "ok": True, "lines": [msg], "summary": f"Học giọng {done + 1}/{total}"})
            self._spawn(self._speak(f"Dạ, Mimi thu xong mẫu {done} rồi nè! Anh đọc tiếp câu thứ {done + 1} nhé."))
            await self.set_status("idle")
            return
        try:
            await asyncio.to_thread(self.voiceprint.save_enrollment, list(self._enroll_samples))
        finally:
            self._enrolling = False
            self._enroll_samples = []
        self.settings["owner_only"] = True
        write_json(self.paths.settings, self.settings)
        reply = "Xong hết 3 mẫu rồi ạ! Từ giờ Mimi chỉ nghe riêng giọng của anh thôi, nhạc hay giọng khác Mimi bỏ qua hết nha!"
        self._record("voice", "Học giọng chủ nhân", "Đã học xong 3 mẫu giọng", True)
        await self.broadcast({"t": "said", "text": "Đã học xong giọng chủ nhân (3/3)"})
        await self.broadcast({"t": "result", "ok": True, "lines": [reply], "summary": "Đã học giọng xong"})
        self._spawn(self._speak(reply))
        await self.set_status("done")

    async def handle_utterance(self, pcm: bytes) -> None:
        if self._enrolling:
            async with self._proc_lock:
                await self._handle_enroll_clip(pcm)
            return
        if self.ai is None:
            return
        # Drop background noise clips if AI is already busy processing a command
        if self._proc_lock.locked() and not self.power.active and not self.alarms:
            log.debug("dropping utterance while AI busy")
            return
        async with self._proc_lock:
            try:
                await self._process(pcm)
            except Exception as e:
                log.exception("utterance failed")
                await self.broadcast({"t": "error", "message": f"Lỗi xử lý giọng nói: {e}"})
                await self.set_status("error")

    async def _process(self, pcm: bytes) -> None:
        counting = self.power.active
        alarm_on = bool(self.alarms)
        forced_free = time.monotonic() < self.listen_now_until

        # Layer 1: Local pure-NumPy music gate + owner voiceprint check (~8ms, 0 API cost)
        if not (counting or alarm_on):
            vr = await asyncio.to_thread(
                self.voiceprint.verify,
                pcm,
                owner_only=bool(self.settings.get("owner_only", True)),
                strictness=str(self.settings.get("owner_strictness", "medium")),
            )
            self._last_verify = {
                "at": datetime.now().strftime("%H:%M:%S"),
                "accepted": vr.accepted,
                "score": round(vr.score, 2),
                "reason": vr.reason,
                "is_music": vr.is_music,
            }
            if not vr.accepted:
                log.info("voiceprint blocked: %s", vr.reason)
                await self.set_status("idle")
                return

        await self.set_status("thinking")
        res: AIResult = await self.ai.process(pcm_to_wav(pcm), self._context(counting, alarm_on, forced_free))  # type: ignore[union-attr]
        if res.transcript.strip():
            self.listen_now_until = 0.0
        log.info(
            "heard: %r wake=%s calls=%s answer=%r",
            res.transcript,
            res.wake,
            [(c.name, c.args) for c in res.calls],
            res.answer,
        )
        if counting or self.power.active:
            if any(contains_word(res.transcript, w) for w in CANCEL_WORDS):
                await self.cancel_all()
                reply = "Dạ, Mimi đã hủy ngay cho anh rồi nè!"
                self._record("voice", res.transcript, reply, True)
                await self.broadcast({"t": "said", "text": res.transcript})
                await self.broadcast({"t": "result", "ok": True, "lines": [reply], "summary": "Đã hủy"})
                self._spawn(self._speak(reply))
                await self.set_status("done")
            else:
                await self.set_status("idle")
            return
        if alarm_on or self.alarms:
            if any(contains_word(res.transcript, w) for w in DISMISS_WORDS):
                await self.dismiss_alarms()
                reply = "Dạ, Mimi tắt chuông báo thức rồi ạ!"
                self._record("voice", res.transcript, reply, True)
                await self.broadcast({"t": "said", "text": res.transcript})
                await self.broadcast({"t": "result", "ok": True, "lines": [reply], "summary": "Đã tắt báo thức"})
                self._spawn(self._speak(reply))
                await self.set_status("done")
            else:
                await self.set_status("idle")
            return

        in_follow = time.monotonic() < self.followup_until or self.free_listen or forced_free
        wake = res.wake or any(contains_word(res.transcript, w) for w in self.settings["wake"])
        if not (wake or in_follow) or not (res.calls or res.answer or res.transcript):
            await self.set_status("idle")
            return
        if not wake and in_follow and not (res.calls or res.answer):
            await self.set_status("idle")
            return
        await self.broadcast({"t": "said", "text": res.transcript})
        self._push_dialog("user", res.transcript)
        outcomes = [await self.execute_tool(c.name, c.args) for c in res.calls]
        if outcomes:
            lines = [o.line for o in outcomes]
            ok = all(o.ok for o in outcomes)
            opens = sum(1 for o in outcomes if o.ok and o.kind == "open")
            if not ok:
                summary = next(o.line for o in outcomes if not o.ok)
            elif opens:
                summary = f"Đã mở {opens} mục"
            else:
                summary = lines[-1]
            factual = next((o.speak for o in outcomes if o.speak), None)
            if not ok:
                speak = f"Ơ, {summary[0].lower() + summary[1:] if summary else summary} nhé anh!"
            elif factual:
                speak = f"Dạ, {factual} ạ!"
            else:
                speak = res.answer or _cute_confirm(outcomes)
            shown_lines = [speak] if (ok and (factual or res.answer)) else lines
            act_note = ", ".join(f"{c.name}({c.args})->{'OK' if o.ok else 'LỖI:' + o.line}" for c, o in zip(res.calls, outcomes))
            self._record("voice", res.transcript, speak, ok)
            self._push_dialog("mimi", f"[{act_note}] {speak}")
            await self.broadcast({"t": "result", "ok": ok, "lines": shown_lines, "summary": summary})
            self.followup_until = time.monotonic() + float(self.settings["followup_seconds"])
            self._spawn(self._speak(speak))
        elif res.answer:
            self._record("voice", res.transcript, res.answer, True)
            self._push_dialog("mimi", res.answer)
            is_q = "?" in res.answer
            await self.broadcast({"t": "result", "ok": True, "lines": [res.answer], "summary": "Mimi hỏi lại" if is_q else "Mimi trả lời"})
            self.followup_until = time.monotonic() + max(30.0 if is_q else 0.0, float(self.settings["followup_seconds"]))
            self._spawn(self._speak(res.answer))
        await self.set_status("done")
