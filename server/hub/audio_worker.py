"""Single-threaded isolated Windows CoreAudio worker process.

Runs as a tiny child process (`python -m hub.audio_worker`) so `comtypes` / `pycaw`
are NEVER imported in the multi-threaded aiohttp/Gemini server process. This eliminates
cross-thread COM Release() access violations (0xc0000005) during CPython cyclic GC.
"""
from __future__ import annotations

import gc
import json
import sys
import warnings

warnings.filterwarnings("ignore", category=UserWarning)

_IGNORED_AUDIO_PROCS = {
    "audiodg",
    "system",
    "idle",
    "svchost",
    "tismartampservice",
    "rtkauduservice64",
    "nahimicservice",
    "dolbydaxapi",
    "shellexperiencehost",
}

_PRETTY_NAMES = {
    "chrome": "Chrome",
    "browser": "Cốc Cốc",
    "msedge": "Edge",
    "spotify": "Spotify",
    "discord": "Discord",
    "vlc": "VLC",
    "firefox": "Firefox",
    "zalo": "Zalo",
}


def _device_friendly_name(obj) -> str:
    if obj is None:
        return "Loa Laptop"
    name = getattr(obj, "FriendlyName", None)
    if name:
        return str(name)[:34]
    try:
        from pycaw.pycaw import AudioUtilities

        dev = AudioUtilities.CreateDevice(obj)
        return str(getattr(dev, "FriendlyName", "") or "Loa Laptop")[:34]
    except Exception:
        return "Loa Laptop"


def _device_id(obj) -> str:
    if obj is None:
        return ""
    did = getattr(obj, "id", None)
    if did:
        return str(did)
    get_id = getattr(obj, "GetId", None)
    if callable(get_id):
        try:
            return str(get_id() or "")
        except Exception:
            return ""
    return ""


def _mic_volume_interface():
    from ctypes import POINTER, cast
    from comtypes import CLSCTX_ALL
    from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume

    dev = AudioUtilities.GetMicrophone()
    if not dev:
        return None
    ep = getattr(dev, "EndpointVolume", None)
    if ep is not None:
        return ep
    raw = getattr(dev, "_dev", dev)
    iface = raw.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
    return cast(iface, POINTER(IAudioEndpointVolume))


def _list_audio_apps() -> list[dict]:
    from pycaw.pycaw import AudioUtilities

    sessions = AudioUtilities.GetAllSessions()
    by_name: dict[str, dict] = {}
    for s in sessions:
        if not s.Process:
            continue
        raw = s.Process.name() or ""
        stem = raw.removesuffix(".exe").removesuffix(".EXE")
        low = stem.lower()
        if not low or low in _IGNORED_AUDIO_PROCS:
            continue
        pretty = _PRETTY_NAMES.get(low, stem[:16])
        vol_if = s.SimpleAudioVolume
        vol = int(round(vol_if.GetMasterVolume() * 100))
        muted = bool(vol_if.GetMute())
        if pretty not in by_name:
            by_name[pretty] = {"name": pretty, "proc": low, "vol": vol, "muted": muted}
    return list(by_name.values())[:6]


def _set_app_volume(name: str, delta, level, toggle_mute: bool) -> str:
    from pycaw.pycaw import AudioUtilities

    target = (name or "").strip().lower()
    if not target:
        return "Thiếu tên ứng dụng âm thanh"
    aliases = {
        "chrome": "chrome",
        "cốc cốc": "browser",
        "coc coc": "browser",
        "browser": "browser",
        "edge": "msedge",
        "spotify": "spotify",
        "discord": "discord",
    }
    needle = aliases.get(target, target)
    matched = False
    last_vol = 0
    last_mute = False
    for s in AudioUtilities.GetAllSessions():
        if not s.Process:
            continue
        stem = (s.Process.name() or "").removesuffix(".exe").removesuffix(".EXE").lower()
        if needle in stem or target in stem:
            vol_if = s.SimpleAudioVolume
            cur = int(round(vol_if.GetMasterVolume() * 100))
            if toggle_mute:
                last_mute = not bool(vol_if.GetMute())
                vol_if.SetMute(int(last_mute), None)
                last_vol = cur
            else:
                nv = int(level) if level is not None else cur + int(delta or 0)
                nv = max(0, min(100, nv))
                vol_if.SetMasterVolume(nv / 100.0, None)
                if nv > 0:
                    vol_if.SetMute(0, None)
                last_vol = nv
            matched = True
    if not matched:
        return f"Không thấy phiên âm thanh của {name}"
    if toggle_mute:
        return f"{'Tắt tiếng' if last_mute else 'Bật tiếng'} {name}"
    return f"{name}: {last_vol}%"


