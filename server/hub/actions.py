"""Windows 11 Admin actions for all 14 approved features. Honors dry-run everywhere."""
from __future__ import annotations

import ctypes
import json
import logging
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.request
from datetime import datetime
from pathlib import Path
from urllib.parse import quote_plus, urlparse

from . import audio_win
from .tiles import resolve_profile
from .util import fold

log = logging.getLogger("hub.actions")

if sys.platform == "win32":
    from ctypes import wintypes

    _u32 = ctypes.WinDLL("user32", use_last_error=True)
    _k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _u32.GetForegroundWindow.argtypes = []
    _u32.GetForegroundWindow.restype = wintypes.HWND
    _u32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
    _u32.GetWindowLongW.restype = ctypes.c_long
    _u32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.UINT]
    _u32.SetWindowPos.restype = wintypes.BOOL
    _u32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
    _u32.GetWindowTextLengthW.restype = ctypes.c_int
    _u32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    _u32.GetWindowTextW.restype = ctypes.c_int
    _u32.IsWindowVisible.argtypes = [wintypes.HWND]
    _u32.IsWindowVisible.restype = wintypes.BOOL
    _u32.SetForegroundWindow.argtypes = [wintypes.HWND]
    _u32.SetForegroundWindow.restype = wintypes.BOOL
    _u32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
    _u32.ShowWindow.restype = wintypes.BOOL
    _u32.IsIconic.argtypes = [wintypes.HWND]
    _u32.IsIconic.restype = wintypes.BOOL
    _u32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    _u32.GetWindowThreadProcessId.restype = wintypes.DWORD
    _WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    _u32.EnumWindows.argtypes = [_WNDENUMPROC, wintypes.LPARAM]
    _u32.EnumWindows.restype = wintypes.BOOL
    _u32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    _u32.PostMessageW.restype = wintypes.BOOL
    _u32.keybd_event.argtypes = [wintypes.BYTE, wintypes.BYTE, wintypes.DWORD, ctypes.c_size_t]
    _u32.keybd_event.restype = None
    _k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    _k32.OpenProcess.restype = wintypes.HANDLE
    _k32.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
    _k32.QueryFullProcessImageNameW.restype = wintypes.BOOL
    _k32.CloseHandle.argtypes = [wintypes.HANDLE]
    _k32.CloseHandle.restype = wintypes.BOOL
    _k32.SetThreadExecutionState.argtypes = [wintypes.DWORD]
    _k32.SetThreadExecutionState.restype = wintypes.DWORD
else:
    _u32 = _k32 = None


class ActionError(Exception):
    pass


BROWSER_NAMES = {"chrome": "Chrome", "coccoc": "Cốc Cốc"}

VK = {
    "volume_up": 0xAF,
    "volume_down": 0xAE,
    "mute": 0xAD,
    "next": 0xB0,
    "prev": 0xB1,
    "play_pause": 0xB3,
}

KEY_MAP = {
    "ctrl": 0x11,
    "control": 0x11,
    "alt": 0x12,
    "shift": 0x10,
    "win": 0x5B,
    "meta": 0x5B,
    "tab": 0x09,
    "enter": 0x0D,
    "return": 0x0D,
    "esc": 0x1B,
    "escape": 0x1B,
    "space": 0x20,
    "backspace": 0x08,
    "delete": 0x2E,
    "del": 0x2E,
    "up": 0x26,
    "down": 0x28,
    "left": 0x25,
    "right": 0x27,
    "home": 0x24,
    "end": 0x23,
    "pgup": 0x21,
    "pgdn": 0x22,
    "f1": 0x70,
    "f2": 0x71,
    "f3": 0x72,
    "f4": 0x73,
    "f5": 0x74,
    "f6": 0x75,
    "f7": 0x76,
    "f8": 0x77,
    "f9": 0x78,
    "f10": 0x79,
    "f11": 0x7A,
    "f12": 0x7B,
}

ALLOWED_TOOLS = {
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
    "set_app_volume",
    "cycle_audio_output",
    "toggle_pc_mic",
    "media_seek",
    "restart_explorer",
    "toggle_awake",
    "set_brightness",
    "monitor_off",
    "system_power",
    "system_control",
    "system_status",
    "open_admin_tool",
    "close_app",
}

