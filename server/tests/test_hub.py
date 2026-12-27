from __future__ import annotations

import asyncio
import json
from pathlib import Path

import numpy as np
from aiohttp.test_utils import TestClient, TestServer

from hub.ai import AIResult, PromptContext, ToolCall
from hub.config import Paths
from hub.core import Hub
from hub.discovery import DiscoveryService
from hub.pairing import PairingManager
from hub.server import create_app
from hub.tiles import TileStore, read_profiles
from hub.vad import Vad


class FakeAI:
    def __init__(self, result: AIResult) -> None:
        self.result = result
        self.calls: list[PromptContext] = []

    async def process(self, wav: bytes, ctx: PromptContext) -> AIResult:
        self.calls.append(ctx)
        return self.result

    async def inspect_screen(self, png: bytes, question: str) -> str:
        assert png.startswith(b"\x89PNG")
        return "Màn hình đang mở Antigravity, không có lỗi."


def _make_local_app(tmp_path: Path) -> Path:
    local = tmp_path / "Local"
    chrome_ls = local / "Google" / "Chrome" / "User Data" / "Local State"
    chrome_ls.parent.mkdir(parents=True, exist_ok=True)
    chrome_ls.write_text(
        json.dumps(
            {
                "profile": {
                    "info_cache": {
                        "Default": {"name": "Trường"},
                        "Profile 1": {"name": "Văn Trường"},
                        "Profile 2": {"name": "Johnny"},
                    }
                }
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    return local


def test_pairing_and_lockout(tmp_path: Path) -> None:
    now = 0.0
    pm = PairingManager(tmp_path / "paired.json", clock=lambda: now, max_fails=5, lockout=60)
    pin = pm.pin
    assert len(pin) == 6
    token = pm.pair(pin, "K50 Pro")
    assert token is not None and len(token) == 64
    assert pm.verify(token)
    assert not pm.verify("bad-token")

    assert pm.pair(pin, "K50 Pro") is None
    for _ in range(4):
        assert pm.pair("000000", "K50 Pro") is None
    assert pm.retry_after > 0
    assert pm.pair(pm.pin, "K50 Pro") is None
    now += 61.0
    assert pm.pair(pm.pin, "K50 Pro") is not None


def test_chrome_profiles_utf8_and_power_tiles(tmp_path: Path) -> None:
    local = _make_local_app(tmp_path)
    profiles = read_profiles("chrome", local)
    names = {p["dir"]: p["name"] for p in profiles}
    assert names["Default"] == "Trường"
    assert names["Profile 1"] == "Văn Trường"
    assert names["Profile 2"] == "Johnny"

    store = TileStore(tmp_path / "shortcuts.json", local_app=local)
    labels = [t["label"] for t in store.client_view()]
    assert any("Johnny" in x for x in labels)
    assert any("Văn Trường" in x for x in labels)
    ids = {t["id"] for t in store.client_view()}
    assert {"power-sleep", "power-lock", "power-restart", "power-shutdown"}.issubset(ids)


def test_discovery_payload() -> None:
    d = DiscoveryService(discovery_port=8766, http_port=8765, host="HTR", ip_fn=lambda: ["192.168.1.10"])
    obj = json.loads(d.payload().decode("utf-8"))
    assert obj["vah"] == 1
    assert obj["ip"] == "192.168.1.10"
    assert obj["port"] == 8765
    assert obj["host"] == "HTR"


def test_vad_segments_utterance() -> None:
    vad = Vad(min_rms=500, silence_s=0.3, max_s=5.0)
    chunk = 640
    loud = (np.sin(np.linspace(0, 20, chunk)) * 8000).astype("<i2").tobytes()
    quiet = (np.zeros(chunk, dtype="<i2")).tobytes()

    utts: list[bytes] = []
    for _ in range(5):
        utts.extend(vad.feed(quiet))
    assert not utts
    for _ in range(10):
        utts.extend(vad.feed(loud))
    assert vad.speaking
    for _ in range(12):
        utts.extend(vad.feed(quiet))
    assert len(utts) == 1
    assert len(utts[0]) > len(loud) * 5


def test_countdown_cancel_locked_and_new_tools(tmp_path: Path) -> None:
    async def run() -> None:
        local = _make_local_app(tmp_path)
        locked = {"val": True}
        hub = Hub(
            Paths(tmp_path),
            ai=None,
            dry_run=True,
            lock_check=lambda: locked["val"],
            lock_poll=0.02,
            tick=0.05,
            local_app=local,
        )
        await hub.start()
        try:
            # Blocked when locked
            out = await hub.execute_tool("open_app", {"id": "chrome-johnny"})
            assert not out.ok
            assert "khóa" in out.line.lower()

            # Allowed when locked: media & system_status
            st = await hub.execute_tool("system_status", {})
            assert st.ok and "CPU" in st.line
            med = await hub.execute_tool("system_control", {"action": "play_pause"})
            assert med.ok

            # Allowed when unlocked
            locked["val"] = False
            await asyncio.sleep(0.08)
            assert (await hub.execute_tool("open_app", {"id": "chrome-johnny"})).ok
            assert (await hub.execute_tool("search_youtube", {"query": "lofi chill"})).ok
            assert (await hub.execute_tool("search_web", {"query": "thời tiết hà nội"})).ok
            assert (await hub.execute_tool("open_folder", {"target": "downloads"})).ok
            assert (await hub.execute_tool("take_screenshot", {})).ok
            assert (await hub.execute_tool("press_hotkey", {"keys": "win+d"})).ok
            assert (await hub.execute_tool("toggle_always_on_top", {})).ok
            assert (await hub.execute_tool("set_app_volume", {"name": "Chrome", "delta": 10})).ok
            assert (await hub.execute_tool("cycle_audio_output", {})).ok
            assert (await hub.execute_tool("toggle_pc_mic", {"mute": True})).ok
            assert (await hub.execute_tool("media_seek", {"seconds": -10})).ok
            assert (await hub.execute_tool("restart_explorer", {})).ok
            assert (await hub.execute_tool("toggle_awake", {"on": True})).ok
            assert (await hub.execute_tool("set_brightness", {"level": 60})).ok
            assert (await hub.execute_tool("monitor_off", {})).ok
            # Protected system process cannot be closed
            prot = await hub.execute_tool("close_app", {"name": "explorer"})
            assert not prot.ok

            # Countdown starts and cancels cleanly
            p_out = await hub.system_power("shutdown", 0)
            assert p_out.ok
            assert hub.power.active
            assert await hub.cancel_all()
            assert not hub.power.active
        finally:
            await hub.close()

    asyncio.run(run())


def test_ws_direct_connect_and_dashboard_e2e(tmp_path: Path) -> None:
    async def run() -> None:
        local = _make_local_app(tmp_path)
        ai = FakeAI(
            AIResult(
                transcript="mở youtube nhạc nhẹ",
                wake=True,
                calls=[ToolCall("search_youtube", {"query": "nhạc nhẹ"})],
                answer=None,
            )
        )
        hub = Hub(
            Paths(tmp_path),
            ai=ai,
            dry_run=True,
            lock_check=lambda: False,
            tick=0.05,
            local_app=local,
        )
        app = create_app(hub, enable_discovery=False)
        async with TestClient(TestServer(app)) as client:
            r = await client.get("/health")
            assert r.status == 200
            data = await r.json()
            assert data["ok"] is True and data["direct"] is True

            # Loopback dashboard works
            dash = await client.get("/")
            assert dash.status == 200
            st_api = await client.get("/api/status")
            assert st_api.status == 200

            # Direct connect to /ws WITHOUT token succeeds when direct_connect=True
            async with client.ws_connect("/ws") as ws:
                cfg = await ws.receive_json(timeout=2)
                assert cfg["t"] == "config"
                st = await ws.receive_json(timeout=2)
                assert st["t"] == "state"
                rem = await ws.receive_json(timeout=2)
                assert rem["t"] == "reminders"
                met = await ws.receive_json(timeout=2)
                assert met["t"] == "metrics"

                # Media quick button works
                await ws.send_json({"t": "media", "action": "volume_up"})
                mres = await ws.receive_json(timeout=2)
                assert mres["t"] == "result" and mres["ok"] is True

                # Vision AI screen inspection works
                await ws.send_json({"t": "vision", "question": "xem màn hình"})
                seen_v = False
                for _ in range(8):
                    m = await ws.receive_json(timeout=3)
                    if m["t"] == "result" and m["ok"] is True and "Antigravity" in m["lines"][0]:
                        seen_v = True
                        break
                assert seen_v

                # Listen-now + free speech triggers AI without wake word
                await ws.send_json({"t": "listen_now"})
                await ws.receive_json(timeout=2)  # state: listening
                chunk = 640
                voice_pcm = _synth_voice(145.0, (580.0, 1550.0), 0.6)
                quiet = (np.zeros(chunk, dtype="<i2")).tobytes()
                for off in range(0, len(voice_pcm), chunk * 2):
                    await ws.send_bytes(voice_pcm[off : off + chunk * 2])
                for _ in range(30):
                    await ws.send_bytes(quiet)

                seen_said = False
                seen_res = False
                for _ in range(12):
                    m = await ws.receive_json(timeout=3)
                    if m["t"] == "said":
                        seen_said = True
                    if m["t"] == "result" and m["ok"] is True:
                        seen_res = True
                    if seen_said and seen_res:
                        break
                assert seen_said and seen_res

    asyncio.run(run())


def test_mimi_clarification_memory_and_voice_reply(tmp_path: Path) -> None:
    from hub.core import Client

    async def run() -> None:
        local = _make_local_app(tmp_path)
        seen_ctxs = []

        class SeqAI:
            def __init__(self) -> None:
                self.replies = [
                    AIResult(
                        transcript="Mimi ơi mở Chrome đi",
                        wake=True,
                        calls=[],
                        answer="Dạ anh muốn Mimi mở Chrome Trường, Văn Trường hay Johnny ạ?",
                    ),
                    AIResult(
                        transcript="Văn Trường đi",
                        wake=True,
                        calls=[ToolCall("open_browser_profile", {"browser": "chrome", "profile": "Văn Trường"})],
                        answer="Dạ, Mimi mở Chrome Văn Trường cho anh liền nè!",
                    ),
                ]

            async def process(self, wav: bytes, ctx) -> AIResult:
                seen_ctxs.append(ctx)
                return self.replies.pop(0)

            async def inspect_screen(self, png: bytes, question: str) -> str:
                return "Mimi thấy màn hình ổn rồi nè!"

        hub = Hub(Paths(tmp_path), ai=SeqAI(), dry_run=True, lock_check=lambda: False, local_app=local)
        msgs: list[dict] = []

        class DummyWS:
            async def send_str(self, s: str) -> None:
                import json as _json

                msgs.append(_json.loads(s))

        await hub.start()
        try:
            await hub.add_client(Client(DummyWS(), hub.new_vad()))
            pcm = _synth_voice(140.0, (560.0, 1500.0), 1.0)
            # Turn 1: ambiguous command -> Mimi asks back
            await hub.handle_utterance(pcm)
            await asyncio.sleep(0.05)
            assert any(m.get("t") == "speak" and "Chrome" in m.get("text", "") for m in msgs)
            # Turn 2: user answers -> recent_turns carries Turn 1 context, tool runs + Mimi speaks
            msgs.clear()
            await hub.handle_utterance(pcm)
            await asyncio.sleep(0.05)
            assert len(seen_ctxs) == 2
            assert seen_ctxs[1].assistant_name == "Mimi"
            assert any(r == "mimi" and "Chrome" in t for r, t in seen_ctxs[1].recent_turns)
            assert any(m.get("t") == "speak" and "Mimi mở Chrome Văn Trường" in m.get("text", "") for m in msgs)
            assert any(a[0] == "launch" and "--profile-directory=Profile 1" in a[1] for a in hub.actions.executed)
        finally:
            await hub.close()

    asyncio.run(run())


def test_mimi_long_term_memory_persists_and_injects(tmp_path: Path) -> None:
    async def run() -> None:
        local = _make_local_app(tmp_path)
        hub1 = Hub(Paths(tmp_path), ai=None, dry_run=True, lock_check=lambda: False, local_app=local)
        await hub1.start()
        try:
            out = await hub1.execute_tool("remember_instruction", {"rule": "Mở YouTube luôn dùng Cốc Cốc"})
            assert out.ok
            out2 = await hub1.execute_tool("open_admin_tool", {"tool": "settings"})
            assert out2.ok and "Cài đặt" in out2.line
            out3 = await hub1.execute_tool("play_youtube", {"query": "lofi chill", "browser": "coccoc"})
            assert out3.ok and "lofi chill" in out3.line
            assert any(a[0] == "launch" and any("youtube.com/watch?v=" in x for x in a[1]) for a in hub1.actions.executed)
            out4 = await hub1.execute_tool("youtube_control", {"action": "fullscreen"})
            assert out4.ok
        finally:
            await hub1.close()

        # Reload fresh Hub -> memory persists on disk and appears in PromptContext
        hub2 = Hub(Paths(tmp_path), ai=None, dry_run=True, lock_check=lambda: False, local_app=local)
        ctx = hub2._context(False, False, True)
        assert any("Cốc Cốc" in m for m in ctx.memories)
        out_list = await hub2.execute_tool("list_memories", {})
        assert out_list.ok and "Cốc Cốc" in (out_list.speak or "")
        out_forget = await hub2.execute_tool("forget_instruction", {"keyword": "Cốc Cốc"})
        assert out_forget.ok
        assert hub2.memory.list() == []

    asyncio.run(run())


def _synth_voice(f0: float, formants: tuple[float, float], seconds: float = 1.6) -> bytes:
    """Synthesize syllabic speech-like PCM with a specific pitch & formant profile."""
    sr = 16000
    t = np.arange(int(sr * seconds)) / sr
    # Syllabic amplitude envelope (~4 Hz syllables with pauses)
    env = np.maximum(0.0, np.sin(2 * np.pi * 3.8 * t)) ** 1.5
    sig = (
        0.55 * np.sin(2 * np.pi * f0 * t)
        + 0.35 * np.sin(2 * np.pi * formants[0] * t)
        + 0.25 * np.sin(2 * np.pi * formants[1] * t)
        + 0.15 * np.sin(2 * np.pi * (f0 * 2) * t)
    ) * env
    return (sig * 9000).astype("<i2").tobytes()


def test_voiceprint_enroll_blocks_music_and_strangers(tmp_path: Path) -> None:
    async def run() -> None:
        local = _make_local_app(tmp_path)
        owner_1 = _synth_voice(125.0, (520.0, 1450.0), 1.6)
        owner_2 = _synth_voice(128.0, (540.0, 1480.0), 1.7)
        owner_3 = _synth_voice(122.0, (510.0, 1430.0), 1.6)
        owner_test = _synth_voice(126.0, (530.0, 1460.0), 1.5)
        stranger_female = _synth_voice(275.0, (920.0, 2650.0), 1.6)
        # Flat continuous white noise / music bed
        rng = np.random.default_rng(42)
        flat_noise = (rng.normal(0, 3000, int(16000 * 2.5))).clip(-32000, 32000).astype("<i2").tobytes()

        hub = Hub(Paths(tmp_path), ai=None, dry_run=True, lock_check=lambda: False, local_app=local)
        await hub.start()
        try:
            await hub.start_voice_enrollment()
            assert hub.voiceprint_info()["enrolling"] is True
            for clip in (owner_1, owner_2, owner_3):
                await hub.handle_utterance(clip)
            info = hub.voiceprint_info()
            assert info["enrolling"] is False
            assert info["enrolled"] is True
            assert info["sample_count"] == 3
            assert info["has_reference_wav"] is True

            # Verify owner passes, stranger & noise blocked locally
            r_owner = hub.voiceprint.verify(owner_test, owner_only=True, strictness="medium")
            assert r_owner.accepted, r_owner.reason
            r_stranger = hub.voiceprint.verify(stranger_female, owner_only=True, strictness="medium")
            assert not r_stranger.accepted, r_stranger.reason
            r_noise = hub.voiceprint.verify(flat_noise, owner_only=True, strictness="medium")
            assert not r_noise.accepted and r_noise.is_music, r_noise.reason

            # PromptContext receives owner_voice_b64 for Layer-2 Gemini verification
            ctx = hub._context(False, False, True)
            assert ctx.owner_voice_b64 is not None and len(ctx.owner_voice_b64) > 1000
        finally:
            await hub.close()

    asyncio.run(run())