def _get_pc_mic_muted() -> bool:
    vol = _mic_volume_interface()
    if vol is None:
        return False
    return bool(vol.GetMute())


def _toggle_pc_mic_mute(mute) -> list:
    vol = _mic_volume_interface()
    if vol is None:
        return [False, "Không tìm thấy micro mặc định trên laptop"]
    cur = bool(vol.GetMute())
    nxt = (not cur) if mute is None else bool(mute)
    vol.SetMute(int(nxt), None)
    return [nxt, ("Đã tắt micro laptop" if nxt else "Đã bật micro laptop")]


def _get_default_output_name() -> str:
    from pycaw.pycaw import AudioUtilities

    return _device_friendly_name(AudioUtilities.GetSpeakers())


def _pick_next_output() -> dict:
    from pycaw.pycaw import AudioUtilities, DEVICE_STATE, EDataFlow

    all_devs = AudioUtilities.GetAllDevices(EDataFlow.eRender.value, DEVICE_STATE.ACTIVE.value)
    active = [d for d in all_devs if _device_id(d)]
    if len(active) < 2:
        label = _device_friendly_name(active[0]) if active else "Loa"
        return {"dev_id": None, "label": f"Chỉ có 1 thiết bị phát: {label}"}
    cur_id = _device_id(AudioUtilities.GetSpeakers())
    idx = next((i for i, d in enumerate(active) if _device_id(d) == cur_id), -1)
    nxt = active[(idx + 1) % len(active)]
    return {"dev_id": _device_id(nxt), "label": _device_friendly_name(nxt)[:32]}


def _handle(req: dict) -> dict:
    cmd = req.get("cmd")
    if cmd == "snapshot":
        include_apps = bool(req.get("include_apps", True))
        try:
            mic_muted = _get_pc_mic_muted()
        except Exception:
            mic_muted = False
        try:
            output = _get_default_output_name()
        except Exception:
            output = "Loa Laptop"
        apps: list[dict] = []
        if include_apps:
            try:
                apps = _list_audio_apps()
            except Exception:
                apps = []
        return {"ok": True, "result": {"pc_mic_muted": mic_muted, "output_device": output, "audio_apps": apps}}
    if cmd == "list_audio_apps":
        return {"ok": True, "result": _list_audio_apps()}
    if cmd == "set_app_volume":
        res = _set_app_volume(req.get("name", ""), req.get("delta"), req.get("level"), bool(req.get("toggle_mute", False)))
        return {"ok": True, "result": res}
    if cmd == "get_pc_mic_muted":
        return {"ok": True, "result": _get_pc_mic_muted()}
    if cmd == "toggle_pc_mic_mute":
        return {"ok": True, "result": _toggle_pc_mic_mute(req.get("mute"))}
    if cmd == "get_default_output_name":
        return {"ok": True, "result": _get_default_output_name()}
    if cmd == "pick_next_output":
        return {"ok": True, "result": _pick_next_output()}
    return {"ok": False, "error": f"unknown cmd: {cmd}"}


def main() -> None:
    if sys.platform == "win32":
        import comtypes

        comtypes.CoInitialize()
    sys.stdin.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]

    count = 0
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
            resp = _handle(req)
        except Exception as e:
            resp = {"ok": False, "error": str(e)}
        sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
        sys.stdout.flush()
        count += 1
        if count % 25 == 0:
            gc.collect()


if __name__ == "__main__":
    main()
