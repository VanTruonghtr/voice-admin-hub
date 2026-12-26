"""Windows CoreAudio helpers: per-app volume (#5), output device switch (#6), global mic mute (#7)."""
from __future__ import annotations

import logging
import subprocess
import sys

log = logging.getLogger("hub.audio_win")


def _com_init():
    if sys.platform != "win32":
        return None
    import comtypes

    comtypes.CoInitialize()
    return comtypes


def list_audio_apps(dry_run: bool = False) -> list[dict]:
    """Return up to 6 active per-app audio sessions: [{'name','vol','muted'}]."""
    if dry_run or sys.platform != "win32":
        return []
    com = None
    try:
        com = _com_init()
        from pycaw.pycaw import AudioUtilities

        sessions = AudioUtilities.GetAllSessions()
        by_name: dict[str, dict] = {}
        for s in sessions:
            if not s.Process:
                continue
            raw = s.Process.name() or ""
            stem = raw.removesuffix(".exe").removesuffix(".EXE")
            if not stem or stem.lower() in ("audiodg", "system", "idle"):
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
            }.get(stem.lower(), stem[:16])
            vol_if = s.SimpleAudioVolume
            vol = int(round(vol_if.GetMasterVolume() * 100))
            muted = bool(vol_if.GetMute())
            if pretty not in by_name:
                by_name[pretty] = {"name": pretty, "proc": stem.lower(), "vol": vol, "muted": muted}
        return list(by_name.values())[:6]
    except Exception as e:
        log.debug("list_audio_apps failed: %s", e)
        return []
    finally:
        if com is not None:
            try:
                com.CoUninitialize()
            except Exception:
                pass


def set_app_volume(
    name: str,
    *,
    delta: int | None = None,
    level: int | None = None,
    toggle_mute: bool = False,
    dry_run: bool = False,
) -> str:
    """Adjust volume or mute for a specific running app."""
    target = (name or "").strip().lower()
    if not target:
        return "Thiếu tên ứng dụng âm thanh"
    if dry_run or sys.platform != "win32":
        return f"Âm lượng {name} (dry-run)"
    com = None
    try:
        com = _com_init()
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
    except Exception as e:
        log.warning("set_app_volume failed: %s", e)
        return f"Lỗi chỉnh âm lượng {name}"
    finally:
        if com is not None:
            try:
                com.CoUninitialize()
            except Exception:
                pass


def get_pc_mic_muted(dry_run: bool = False) -> bool:
    if dry_run or sys.platform != "win32":
        return False
    com = None
    try:
        com = _com_init()
        from ctypes import POINTER, cast
        from comtypes import CLSCTX_ALL
        from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume

        dev = AudioUtilities.GetMicrophone()
        if not dev:
            return False
        iface = dev.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
        vol = cast(iface, POINTER(IAudioEndpointVolume))
        return bool(vol.GetMute())
    except Exception:
        return False
    finally:
        if com is not None:
            try:
                com.CoUninitialize()
            except Exception:
                pass


def toggle_pc_mic_mute(mute: bool | None = None, dry_run: bool = False) -> tuple[bool, str]:
    if dry_run or sys.platform != "win32":
        val = True if mute is None else bool(mute)
        return val, ("Đã tắt micro laptop" if val else "Đã bật micro laptop")
    com = None
    try:
        com = _com_init()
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
    except Exception as e:
        log.warning("toggle_pc_mic_mute failed: %s", e)
        return False, "Không chỉnh được micro laptop"
    finally:
        if com is not None:
            try:
                com.CoUninitialize()
            except Exception:
                pass


def get_default_output_name(dry_run: bool = False) -> str:
    if dry_run or sys.platform != "win32":
        return "Loa Laptop"
    com = None
    try:
        com = _com_init()
        from pycaw.pycaw import AudioUtilities

        sp = AudioUtilities.GetSpeakers()
        if not sp:
            return "Loa Laptop"
        dev = AudioUtilities.CreateDevice(sp)
        name = getattr(dev, "FriendlyName", "") or "Loa Laptop"
        return name[:34]
    except Exception:
        return "Loa Laptop"
    finally:
        if com is not None:
            try:
                com.CoUninitialize()
            except Exception:
                pass


def cycle_output_device(dry_run: bool = False) -> str:
    """Cycle Windows default playback device across active speakers/headphones via IPolicyConfig."""
    if dry_run or sys.platform != "win32":
        return "Đã đổi thiết bị phát âm thanh"
    # Use Win32 PolicyConfig COM via inline C# in PowerShell (zero external binaries, works reliably on Win11)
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
    com = None
    try:
        com = _com_init()
        from pycaw.pycaw import AudioUtilities, EDataFlow, DEVICE_STATE

        all_devs = AudioUtilities.GetAllDevices(EDataFlow.eRender.value, DEVICE_STATE.ACTIVE.value)
        active = [d for d in all_devs if getattr(d, "id", None)]
        if len(active) < 2:
            return f"Chỉ có 1 thiết bị phát: {active[0].FriendlyName if active else 'Loa'}"
        cur_sp = AudioUtilities.GetSpeakers()
        cur_id = cur_sp.GetId() if cur_sp else ""
        idx = next((i for i, d in enumerate(active) if d.id == cur_id), -1)
        nxt = active[(idx + 1) % len(active)]
        escaped = nxt.id.replace("'", "''")
        res = subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps + f"\n[AudioSwitcher]::SetDefault('{escaped}')"],
            capture_output=True,
            timeout=8,
            check=False,
        )
        if res.returncode != 0:
            subprocess.Popen(["cmd", "/c", "start", "ms-settings:sound"], close_fds=True)
            return "Đã mở cài đặt âm thanh để chọn loa"
        return f"Đã chuyển sang: {nxt.FriendlyName[:32]}"
    except Exception as e:
        log.warning("cycle_output_device failed: %s", e)
        return "Không đổi được thiết bị phát"
    finally:
        if com is not None:
            try:
                com.CoUninitialize()
            except Exception:
                pass
