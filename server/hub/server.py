"""HTTP, WebSocket, UDP discovery, and localhost-only admin dashboard (aiohttp)."""
from __future__ import annotations

import logging
import socket
from pathlib import Path

from aiohttp import WSMsgType, web

from .ai import GeminiProvider
from .config import Paths, default_root, is_dry_run, load_api_key, load_settings
from .core import Client, Hub
from .discovery import DiscoveryService
from .tts import VOICE_PRESETS, configure_tts, synthesize_mimi

log = logging.getLogger("hub.server")

HUB_KEY = web.AppKey("hub", Hub)
DISC_KEY = web.AppKey("discovery", DiscoveryService)
DASHBOARD_FILE = Path(__file__).with_name("dashboard.html")


def lan_ips() -> list[str]:
    ips: list[str] = []
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        if ip and not ip.startswith("127."):
            ips.append(ip)
    except OSError:
        pass
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ip = str(info[4][0])
            if ip and not ip.startswith("127.") and ip not in ips:
                ips.append(ip)
    except OSError:
        pass
    return ips or ["127.0.0.1"]


def _is_loopback(request: web.Request) -> bool:
    remote = (request.remote or "").strip()
    return remote in ("127.0.0.1", "::1", "localhost")


def create_app(hub: Hub, *, enable_discovery: bool = True) -> web.Application:
    app = web.Application()
    app[HUB_KEY] = hub

    async def handle_health(_request: web.Request) -> web.Response:
        return web.json_response(
            {
                "ok": True,
                "name": hub.host,
                "direct": bool(hub.settings.get("direct_connect", True)),
                "ai": hub.ai is not None,
                "ips": lan_ips(),
            }
        )

    async def handle_pair(request: web.Request) -> web.Response:
        try:
            body = await request.json()
        except Exception:
            return web.json_response({"error": "Invalid JSON"}, status=400)
        pin = str(body.get("pin", "")).strip()
        device = str(body.get("device", "")).strip()
        token = hub.pairing.pair(pin, device)
        if not token:
            resp: dict[str, object] = {"error": "Invalid PIN or locked out"}
            if hub.pairing.retry_after > 0:
                resp["retry_after"] = hub.pairing.retry_after
            return web.json_response(resp, status=403)
        return web.json_response({"token": token})

    async def handle_ws(request: web.Request) -> web.StreamResponse:
        direct = bool(hub.settings.get("direct_connect", True))
        token = request.query.get("token", "").strip()
        if not direct and not hub.pairing.verify(token):
            return web.Response(status=403, text="Forbidden")
        ws = web.WebSocketResponse(heartbeat=20, max_msg_size=1024 * 1024)
        await ws.prepare(request)
        client = Client(ws, hub.new_vad())
        await hub.add_client(client)
        log.info("ws connected from %s (direct=%s)", request.remote, direct)
        try:
            async for msg in ws:
                if msg.type == WSMsgType.BINARY:
                    await hub.on_audio(client, msg.data)
                elif msg.type == WSMsgType.TEXT:
                    await hub.on_message(client, msg.data)
                elif msg.type == WSMsgType.ERROR:
                    log.warning("ws error: %s", ws.exception())
        finally:
            hub.remove_client(client)
            log.info("ws disconnected from %s", request.remote)
        return ws

    # --- Loopback-only admin dashboard APIs (127.0.0.1 only) ---
    async def handle_dashboard(request: web.Request) -> web.StreamResponse:
        if not _is_loopback(request):
            return web.Response(status=403, text="Localhost only")
        if not DASHBOARD_FILE.exists():
            return web.Response(status=404, text="Dashboard missing")
        return web.FileResponse(DASHBOARD_FILE)

    async def handle_status_api(request: web.Request) -> web.Response:
        if not _is_loopback(request):
            return web.Response(status=403, text="Localhost only")
        devices = [{"device": c.device or "Android", "mic": c.mic} for c in hub.clients]
        return web.json_response(
            {
                "host": hub.host,
                "ips": lan_ips(),
                "port": int(hub.settings.get("port", 8765)),
                "direct_connect": bool(hub.settings.get("direct_connect", True)),
                "pin": hub.pairing.pin,
                "ai": hub.ai is not None,
                "locked": hub.locked,
                "status": hub.status,
                "metrics": hub.metrics,
                "devices": devices,
                "settings": hub.settings,
                "voices": VOICE_PRESETS,
                "memories": hub.memory.list(),
                "voiceprint": hub.voiceprint_info(),
                "tiles": hub.tiles.tiles,
                "reminders": hub.timers.reminders_public(),
                "history": list(hub.history),
            }
        )

    async def handle_update_settings(request: web.Request) -> web.Response:
        if not _is_loopback(request):
            return web.Response(status=403, text="Localhost only")
        try:
            patch = await request.json()
        except Exception:
            return web.json_response({"error": "Invalid JSON"}, status=400)
        updated = await hub.update_settings(patch)
        return web.json_response({"ok": True, "settings": updated})

    async def handle_save_tiles(request: web.Request) -> web.Response:
        if not _is_loopback(request):
            return web.Response(status=403, text="Localhost only")
        try:
            body = await request.json()
            tiles = body.get("tiles") if isinstance(body, dict) else body
            if not isinstance(tiles, list):
                raise ValueError("tiles must be a list")
        except Exception as e:
            return web.json_response({"error": str(e)}, status=400)
        hub.tiles.save_all(tiles)
        await hub.broadcast(hub.config_message())
        return web.json_response({"ok": True, "tiles": hub.tiles.tiles})

    async def handle_test_voice(request: web.Request) -> web.Response:
        if not _is_loopback(request):
            return web.Response(status=403, text="Localhost only")
        try:
            body = await request.json()
        except Exception:
            body = {}
        voice = str(body.get("voice") or hub.settings.get("tts_voice") or "vi-vn-assistant-8")
        sample = str(body.get("text") or "Dạ, Mimi nghe nè anh ơi! Giọng này anh thấy có tự nhiên và dễ thương không ạ?")
        audio_b64 = await synthesize_mimi(sample, voice=voice)
        if audio_b64:
            await hub.broadcast({"t": "speak", "text": sample, "audio_b64": audio_b64, "mime": "audio/mpeg"})
        return web.json_response({"ok": bool(audio_b64), "voice": voice, "audio_b64": audio_b64, "mime": "audio/mpeg"})

    async def handle_memory(request: web.Request) -> web.Response:
        if not _is_loopback(request):
            return web.Response(status=403, text="Localhost only")
        try:
            body = await request.json()
        except Exception:
            return web.json_response({"error": "Invalid JSON"}, status=400)
        action = str(body.get("action", "add"))
        if action == "delete":
            ok = hub.memory.remove_by_id(str(body.get("id", "")))
            return web.json_response({"ok": ok, "memories": hub.memory.list()})
        try:
            item = hub.memory.add(str(body.get("rule", "")))
            return web.json_response({"ok": True, "item": item, "memories": hub.memory.list()})
        except ValueError as e:
            return web.json_response({"ok": False, "error": str(e)}, status=400)

    async def handle_voiceprint(request: web.Request) -> web.Response:
        if not _is_loopback(request):
            return web.Response(status=403, text="Localhost only")
        try:
            body = await request.json()
        except Exception:
            body = {}
        action = str(body.get("action", "start"))
        if action == "start":
            info = await hub.start_voice_enrollment()
        elif action == "cancel":
            info = await hub.cancel_voice_enrollment()
        elif action == "clear":
            info = await hub.clear_voiceprint()
        else:
            return web.json_response({"ok": False, "error": "Unknown action"}, status=400)
        return web.json_response({"ok": True, "voiceprint": info})

    async def on_startup(app_inst: web.Application) -> None:
        await hub.start()
        if enable_discovery:
            disc = DiscoveryService(
                discovery_port=int(hub.settings.get("discovery_port", 8766)),
                http_port=int(hub.settings.get("port", 8765)),
                host=hub.host,
                ip_fn=lan_ips,
            )
            app_inst[DISC_KEY] = disc
            await disc.start()

    async def on_cleanup(app_inst: web.Application) -> None:
        if DISC_KEY in app_inst:
            await app_inst[DISC_KEY].close()
        await hub.close()

    app.router.add_get("/", handle_dashboard)
    app.router.add_get("/health", handle_health)
    app.router.add_post("/pair", handle_pair)
    app.router.add_get("/ws", handle_ws)
    app.router.add_get("/api/status", handle_status_api)
    app.router.add_post("/api/settings", handle_update_settings)
    app.router.add_post("/api/test_voice", handle_test_voice)
    app.router.add_post("/api/memory", handle_memory)
    app.router.add_post("/api/voiceprint", handle_voiceprint)
    app.router.add_post("/api/tiles", handle_save_tiles)
    app.on_startup.append(on_startup)
    app.on_cleanup.append(on_cleanup)
    return app