PROTECTED_PROCESSES = {
    "explorer",
    "dwm",
    "csrss",
    "winlogon",
    "lsass",
    "svchost",
    "services",
    "smss",
    "system",
    "shellexperiencehost",
    "startmenuexperiencehost",
    "searchhost",
    "textinputhost",
    "taskmgr",
    "applicationframehost",
    "python",
    "pythonw",
    "audiodg",
    "conhost",
    "runtimebroker",
    "sihost",
    "ctfmon",
    "fontdrvhost",
    "searchindexer",
    "msmpeng",
    "securityhealthservice",
}

_last_net: tuple[float, int] | None = None
_gpu_available: bool | None = None


def normalize_url(url: str) -> str:
    url = (url or "").strip()
    if not url:
        raise ActionError("Thiếu địa chỉ web")
    low = url.lower()
    if low.startswith("ms-settings:"):
        page = url[len("ms-settings:"):]
        if all(c.isalnum() or c in "-_/" for c in page):
            return "ms-settings:" + page
        raise ActionError("Địa chỉ Cài đặt Windows không hợp lệ")
    if "://" not in url:
        url = "https://" + url
    p = urlparse(url)
    if p.scheme not in ("http", "https") or not p.netloc:
        raise ActionError("Chỉ mở được địa chỉ http/https")
    return url


def _env(name: str) -> str:
    return os.environ.get(name, "")


def browser_exe_candidates(browser: str) -> list[Path]:
    la, pf, pf86 = _env("LOCALAPPDATA"), _env("ProgramFiles"), _env("ProgramFiles(x86)")
    if browser == "chrome":
        rel = Path("Google") / "Chrome" / "Application" / "chrome.exe"
        return [Path(b) / rel for b in (pf, pf86, la) if b]
    if browser == "coccoc":
        rel = Path("CocCoc") / "Browser" / "Application" / "browser.exe"
        return [Path(b) / rel for b in (la, pf, pf86) if b]
    return []


def _foreground_info() -> tuple[str, bool]:
    if sys.platform != "win32" or _u32 is None:
        return "", False
    try:
        hwnd = _u32.GetForegroundWindow()
        if not hwnd:
            return "", False
        ex_style = _u32.GetWindowLongW(hwnd, -20)
        topmost = bool(ex_style & 0x0008)
        n = _u32.GetWindowTextLengthW(hwnd)
        if n <= 0:
            return "", topmost
        buf = ctypes.create_unicode_buffer(n + 1)
        _u32.GetWindowTextW(hwnd, buf, n + 1)
        title = buf.value.strip()
        if " - " in title:
            parts = [p.strip() for p in title.split(" - ") if p.strip()]
            if parts:
                title = parts[-1] if len(parts[-1]) <= 28 else parts[0]
        return title[:32], topmost
    except Exception:
        return "", False


def detect_now_playing() -> str:
    """Detect active media title from visible YouTube/Spotify/VLC windows."""
    if sys.platform != "win32" or _u32 is None:
        return ""
    try:
        found: list[str] = []

        def cb(hwnd, _lp):
            if not _u32.IsWindowVisible(hwnd):
                return True
            n = _u32.GetWindowTextLengthW(hwnd)
            if n <= 0 or n > 240:
                return True
            buf = ctypes.create_unicode_buffer(n + 1)
            _u32.GetWindowTextW(hwnd, buf, n + 1)
            t = buf.value.strip()
            low = t.lower()
            if " - youtube" in low:
                clean = t.split(" - YouTube")[0].strip()
                if clean:
                    found.append(f"{clean[:42]} · YouTube")
            elif " - spotify" in low or ("spotify" in low and " - " in t):
                found.append(t[:46])
            elif " - vlc media player" in low:
                clean = t.split(" - VLC")[0].strip()
                if clean:
                    found.append(f"{clean[:42]} · VLC")
            return True

        _u32.EnumWindows(_WNDENUMPROC(cb), 0)
        return found[0] if found else ""
    except Exception:
        return ""


