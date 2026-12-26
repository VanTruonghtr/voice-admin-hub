"""Windows CoreAudio IPC client (zero comtypes/pycaw imports in the main server process)."""
from __future__ import annotations

import atexit
import json
import logging
import subprocess
import sys
import threading
from typing import Any, TypeVar

log = logging.getLogger("hub.audio_win")

T = TypeVar("T")

_LOCK = threading.Lock()
_PROC: subprocess.Popen[str] | None = None


def _kill_worker() -> None:
    global _PROC
    proc = _PROC
    _PROC = None
    if proc is None:
        return
    try:
        if proc.stdin:
            proc.stdin.close()
    except Exception:
        pass
    try:
        proc.terminate()
        proc.wait(timeout=1.5)
    except Exception:
        try:
            proc.kill()
        except Exception:
            pass


atexit.register(_kill_worker)


def _ensure_worker() -> subprocess.Popen[str]:
    global _PROC
    if _PROC is not None and _PROC.poll() is None:
        return _PROC
    _kill_worker()
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    _PROC = subprocess.Popen(
        [sys.executable, "-m", "hub.audio_worker"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
        encoding="utf-8",
        bufsize=1,
        creationflags=flags,
    )
    return _PROC


def _rpc(payload: dict[str, Any], default: T) -> T:
    if sys.platform != "win32":
        return default
    with _LOCK:
        for attempt in range(2):
            try:
                proc = _ensure_worker()
                assert proc.stdin is not None and proc.stdout is not None
                proc.stdin.write(json.dumps(payload, ensure_ascii=False) + "\n")
                proc.stdin.flush()
                line = proc.stdout.readline()
                if not line:
                    raise EOFError("audio_worker closed stdout")
                resp = json.loads(line)
                if resp.get("ok"):
                    return resp["result"]
                log.debug("audio_worker error: %s", resp.get("error"))
                return default
            except Exception as e:
                log.warning("audio_worker ipc failed (attempt %d): %s", attempt + 1, e)
                _kill_worker()
        return default


def get_audio_snapshot(include_apps: bool = True, dry_run: bool = False) -> dict[str, Any]:
    default = {"pc_mic_muted": False, "output_device": "Loa Laptop", "audio_apps": []}
    if dry_run or sys.platform != "win32":
        return default
    res = _rpc({"cmd": "snapshot", "include_apps": include_apps}, default)
    if not isinstance(res, dict):
        return default
    return {
        "pc_mic_muted": bool(res.get("pc_mic_muted", False)),
        "output_device": str(res.get("output_device", "Loa Laptop") or "Loa Laptop"),
        "audio_apps": list(res.get("audio_apps") or []),
    }


def list_audio_apps(dry_run: bool = False) -> list[dict]:
    if dry_run or sys.platform != "win32":
        return []
    return _rpc({"cmd": "list_audio_apps"}, [])


def set_app_volume(
    name: str,
    *,
    delta: int | None = None,
    level: int | None = None,
    toggle_mute: bool = False,
    dry_run: bool = False,
) -> str:
    target = (name or "").strip()
    if not target:
        return "Thiếu tên ứng dụng âm thanh"
    if dry_run or sys.platform != "win32":
        return f"Âm lượng {name} (dry-run)"
    return _rpc(
        {"cmd": "set_app_volume", "name": target, "delta": delta, "level": level, "toggle_mute": toggle_mute},
        f"Lỗi chỉnh âm lượng {name}",
    )


def get_pc_mic_muted(dry_run: bool = False) -> bool:
    if dry_run or sys.platform != "win32":
        return False
    return bool(_rpc({"cmd": "get_pc_mic_muted"}, False))


def toggle_pc_mic_mute(mute: bool | None = None, dry_run: bool = False) -> tuple[bool, str]:
    if dry_run or sys.platform != "win32":
        val = True if mute is None else bool(mute)
        return val, ("Đã tắt micro laptop" if val else "Đã bật micro laptop")
    res = _rpc({"cmd": "toggle_pc_mic_mute", "mute": mute}, [False, "Không chỉnh được micro laptop"])
    if isinstance(res, list) and len(res) == 2:
        return bool(res[0]), str(res[1])
    return False, "Không chỉnh được micro laptop"


def get_default_output_name(dry_run: bool = False) -> str:
    if dry_run or sys.platform != "win32":
        return "Loa Laptop"
    return str(_rpc({"cmd": "get_default_output_name"}, "Loa Laptop") or "Loa Laptop")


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
    picked = _rpc({"cmd": "pick_next_output"}, {"dev_id": None, "label": "Không đổi được thiết bị phát"})
    dev_id = picked.get("dev_id") if isinstance(picked, dict) else None
    label = str(picked.get("label", "Không đổi được thiết bị phát")) if isinstance(picked, dict) else "Không đổi được thiết bị phát"
    if not dev_id:
        return label
    escaped = str(dev_id).replace("'", "''")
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