def setup_logging(paths: Paths) -> None:
    paths.logs.mkdir(parents=True, exist_ok=True)
    fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s")
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    if not root.handlers:
        sh = logging.StreamHandler()
        sh.setFormatter(fmt)
        root.addHandler(sh)
        fh = logging.FileHandler(paths.logs / "hub.log", encoding="utf-8")
        fh.setFormatter(fmt)
        root.addHandler(fh)


def print_banner(port: int, discovery_port: int, direct: bool, pin: str, dry_run: bool, ai_enabled: bool) -> None:
    ips = lan_ips()
    print("=" * 60)
    print("  Voice Admin Hub - Laptop Server")
    print("=" * 60)
    print(f"  Quan tri  : http://127.0.0.1:{port}/")
    for ip in ips:
        print(f"  LAN IP    : {ip}:{port}")
    print(f"  Ket noi   : {'TRUC TIEP (tu tim qua Wi-Fi, khong can PIN)' if direct else f'Can PIN ({pin})'}")
    print(f"  Auto-find : UDP port {discovery_port}")
    print(f"  AI Voice  : {'BAT (Gemini)' if ai_enabled else 'TAT (thieu GEMINI_API_KEY)'}")
    if dry_run:
        print("  Che do    : DRY RUN")
    print("=" * 60)


def main() -> None:
    paths = Paths(default_root())
    setup_logging(paths)
    settings = load_settings(paths)
    dry_run = is_dry_run()
    port = int(settings.get("port", 8765))
    disc_port = int(settings.get("discovery_port", 8766))
    direct = bool(settings.get("direct_connect", True))

    api_key = load_api_key(paths)
    configure_tts(
        api_key=api_key,
        model=str(settings.get("tts_model", "gemini-3.8-flash-tts")),
        voice=str(settings.get("tts_voice", "vi-vn-assistant-8")),
    )
    ai = None
    if api_key:
        try:
            ai = GeminiProvider(
                api_key=api_key,
                model=str(settings.get("model", "gemini-helium")),
                timeout_s=float(settings.get("ai_timeout_seconds", 30)),
            )
        except Exception as e:
            log.error("Failed to initialize GeminiProvider: %s", e)

    hub = Hub(paths, ai=ai, dry_run=dry_run)
    print_banner(port, disc_port, direct, hub.pairing.pin, dry_run, ai is not None)
    app = create_app(hub, enable_discovery=True)
    web.run_app(app, host="0.0.0.0", port=port, print=None)