def _read_gpu_percent() -> int | None:
    global _gpu_available
    if _gpu_available is False:
        return None
    try:
        res = subprocess.run(
            ["nvidia-smi", "--query-gpu=utilization.gpu", "--format=csv,noheader,nounits"],
            capture_output=True,
            text=True,
            timeout=1.5,
            check=False,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if res.returncode == 0 and res.stdout.strip():
            _gpu_available = True
            return int(float(res.stdout.strip().splitlines()[0].strip()))
        _gpu_available = False
        return None
    except Exception:
        _gpu_available = False
        return None


def top_ram_apps(limit: int = 4) -> list[dict]:
    """Top user apps by RAM usage (MB), grouped by friendly app name."""
    try:
        import psutil

        totals: dict[str, int] = {}
        own = os.getpid()
        for p in psutil.process_iter(["pid", "name", "memory_info"]):
            try:
                if p.info["pid"] == own:
                    continue
                raw = (p.info["name"] or "").removesuffix(".exe").removesuffix(".EXE")
                low = raw.lower()
                if not low or low in PROTECTED_PROCESSES:
                    continue
                mem = p.info["memory_info"]
                if not mem:
                    continue
                mb = mem.rss // (1024 * 1024)
                if mb < 25:
                    continue
                pretty = {
                    "chrome": "Chrome",
                    "browser": "Cốc Cốc",
                    "msedge": "Edge",
                    "antigravity": "Antigravity",
                    "code": "VS Code",
                    "discord": "Discord",
                    "spotify": "Spotify",
                    "zalo": "Zalo",
                }.get(low, raw[:16])
                totals[pretty] = totals.get(pretty, 0) + mb
            except Exception:
                continue
        ranked = sorted(totals.items(), key=lambda kv: kv[1], reverse=True)[:limit]
        return [{"name": k, "ram_mb": v} for k, v in ranked]
    except Exception:
        return []


def collect_metrics(
    *,
    dry_run: bool = False,
    awake: bool = False,
    brightness: int = 70,
    include_heavy: bool = True,
) -> dict:
    """Hardware & audio telemetry (#22, #5, #6, #7, #8, #16, #23)."""
    global _last_net
    active, topmost = _foreground_info()
    aud = audio_win.get_audio_snapshot(include_apps=include_heavy, dry_run=dry_run)
    out: dict[str, object] = {
        "cpu": 0,
        "ram": 0,
        "gpu": None,
        "bat": None,
        "charging": False,
        "net_kbps": 0,
        "disk_free_gb": 0,
        "active": active,
        "always_on_top": topmost,
        "now_playing": detect_now_playing() if not dry_run else "",
        "awake": awake,
        "brightness": brightness,
        "pc_mic_muted": aud["pc_mic_muted"],
        "output_device": aud["output_device"],
        "audio_apps": aud["audio_apps"] if include_heavy else [],
        "top_procs": top_ram_apps(4) if (include_heavy and not dry_run) else [],
    }
    try:
        import psutil

        out["cpu"] = int(round(psutil.cpu_percent(interval=None)))
        out["ram"] = int(round(psutil.virtual_memory().percent))
        batt = psutil.sensors_battery()
        if batt is not None:
            out["bat"] = int(round(batt.percent))
            out["charging"] = bool(batt.power_plugged)
        counters = psutil.net_io_counters()
        now = time.monotonic()
        total = counters.bytes_recv + counters.bytes_sent
        if _last_net is not None:
            dt = max(0.2, now - _last_net[0])
            out["net_kbps"] = max(0, int((total - _last_net[1]) / 1024 / dt))
        _last_net = (now, total)
        disk_root = "C:\\" if sys.platform == "win32" else "/"
        out["disk_free_gb"] = int(psutil.disk_usage(disk_root).free // (1024**3))
        if include_heavy and not dry_run:
            out["gpu"] = _read_gpu_percent()
    except Exception:
        pass
    return out


def _vk_for_token(tok: str) -> int:
    t = tok.strip().lower()
    if t in KEY_MAP:
        return KEY_MAP[t]
    if len(t) == 1 and t.isalnum():
        return ord(t.upper())
    raise ActionError(f"Phím không hỗ trợ: {tok}")


def _resolve_youtube_first(query: str) -> tuple[str | None, str]:
    """Fetch YouTube search HTML and extract the first real videoId + title (~0.5s, no API key)."""
    url = f"https://www.youtube.com/results?search_query={quote_plus(query)}"
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
            "Accept-Language": "vi-VN,vi;q=0.9,en;q=0.8",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=6) as resp:
            html = resp.read().decode("utf-8", errors="ignore")
        m = re.search(
            r'"videoRenderer":\{"videoId":"([A-Za-z0-9_-]{11})".*?"title":\{"runs":\[\{"text":"((?:\\.|[^"\\])+)"',
            html,
        )
        if m:
            vid, raw_title = m.group(1), m.group(2)
            try:
                title = json.loads(f'"{raw_title}"')
            except Exception:
                title = raw_title
            return vid, str(title).strip()[:64]
        m2 = re.search(r'"videoId":"([A-Za-z0-9_-]{11})"', html)
        if m2:
            return m2.group(1), query
    except Exception as e:
        log.warning("resolve_youtube_first failed for %r: %s", query, e)
    return None, query


def _focus_youtube_window() -> bool:
    """Bring the visible YouTube browser window to foreground so player shortcuts work."""
    if sys.platform != "win32" or _u32 is None:
        return False
    hits: list[int] = []

    def cb(hwnd, _lp):
        if not _u32.IsWindowVisible(hwnd):
            return True
        n = _u32.GetWindowTextLengthW(hwnd)
        if n <= 0 or n > 260:
            return True
        buf = ctypes.create_unicode_buffer(n + 1)
        _u32.GetWindowTextW(hwnd, buf, n + 1)
        if "youtube" in buf.value.lower():
            hits.append(hwnd)
            return False
        return True

    _u32.EnumWindows(_WNDENUMPROC(cb), 0)
    if not hits:
        return False
    hwnd = hits[0]
    if _u32.IsIconic(hwnd):
        _u32.ShowWindow(hwnd, 9)  # SW_RESTORE
    _u32.SetForegroundWindow(hwnd)
    time.sleep(0.08)
    return True


class Actions:
    def __init__(self, dry_run: bool, local_app: Path | None = None) -> None:
        self.dry_run = dry_run
        self.local_app = local_app
        self.executed: list[tuple] = []
        self.brightness = 70
        self.awake = False
        self.last_yt_query = ""
        self.last_yt_browser: str | None = None

    def _popen(self, argv: list[str]) -> None:
        self.executed.append(("launch", argv))
        if self.dry_run:
            log.info("[dry-run] launch %s", argv)
            return
        subprocess.Popen(argv, close_fds=True, creationflags=getattr(subprocess, "DETACHED_PROCESS", 0))

    def _startfile(self, target: str) -> None:
        self.executed.append(("startfile", target))
        if self.dry_run:
            log.info("[dry-run] startfile %s", target)
            return
        os.startfile(target)  # type: ignore[attr-defined]

    def _la(self) -> Path:
        from .tiles import local_appdata

        return local_appdata(self.local_app)

    def _browser_exe(self, browser: str) -> str:
        for c in browser_exe_candidates(browser):
            if c.exists():
                return str(c)
        if self.dry_run:
            return {"chrome": "chrome.exe", "coccoc": "browser.exe"}.get(browser, browser)
        raise ActionError(f"Không tìm thấy trình duyệt {BROWSER_NAMES.get(browser, browser)}")

    def open_browser_profile(self, browser: str, profile: str | None, url: str | None = None) -> str:
        browser = fold(browser or "chrome").replace(" ", "")
        browser = {"cocc": "coccoc", "coccoc": "coccoc", "chrome": "chrome", "googlechrome": "chrome"}.get(browser, browser)
        if browser not in BROWSER_NAMES:
            raise ActionError(f"Trình duyệt không hỗ trợ: {browser}")
        exe = self._browser_exe(browser)
        argv = [exe]
        parts = [BROWSER_NAMES[browser]]
        if profile:
            pdir, pname = resolve_profile(browser, profile, self._la())
            argv.append(f"--profile-directory={pdir}")
            parts.append(pname)
        if url:
            url = normalize_url(url)
            argv.append(url)
            parts.append(urlparse(url).netloc.removeprefix("www."))
        self._popen(argv)
        return " · ".join(parts)

    def open_url(self, url: str, browser: str | None = None, profile: str | None = None) -> str:
        url = normalize_url(url)
        if browser:
            return self.open_browser_profile(browser, profile, url)
        self._startfile(url)
        return "Mở " + urlparse(url).netloc.removeprefix("www.")

    def play_youtube(self, query: str, browser: str | None = None, profile: str | None = None) -> str:
        q = (query or "").strip() or self.last_yt_query
        br = browser or self.last_yt_browser
        if not q:
            return self.open_url("https://www.youtube.com", br, profile)
        self.last_yt_query = q
        if br:
            self.last_yt_browser = br
        if self.dry_run:
            url = f"https://www.youtube.com/watch?v=dryrun12345"
            self.open_url(url, br, profile)
            return f"Phát YouTube: {q}"
        vid, title = _resolve_youtube_first(q)
        if vid:
            self.open_url(f"https://www.youtube.com/watch?v={vid}", br, profile)
            return f"Đang phát: {title}"
        self.open_url(f"https://www.youtube.com/results?search_query={quote_plus(q)}", br, profile)
        return f"YouTube: {q}"

    def youtube_control(self, action: str) -> str:
        act = (action or "").strip().lower()
        self.executed.append(("youtube_control", act))
        if self.dry_run:
            return f"YouTube: {act}"
        focused = _focus_youtube_window()
        if act in ("play", "pause", "play_pause", "toggle"):
            if focused:
                self.press_hotkey("k")
            else:
                self._key(VK["play_pause"], 1)
            return "Đã phát/tạm dừng YouTube"
        if act in ("next", "skip"):
            if focused:
                self.press_hotkey("shift+n")
            else:
                self._key(VK["next"], 1)
            return "Đã chuyển video YouTube tiếp theo"
        if act in ("fullscreen", "full"):
            if not focused:
                raise ActionError("Không thấy cửa sổ YouTube đang mở")
            self.press_hotkey("f")
            return "Đã bật/tắt toàn màn hình YouTube"
        if act in ("mute", "unmute"):
            if not focused:
                raise ActionError("Không thấy cửa sổ YouTube đang mở")
            self.press_hotkey("m")
            return "Đã bật/tắt tiếng video YouTube"
        if act in ("forward", "seek_forward"):
            if not focused:
                raise ActionError("Không thấy cửa sổ YouTube đang mở")
            self.press_hotkey("l")
            return "Đã tua tới 10 giây"
        if act in ("backward", "rewind", "seek_backward"):
            if not focused:
                raise ActionError("Không thấy cửa sổ YouTube đang mở")
            self.press_hotkey("j")
            return "Đã tua lùi 10 giây"
        raise ActionError(f"Thao tác YouTube không hỗ trợ: {action}")

    def search_youtube(self, query: str, browser: str | None = None, profile: str | None = None) -> str:
        q = (query or "").strip()
        if not q:
            return self.open_url("https://www.youtube.com", browser, profile)
        self.last_yt_query = q
        if browser:
            self.last_yt_browser = browser
        url = f"https://www.youtube.com/results?search_query={quote_plus(q)}"
        self.open_url(url, browser, profile)
        return f"YouTube: {q}"

    def search_web(self, query: str, browser: str | None = None, profile: str | None = None) -> str:
        q = (query or "").strip()
        if not q:
            raise ActionError("Thiếu nội dung cần tìm")
        url = f"https://www.google.com/search?q={quote_plus(q)}"
        self.open_url(url, browser, profile)
        return f"Tìm Google: {q}"

    def open_folder(self, target: str) -> str:
        home = Path.home()
        key = fold(target or "").strip()
        mapping = {
            "desktop": ("Desktop", home / "Desktop"),
            "man hinh chinh": ("Desktop", home / "Desktop"),
            "downloads": ("Downloads", home / "Downloads"),
            "tai xuong": ("Downloads", home / "Downloads"),
            "documents": ("Documents", home / "Documents"),
            "tai lieu": ("Documents", home / "Documents"),
            "pictures": ("Pictures", home / "Pictures"),
            "hinh anh": ("Pictures", home / "Pictures"),
            "screenshots": ("Ảnh chụp", home / "Pictures" / "Screenshots"),
            "anh chup": ("Ảnh chụp", home / "Pictures" / "Screenshots"),
            "scratch": ("Scratch", home / ".gemini" / "antigravity" / "scratch"),
        }
        entry = mapping.get(key)
        if not entry:
            p = Path(target)
            if not p.exists():
                raise ActionError(f"Không thấy thư mục {target}")
            label, folder = p.name or str(p), p
        else:
            label, folder = entry
            if not self.dry_run:
                folder.mkdir(parents=True, exist_ok=True)
        self._startfile(str(folder))
        return f"Thư mục {label}"

    # --- #21 Screenshot (save + copy to clipboard) & #24 AI vision capture ---
    def take_screenshot(self, copy_clipboard: bool = True) -> str:
        out_dir = Path.home() / "Pictures" / "Screenshots"
        name = f"screenshot_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png"
        out_path = out_dir / name
        self.executed.append(("screenshot", str(out_path), copy_clipboard))
        if self.dry_run:
            log.info("[dry-run] screenshot -> %s", out_path)
            return "Đã chụp màn hình và copy vào clipboard"
        out_dir.mkdir(parents=True, exist_ok=True)
        escaped = str(out_path).replace("'", "''")
        clip_cmd = "[System.Windows.Forms.Clipboard]::SetImage($bmp); " if copy_clipboard else ""
        ps = (
            "Add-Type -AssemblyName System.Windows.Forms,System.Drawing; "
            "$b=[System.Windows.Forms.SystemInformation]::VirtualScreen; "
            "$bmp=New-Object System.Drawing.Bitmap $b.Width,$b.Height; "
            "$g=[System.Drawing.Graphics]::FromImage($bmp); "
            "$g.CopyFromScreen($b.Left,$b.Top,0,0,$bmp.Size); "
            f"$bmp.Save('{escaped}',[System.Drawing.Imaging.ImageFormat]::Png); "
            f"{clip_cmd}"
            "$g.Dispose(); $bmp.Dispose()"
        )
        res = subprocess.run(["powershell", "-STA", "-NoProfile", "-Command", ps], capture_output=True, timeout=10, check=False)
        if res.returncode != 0 or not out_path.exists():
            raise ActionError("Không chụp được màn hình")
        return "Đã chụp màn hình & copy vào clipboard" if copy_clipboard else f"Đã lưu ảnh {name}"

    def capture_screen_png_bytes(self) -> bytes:
        """Capture current primary screen as compressed PNG bytes for Gemini Vision (#24)."""
        self.executed.append(("capture_vision",))
        if self.dry_run or sys.platform != "win32":
            # Minimal valid 1x1 PNG for dry-run tests
            return (
                b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
                b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc`\x00\x00\x00\x02\x00\x01H\xaf\xa4q\x00\x00\x00\x00IEND\xaeB`\x82"
            )
        tmp = Path(tempfile.gettempdir()) / f"vah_vision_{os.getpid()}.png"
        escaped = str(tmp).replace("'", "''")
        ps = (
            "Add-Type -AssemblyName System.Windows.Forms,System.Drawing; "
            "$b=[System.Windows.Forms.Screen]::PrimaryScreen.Bounds; "
            "$bmp=New-Object System.Drawing.Bitmap $b.Width,$b.Height; "
            "$g=[System.Drawing.Graphics]::FromImage($bmp); "
            "$g.CopyFromScreen($b.Left,$b.Top,0,0,$bmp.Size); "
            f"$bmp.Save('{escaped}',[System.Drawing.Imaging.ImageFormat]::Png); "
            "$g.Dispose(); $bmp.Dispose()"
        )
        res = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, timeout=10, check=False)
        if res.returncode != 0 or not tmp.exists():
            raise ActionError("Không chụp được màn hình cho AI")
        try:
            return tmp.read_bytes()
        finally:
            try:
                tmp.unlink(missing_ok=True)
            except OSError:
                pass

    # --- #1, #2, #3 Window & Hotkey controls ------------------------
    def press_hotkey(self, keys: str) -> str:
        parts = [p.strip() for p in (keys or "").replace(" ", "+").split("+") if p.strip()]
        if not parts or len(parts) > 4:
            raise ActionError(f"Tổ hợp phím không hợp lệ: {keys}")
        vks = [_vk_for_token(p) for p in parts]
        self.executed.append(("hotkey", "+".join(parts)))
        if self.dry_run:
            log.info("[dry-run] hotkey %s", "+".join(parts))
            return f"Phím tắt {'+'.join(p.upper() for p in parts)}"
        if sys.platform == "win32" and _u32 is not None:
            for vk in vks:
                _u32.keybd_event(vk, 0, 0, 0)
            time.sleep(0.03)
            for vk in reversed(vks):
                _u32.keybd_event(vk, 0, 2, 0)
        return f"Phím tắt {'+'.join(p.upper() for p in parts)}"

    def toggle_always_on_top(self) -> tuple[bool, str]:
        """Toggle Always-on-Top for currently focused window (#2)."""
        self.executed.append(("always_on_top",))
        if self.dry_run or sys.platform != "win32" or _u32 is None:
            return True, "Đã bật ghim cửa sổ nổi"
        hwnd = _u32.GetForegroundWindow()
        if not hwnd:
            raise ActionError("Không có cửa sổ đang chọn")
        ex_style = _u32.GetWindowLongW(hwnd, -20)
        is_top = bool(ex_style & 0x0008)
        target = ctypes.c_void_p(-2 if is_top else -1)
        _u32.SetWindowPos(hwnd, target, 0, 0, 0, 0, 0x0001 | 0x0002)
        title, _ = _foreground_info()
        now_top = not is_top
        name = title or "cửa sổ hiện tại"
        return now_top, (f"Đã ghim {name} nổi trên cùng" if now_top else f"Đã bỏ ghim {name}")

    # --- #5, #6, #7, #8 Audio & Media -------------------------------
    def set_app_volume(self, name: str, delta: int | None = None, level: int | None = None, toggle_mute: bool = False) -> str:
        self.executed.append(("app_volume", name, delta, level, toggle_mute))
        return audio_win.set_app_volume(name, delta=delta, level=level, toggle_mute=toggle_mute, dry_run=self.dry_run)

    def cycle_audio_output(self) -> str:
        self.executed.append(("cycle_audio_output",))
        return audio_win.cycle_output_device(self.dry_run)

    def toggle_pc_mic(self, mute: bool | None = None) -> tuple[bool, str]:
        self.executed.append(("toggle_pc_mic", mute))
        return audio_win.toggle_pc_mic_mute(mute, self.dry_run)

    def media_seek(self, seconds: int) -> str:
        self.executed.append(("media_seek", seconds))
        steps = max(1, min(6, abs(int(seconds)) // 5 or 1))
        vk = KEY_MAP["right"] if int(seconds) >= 0 else KEY_MAP["left"]
        self._key(vk, steps)
        return f"Tua {'tiến' if int(seconds) >= 0 else 'lùi'} {abs(int(seconds))} giây"

    # --- #13, #16, #17 Admin System Tools ---------------------------
    def restart_explorer(self) -> str:
        self.executed.append(("restart_explorer",))
        if self.dry_run or sys.platform != "win32":
            return "Đã khởi động lại Explorer"
        subprocess.run(["taskkill", "/f", "/im", "explorer.exe"], capture_output=True, check=False)
        time.sleep(0.4)
        subprocess.Popen(["explorer.exe"], close_fds=True)
        return "Đã khởi động lại thanh Taskbar & Explorer"

    def toggle_awake(self, on: bool | None = None) -> tuple[bool, str]:
        nxt = (not self.awake) if on is None else bool(on)
        self.awake = nxt
        self.executed.append(("awake", nxt))
        if not self.dry_run and sys.platform == "win32" and _k32 is not None:
            flags = 0x80000003 if nxt else 0x80000000
            _k32.SetThreadExecutionState(flags)
        return nxt, ("Đã bật Giữ máy thức (không tắt màn hình)" if nxt else "Đã tắt Giữ máy thức")

    def set_brightness(self, level: int | None = None, delta: int | None = None) -> str:
        if level is not None:
            target = max(5, min(100, int(level)))
        elif delta is not None:
            target = max(5, min(100, self.brightness + int(delta)))
        else:
            raise ActionError("Thiếu mức độ sáng")
        self.brightness = target
        self.executed.append(("brightness", target))
        if self.dry_run or sys.platform != "win32":
            return f"Độ sáng {target}%"
        ps = (
            "$m = Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightnessMethods -ErrorAction SilentlyContinue; "
            f"if ($m) {{ $m | Invoke-CimMethod -MethodName WmiSetBrightness -Arguments @{{Timeout=1; Brightness={target}}} | Out-Null }}"
        )
        subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, timeout=6, check=False)
        return f"Độ sáng màn hình {target}%"

    def monitor_off(self) -> str:
        self.executed.append(("monitor_off",))
        if self.dry_run or sys.platform != "win32" or _u32 is None:
            return "Đã tắt màn hình laptop"
        _u32.PostMessageW(0xFFFF, 0x0112, 0xF170, 2)
        return "Đã tắt màn hình laptop"

    def open_admin_tool(self, tool: str) -> str:
        t = (tool or "").lower()
        self.executed.append(("admin_tool", t))
        if t == "terminal":
            if not self.dry_run:
                try:
                    self._popen(["wt.exe"])
                except Exception:
                    self._popen(["powershell.exe"])
            return "Terminal Admin"
        if t == "taskmgr":
            if not self.dry_run:
                self._popen(["taskmgr.exe"])
            return "Task Manager"
        if t in ("settings", "setting", "caidat"):
            self._startfile("ms-settings:")
            return "Cài đặt Windows"
        raise ActionError(f"Công cụ không hỗ trợ: {tool}")

    # --- tiles ------------------------------------------------------
    def run_tile(self, tile: dict) -> str:
        kind = tile.get("kind")
        if kind == "browser":
            return self.open_browser_profile(tile.get("browser", "chrome"), tile.get("profile"), tile.get("url"))
        if kind == "url":
            return self.open_url(tile.get("url", ""), tile.get("browser"), tile.get("profile"))
        if kind == "exe":
            path = tile.get("path", "")
            if not self.dry_run and not Path(path).exists():
                raise ActionError(f"Không tìm thấy {tile['label']}")
            self._popen([path, *map(str, tile.get("args", []))])
            return tile["label"]
        if kind == "lnk":
            path = tile.get("path", "")
            if not self.dry_run and not Path(path).exists():
                raise ActionError(f"Không tìm thấy {tile['label']}")
            self._startfile(path)
            return tile["label"]
        if kind == "folder":
            return self.open_folder(tile.get("path", "downloads"))
        if kind == "hotkey":
            return self.press_hotkey(tile.get("keys", ""))
        if kind == "cmd":
            cmd = tile.get("command", "").strip()
            if not cmd:
                raise ActionError(f"Thiếu lệnh cho {tile['label']}")
            self._popen(["powershell", "-NoProfile", "-Command", cmd])
            return tile["label"]
        raise ActionError(f"Loại mục không hỗ trợ: {kind}")

    def _key(self, vk: int, times: int = 1) -> None:
        self.executed.append(("key", vk, times))
        if self.dry_run or _u32 is None:
            log.info("[dry-run] key 0x%X x%d", vk, times)
            return
        for _ in range(times):
            _u32.keybd_event(vk, 0, 0, 0)
            _u32.keybd_event(vk, 0, 2, 0)

    def system_control(self, action: str, value: int | float | None = None) -> str:
        if action == "volume_set":
            try:
                v = max(0, min(100, int(value if value is not None else 50)))
            except (TypeError, ValueError):
                raise ActionError("Giá trị âm lượng không hợp lệ")
            self._key(VK["volume_down"], 50)
            self._key(VK["volume_up"], round(v / 2))
            return f"Âm lượng {v}%"
        if action not in VK:
            raise ActionError(f"Lệnh hệ thống không hỗ trợ: {action}")
        steps = 1
        if action in ("volume_up", "volume_down") and value:
            try:
                steps = max(1, min(50, round(int(value) / 2)))
            except (TypeError, ValueError):
                steps = 4
        elif action in ("volume_up", "volume_down"):
            steps = 4
        self._key(VK[action], steps)
        return {
            "volume_up": "Tăng âm lượng",
            "volume_down": "Giảm âm lượng",
            "mute": "Bật/tắt tiếng",
            "play_pause": "Phát/tạm dừng",
            "next": "Bài tiếp theo",
            "prev": "Bài trước",
        }[action]

    def close_app(self, name: str) -> str:
        name = (name or "").strip()
        if len(name) < 2:
            raise ActionError("Thiếu tên ứng dụng")
        needle = fold(name)
        if needle in PROTECTED_PROCESSES:
            raise ActionError(f"Không đóng tiến trình hệ thống {name}")
        self.executed.append(("close", name))
        if self.dry_run:
            log.info("[dry-run] close %s", name)
            return f"Đóng {name}"
        if sys.platform != "win32":
            raise ActionError("Chỉ hỗ trợ Windows")
        n = _close_windows(needle)
        if not n:
            raise ActionError(f"Không thấy cửa sổ {name}")
        return f"Đã gửi lệnh đóng {name} ({n} cửa sổ)"


def _close_windows(needle: str) -> int:  # pragma: no cover - needs real desktop
    if _u32 is None or _k32 is None:
        return 0
    from ctypes import wintypes

    own = os.getpid()

    def exe_stem(pid: int) -> str:
        h = _k32.OpenProcess(0x1000, False, pid)
        if not h:
            return ""
        try:
            buf = ctypes.create_unicode_buffer(520)
            size = wintypes.DWORD(520)
            if _k32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
                return Path(buf.value).stem
            return ""
        finally:
            _k32.CloseHandle(h)

    title_hits: list[int] = []
    proc_hits: list[int] = []

    def cb(hwnd, _lp):
        if not _u32.IsWindowVisible(hwnd):
            return True
        n = _u32.GetWindowTextLengthW(hwnd)
        if n == 0:
            return True
        buf = ctypes.create_unicode_buffer(n + 1)
        _u32.GetWindowTextW(hwnd, buf, n + 1)
        pid = wintypes.DWORD()
        _u32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value == own:
            return True
        stem = fold(exe_stem(pid.value))
        if stem in PROTECTED_PROCESSES:
            return True
        if needle in fold(buf.value):
            title_hits.append(hwnd)
        elif needle in stem:
            proc_hits.append(hwnd)
        return True

    _u32.EnumWindows(_WNDENUMPROC(cb), 0)
    targets = title_hits or proc_hits
    for hwnd in targets:
        _u32.PostMessageW(hwnd, 0x0010, 0, 0)
    return len(targets)
