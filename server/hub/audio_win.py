"""Windows CoreAudio helpers isolated on ONE dedicated COM worker thread (prevents 0xc0000005 segfaults)."""
from __future__ import annotations

import logging
import subprocess
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from typing import Callable, TypeVar

log = logging.getLogger("hub.audio_win")

T = TypeVar("T")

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

_COM_READY = threading.local()
_COM_EXEC = ThreadPoolExecutor(max_workers=1, thread_name_prefix="vah-com")


def _run_on_com(fn: Callable[[], T], default: T) -> T:
    """Run all pycaw/comtypes calls on a single persistent COM-initialized thread."""
    if sys.platform != "win32":
        return default

    def _wrapped() -> T:
        if not getattr(_COM_READY, "init", False):
            import comtypes

            comtypes.CoInitialize()
            _COM_READY.init = True
        return fn()

    try:
        return _COM_EXEC.submit(_wrapped).result(timeout=5.0)
    except Exception as e:
        log.debug("COM call failed: %s", e)
        return default


def list_audio_apps(dry_run: bool = False) -> list[dict]:
    if dry_run or sys.platform != "win32":
        return []

    def _impl() -> list[dict]:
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
            pretty = {
                "chrome": "Chrome",
                "browser": "Cốc Cốc",
                "msedge": "Edge",
                "spotify": "Spotify",
                "discord": "Discord",
                "vlc": "VLC",
                "firefox": "Firefox",
                "zalo": "Zalo",
            }.get(low, stem[:16])
            vol_if = s.SimpleAudioVolume
            vol = int(round(vol_if.GetMasterVolume() * 100))
            muted = bool(vol_if.GetMute())
            if pretty not in by_name:
                by_name[pretty] = {"name": pretty, "proc": low, "vol": vol, "muted": muted}
        return list(by_name.values())[:6]

    return _run_on_com(_impl, [])


def set_app_volume(
    name: str,
    *,
    delta: int | None = None,
    level: int | None = None,
    toggle_mute: bool = False,
    dry_run: bool = False,
) -> str:
    target = (name or "").strip().lower()
    if not target:
        return "Thiếu tên ứng dụng âm thanh"
    if dry_run or sys.platform != "win32":
        return f"Âm lượng {name} (dry-run)"

    def _impl() -> str:
        from pycaw.pycaw import AudioUtilities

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

    return _run_on_com(_impl, f"Lỗi chỉnh âm lượng {name}")


def get_pc_mic_muted(dry_run: bool = False) -> bool:
    if dry_run or sys.platform != "win32":
        return False

    def _impl() -> bool:
        from ctypes import POINTER, cast
        from comtypes import CLSCTX_ALL
        from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume

        dev = AudioUtilities.GetMicrophone()
        if not dev:
            return False
        iface = dev.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
        vol = cast(iface, POINTER(IAudioEndpointVolume))
        return bool(vol.GetMute())

    return _run_on_com(_impl, False)


def toggle_pc_mic_mute(mute: bool | None = None, dry_run: bool = False) -> tuple[bool, str]:
    if dry_run or sys.platform != "win32":
        val = True if mute is None else bool(mute)
        return val, ("Đã tắt micro laptop" if val else "Đã bật micro laptop")

    def _impl() -> tuple[bool, str]:
        from ctypes import POINTER, cast
        from comtypes import CLSCTX_ALL
        from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume

        dev = AudioUtilities.GetMicrophone()
        if not dev:
            return False, "Không tìm thấy micro mặc định trên laptop"
        iface = dev.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
        vol = cast(iface, POINTER(IAudioEndpointVolume))
        cur = bool(vol.GetMute())
        nxt = (not cur) if mute is None else bool(mute)
        vol.SetMute(int(nxt), None)
        return nxt, ("Đã tắt micro laptop" if nxt else "Đã bật micro laptop")

    return _run_on_com(_impl, (False, "Không chỉnh được micro laptop"))


def get_default_output_name(dry_run: bool = False) -> str:
    if dry_run or sys.platform != "win32":
        return "Loa Laptop"

    def _impl() -> str:
        from pycaw.pycaw import AudioUtilities

        sp = AudioUtilities.GetSpeakers()
        if not sp:
            return "Loa Laptop"
        dev = AudioUtilities.CreateDevice(sp)
        name = getattr(dev, "FriendlyName", "") or "Loa Laptop"
        return name[:34]

    return _run_on_com(_impl, "Loa Laptop")


def cycle_output_device(dry_run: bool = False) -> str:
    if dry_run or sys.platform != "win32":
        return "Đã đổi thiết bị phát âm thanh"
    ps = r"""
Add-Type -TypeDefinition @"
using System;
using System.Runtime.InteropServices;
[Guid("f8679f50-850a-41cf-9c72-430f290290c8"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
interface IPolicyConfig {
    int GetMixFormat(string a, out IntPtr b);
    int GetDeviceFormat(string a, int b, out IntPtr c);
    int ResetDeviceFormat(string a);
    int SetDeviceFormat(string a, IntPtr b, IntPtr c);
    int GetProcessingPeriod(string a, int b, out long c, out long d);
    int SetProcessingPeriod(string a, long b);
    int GetShareMode(string a, out IntPtr b);
    int SetShareMode(string a, IntPtr b);
    int GetPropertyValue(string a, IntPtr b, out IntPtr c);
    int SetPropertyValue(string a, IntPtr b, IntPtr c);
    int SetDefaultEndpoint([MarshalAs(UnmanagedType.LPWStr)] string wszDeviceId, int role);
    int SetEndpointVisibility(string a, int b);
}
[ComImport, Guid("870af99c-171d-4f9e-af0d-e63df40c2bc9")]
class PolicyConfigClient {}
public static class AudioSwitcher {
    public static void SetDefault(string id) {
        var p = (IPolicyConfig)(new PolicyConfigClient());
        p.SetDefaultEndpoint(id, 0);
        p.SetDefaultEndpoint(id, 1);
        p.SetDefaultEndpoint(id, 2);
    }
}
"@
"""

    def _pick_next() -> tuple[str | None, str]:
        from pycaw.pycaw import AudioUtilities, DEVICE_STATE, EDataFlow

        all_devs = AudioUtilities.GetAllDevices(EDataFlow.eRender.value, DEVICE_STATE.ACTIVE.value)
        active = [d for d in all_devs if getattr(d, "id", None)]
        if len(active) < 2:
            return None, f"Chỉ có 1 thiết bị phát: {active[0].FriendlyName if active else 'Loa'}"
        cur_sp = AudioUtilities.GetSpeakers()
        cur_id = cur_sp.GetId() if cur_sp else ""
        idx = next((i for i, d in enumerate(active) if d.id == cur_id), -1)
        nxt = active[(idx + 1) % len(active)]
        return nxt.id, nxt.FriendlyName[:32]

    dev_id, label = _run_on_com(_pick_next, (None, "Không đổi được thiết bị phát"))
    if not dev_id:
        return label
    escaped = dev_id.replace("'", "''")
    res = subprocess.run(
        ["powershell", "-NoProfile", "-Command", ps + f"\n[AudioSwitcher]::SetDefault('{escaped}')"],
        capture_output=True,
        timeout=8,
        check=False,
    )
    if res.returncode != 0:
        subprocess.Popen(["cmd", "/c", "start", "ms-settings:sound"], close_fds=True)
        return "Đã mở cài đặt âm thanh để chọn loa"
    return f"Đã chuyển sang: {label}"
