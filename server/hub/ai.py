"""AI provider: one Gemini call per utterance (audio in, function calls out)."""
from __future__ import annotations

import asyncio
import base64
import json
import logging
from dataclasses import dataclass, field
from typing import Any, Protocol

log = logging.getLogger("hub.ai")


@dataclass
class PromptContext:
    wake: list[str]
    tiles: list[dict]
    profiles: dict[str, list[dict]]
    now: str
    assistant_name: str = "Mimi"
    recent_turns: list[tuple[str, str]] = field(default_factory=list)
    memories: list[str] = field(default_factory=list)
    active_window: str = ""
    now_playing: str = ""
    output_device: str = ""
    owner_voice_b64: str | None = None
    locked: bool = False
    followup: bool = False
    free_listen: bool = False
    countdown: bool = False  # only transcribe; cancel words are checked by the hub
    alarm_active: bool = False  # only transcribe; dismiss words are checked by the hub


@dataclass
class ToolCall:
    name: str
    args: dict = field(default_factory=dict)


@dataclass
class AIResult:
    transcript: str = ""
    wake: bool = False
    calls: list[ToolCall] = field(default_factory=list)
    answer: str | None = None


class AIProvider(Protocol):
    async def process(self, wav: bytes, ctx: PromptContext) -> AIResult: ...
    async def inspect_screen(self, png: bytes, question: str) -> str: ...


def _fn(name: str, desc: str, props: dict | None = None, required: list[str] | None = None) -> dict:
    return {"type": "function", "name": name, "description": desc,
            "parameters": {"type": "object", "properties": props or {}, "required": required or []}}


S = {"type": "string"}
N = {"type": "number"}

REPORT_SPEECH = _fn(
    "report_speech",
    "ALWAYS call this exactly once: the exact transcript, whether it is directed at Mimi, and Mimi's short cute Vietnamese spoken reply.",
    {
        "transcript": {"type": "string", "description": "Verbatim transcript of what was said"},
        "wake_word_heard": {"type": "boolean", "description": "True if a wake word was said or user is speaking to Mimi"},
        "reply": {
            "type": "string",
            "description": (
                "Mimi's short cute Vietnamese female spoken reply (1-2 natural sentences, self-referring as Mimi, calling user anh, no markdown/emoji). "
                "When executing a command, confirm cutely; when ambiguous or unclear, ask a short cute clarifying question back. "
                "Set to empty string ONLY if wake_word_heard is false or audio is silence/noise."
            ),
        },
    },
    ["transcript", "wake_word_heard", "reply"],
)

TOOLS = [
    _fn("open_app", "Open a configured tile (app, browser profile shortcut, website, macro) by its id.", {"id": S}, ["id"]),
    _fn("open_browser_profile", "Open a browser with a specific profile, optionally at a URL.",
        {"browser": {"type": "string", "enum": ["chrome", "coccoc"]}, "profile": S, "url": S}, ["browser", "profile"]),
    _fn("open_url", "Open a web address, optionally in a given browser/profile.", {"url": S, "browser": S, "profile": S}, ["url"]),
    _fn("play_youtube", "Search YouTube and IMMEDIATELY AUTO-PLAY the first matching video (watch?v=...). ALWAYS prefer this over search_youtube whenever the user says phát / bật / mở nhạc / nghe bài / phát video / phát đi.",
        {"query": S, "browser": S, "profile": S}, ["query"]),
    _fn("youtube_control", "Control an already-open YouTube video player on the laptop (focuses the YouTube window and presses native player keys).",
        {"action": {"type": "string", "enum": ["play_pause", "next", "fullscreen", "mute", "forward", "backward"]}}, ["action"]),
    _fn("search_youtube", "Open ONLY the YouTube search results page without autoplaying (use only when user explicitly asks to browse search results).",
        {"query": S, "browser": S, "profile": S}, ["query"]),
    _fn("search_web", "Search for a query on Google.",
        {"query": S, "browser": S, "profile": S}, ["query"]),
    _fn("open_folder", "Open a common Windows folder (desktop, downloads, documents, pictures, screenshots, scratch) or path.",
        {"target": S}, ["target"]),
    _fn("take_screenshot", "Capture a full screenshot of the laptop, save to Pictures/Screenshots and copy to clipboard."),
    _fn("inspect_screen", "Look at the laptop screen right now and answer a question or diagnose an error shown on screen.",
        {"question": S}, ["question"]),
    _fn("press_hotkey", "Press a Windows keyboard shortcut combo like 'win+d', 'alt+tab', 'win+tab', 'win+left', 'win+right', 'ctrl+win+left', 'ctrl+win+right', 'win+shift+s', 'alt+f4'.",
        {"keys": S}, ["keys"]),
    _fn("toggle_always_on_top", "Pin or unpin the currently active laptop window so it stays Always on Top."),
    _fn("set_app_volume", "Adjust volume or mute a specific app (e.g. Chrome, Coc Coc, Spotify, Discord).",
        {"name": S, "level": N, "delta": N, "toggle_mute": {"type": "boolean"}}, ["name"]),
    _fn("cycle_audio_output", "Switch default Windows audio output device between speakers and headphones."),
    _fn("toggle_pc_mic", "Mute or unmute the laptop's global microphone for meetings/games.",
        {"mute": {"type": "boolean"}}),
    _fn("media_seek", "Seek current video/media forward (+10) or backward (-10) in seconds.",
        {"seconds": N}, ["seconds"]),
    _fn("restart_explorer", "Restart Windows Explorer / Taskbar when frozen."),
    _fn("toggle_awake", "Enable or disable Keep Awake so the laptop screen and system stay awake.",
        {"on": {"type": "boolean"}}),
    _fn("set_brightness", "Adjust laptop monitor brightness (level 5-100 or delta like +15 / -15).",
        {"level": N, "delta": N}),
    _fn("monitor_off", "Turn off only the laptop display without putting the PC to sleep."),
    _fn("system_status", "Report current laptop CPU, RAM, GPU, battery, disk free space and active reminders."),
    _fn("open_admin_tool", "Open a Windows built-in admin/system tool: 'settings' (Windows Settings), 'taskmgr' (Task Manager), or 'terminal' (Admin Terminal).",
        {"tool": {"type": "string", "enum": ["settings", "taskmgr", "terminal"]}}, ["tool"]),
    _fn("system_power", "Power control. shutdown/restart start an 8 second countdown the user can cancel.",
        {"action": {"type": "string", "enum": ["shutdown", "restart", "sleep", "lock", "cancel"]}, "delay_seconds": N}, ["action"]),
    _fn("system_control", "Volume and media keys.",
        {"action": {"type": "string", "enum": ["volume_up", "volume_down", "mute", "play_pause", "next", "prev", "volume_set"]},
         "value": {"type": "number", "description": "Percent for volume_set (0-100) or amount for volume_up/down"}}, ["action"]),
    _fn("close_app", "Politely close windows of an application by name (no force kill).", {"name": S}, ["name"]),
    _fn("set_reminder", "Set a reminder that rings the phone after a delay.", {"label": S, "delay_seconds": N}, ["label", "delay_seconds"]),
    _fn("list_timers", "List pending reminders and scheduled actions."),
    _fn("cancel_timer", "Cancel a reminder/scheduled action by id, or 'all'.", {"id": S}, ["id"]),
    _fn("schedule_action", "Run another tool later. tool is one of open_app, open_browser_profile, open_url, search_youtube, search_web, open_folder, take_screenshot, system_power, system_control, close_app.",
        {"tool": S, "args": {"type": "object"}, "delay_seconds": N}, ["tool", "args", "delay_seconds"]),
    _fn("remember_instruction", "Save a permanent rule, user preference, shortcut meaning, or correction to Mimi's long-term memory whenever the user teaches or corrects Mimi.",
        {"rule": {"type": "string", "description": "Clear, concise Vietnamese rule stating what Mimi should always remember and do"}}, ["rule"]),
    _fn("forget_instruction", "Delete a remembered rule from Mimi's long-term memory by keyword or 'all'.",
        {"keyword": S}, ["keyword"]),
    _fn("list_memories", "List all permanent rules and preferences Mimi currently remembers."),
    _fn("start_voice_enroll", "Start interactive 3-sentence voice enrollment so Mimi learns the owner's voice and ignores music/other people."),
]


def build_system_prompt(ctx: PromptContext) -> str:
    if ctx.countdown or ctx.alarm_active:
        return ("Bạn nghe một đoạn âm thanh tiếng Việt. Chỉ gọi report_speech với bản ghi chính xác. "
                "Đặt wake_word_heard=false. Không gọi hàm nào khác.")
    name = ctx.assistant_name or "Mimi"
    tiles = "\n".join(f"- id={t['id']}: {t['label']}" for t in ctx.tiles if t.get("group") != "power")
    profs = "\n".join(
        f"- {b}: " + ", ".join(f"{p['name']} ({p['dir']})" for p in ps) for b, ps in ctx.profiles.items() if ps
    ) or "(không có)"
    history = "\n".join(f"- {'Anh' if role == 'user' else name}: {text}" for role, text in ctx.recent_turns) or "(chưa có)"
    mem_block = "\n".join(f"- {m}" for m in ctx.memories) or "(chưa có quy tắc riêng)"
    live_ctx = (
        f"- Cửa sổ đang mở trên laptop: {ctx.active_window or 'không rõ'}\n"
        f"- Media đang phát: {ctx.now_playing or 'không có'}\n"
        f"- Loa đang dùng: {ctx.output_device or 'Loa Laptop'}"
    )
    if ctx.free_listen:
        follow = (
            f"Đang ở chế độ NGHE TỰ DO (hoặc bấm nói ngay): KHÔNG cần gọi '{name}' trước. "
            "Nếu người nói ra lệnh điều khiển laptop, hướng dẫn/sửa lỗi cho Mimi, trò chuyện, hỏi đáp hoặc trả lời câu hỏi trước đó của Mimi, "
            "đặt wake_word_heard=true. Nếu chỉ là tạp âm, tiếng động nền hoặc câu nói bâng quơ không liên quan, "
            "đặt wake_word_heard=false và KHÔNG gọi hàm nào, KHÔNG trả lời."
        )
    elif ctx.followup:
        follow = (
            f"Đang trong cuộc trò chuyện tiếp nối với {name}: KHÔNG cần gọi tên trước, "
            "coi wake_word_heard=true nếu người nói đang trả lời câu hỏi trước hoặc tiếp tục ra lệnh."
        )
    else:
        follow = f"Chỉ coi wake_word_heard=true khi người nói gọi tên {name} hoặc từ đánh thức."
    return f"""Bạn là {name}, trợ lý AI thông minh, giọng nữ dễ thương, lanh lợi và thân thiện điều khiển laptop Windows cho người dùng.
Cách xưng hô: luôn tự xưng "{name}" và gọi người dùng là "anh". Văn phong tự nhiên, ngọt ngào, dễ thương, ngắn gọn như nói chuyện thật (ví dụ: "Dạ, {name} mở Cốc Cốc cho anh liền nè!", "Dạ {name} ghi nhớ rồi nha!", "Ừm, anh muốn {name} mở Chrome Trường, Văn Trường hay Johnny ạ?").
Âm thanh đầu vào là tiếng Việt (có thể lẫn tiếng Anh).
Từ đánh thức: {", ".join(ctx.wake)}. {follow}
Thời điểm hiện tại: {ctx.now}. Máy đang {"KHÓA" if ctx.locked else "mở khóa"}.

Quy tắc BẮT BUỘC:
1. Luôn gọi report_speech đúng một lần với bản ghi nguyên văn (transcript), wake_word_heard, và câu nói phản hồi của {name} trong trường reply. Nếu âm thanh chỉ là im lặng, tiếng gõ phím, tiếng quạt, tiếng nhạc, lời bài hát, tiếng video YouTube/TV hoặc tạp âm không phải người dùng nói trực tiếp với {name}, đặt transcript="", wake_word_heard=false, reply="", KHÔNG gọi hàm nào khác.
2. NẾU CÓ ĐOẠN ÂM THANH 1 LÀ GIỌNG MẪU CHỦ NHÂN: So sánh thật kỹ chất giọng (âm sắc, độ trầm bổng, cách phát âm) giữa đoạn 1 (Chủ nhân) và đoạn 2 (Âm thanh mới). CHỈ đặt wake_word_heard=true khi đoạn 2 CHẮC CHẮN là CHÍNH GIỌNG CHỦ NHÂN nói trực tiếp vào micro. Nếu đoạn 2 là giọng người khác (người thân, YouTuber, ca sĩ, MC, tiếng từ loa máy tính/nhạc nền), BẮT BUỘC đặt transcript="", wake_word_heard=false, reply="" và KHÔNG gọi hàm nào!
3. Nếu wake_word_heard=false, đặt reply="" và KHÔNG gọi hàm hành động nào.
3. GHI NHỚ & TỰ HỌC LÂU DÀI (RẤT QUAN TRỌNG):
   - Bất cứ khi nào anh hướng dẫn, sửa lỗi, giải thích cách làm hoặc đặt thói quen (ví dụ: "mở cài đặt là bấm Win+I", "từ giờ xem YouTube hay nghe nhạc đều mở trên Cốc Cốc", "khi anh nói mở việc thì mở Antigravity với Chrome Văn Trường", "tên anh là Trường"): PHẢI gọi `remember_instruction` để lưu vào trí nhớ dài hạn, ĐỒNG THỜI thực hiện luôn hành động đó nếu anh đang cần làm ngay!
   - LUÔN KIỂM TRA VÀ TUÂN THỦ 100% mục "Trí nhớ dài hạn của {name}" bên dưới trước khi chọn hàm hay trình duyệt! Ví dụ nếu trí nhớ dặn mở YouTube bằng Cốc Cốc thì khi gọi search_youtube/open_url PHẢI truyền browser="coccoc".
4. HIỂU NGỮ CẢNH SÂU:
   - Đọc kỹ cả "Hội thoại gần đây" (bao gồm những lệnh vừa chạy hoặc vừa bị lỗi) và "Trạng thái laptop hiện tại".
   - Hiểu chính xác đại từ ngữ cảnh như "nó", "cái này", "cái vừa mở", "đóng nó đi", "giảm tiếng nó", "làm lại bằng Cốc Cốc" dựa vào lượt trước và cửa sổ đang mở.
5. KHI THỰC HIỆN LỆNH: vừa gọi đúng hàm hành động tương ứng (có thể gọi nhiều hàm cùng lúc), VỪA LUÔN điền vào trường reply của report_speech 1 câu tiếng Việt ngắn gọn dễ thương để {name} đọc thành tiếng xác nhận cho anh!
6. KHI KHÓ HIỂU HOẶC MƠ HỒ: tuyệt đối KHÔNG đoán bừa nếu dễ nhầm! KHÔNG gọi hàm hành động, mà điền câu hỏi ngược lại thật tự nhiên và dễ thương vào trường reply của report_speech (ví dụ: nếu anh chỉ nói "mở Chrome" mà chưa có quy tắc mặc định và có 3 profile Trường/Văn Trường/Johnny thì hỏi lại).
7. KHI HỎI ĐÁP THÔNG THƯỜNG / TRÒ CHUYỆN: điền câu trả lời tự nhiên, dễ thương, ngắn gọn (1-2 câu tiếng Việt) vào trường reply của report_speech.
8. VĂN BẢN ĐỌC THÀNH TIẾNG: vì trường reply sẽ được đọc trực tiếp bằng giọng nói, KHÔNG dùng markdown, dấu sao (*), gạch đầu dòng, ngoặc vuông hay emoji.
9. Chỉ dùng id trong danh sách ô bên dưới cho open_app. Với Cài đặt Windows / Settings, Task Manager hoặc Terminal Admin, gọi open_admin_tool (tool='settings' | 'taskmgr' | 'terminal'). Thời gian hẹn tính bằng giây (delay_seconds). Không bao giờ chạy lệnh shell tùy ý.
10. Tự sửa lỗi nghe nhầm tiếng Việt phổ biến khi đặt tham số tìm kiếm/lệnh: ví dụ "pháp nhạc / pháp bài" -> "phát nhạc / phát bài", "mở setting" -> Cài đặt Windows.
11. ĐIỀU KHIỂN YOUTUBE: Khi anh bảo "phát nhạc ...", "bật bài ...", "nghe ...", "mở YouTube phát ...", hoặc sau khi tìm kiếm anh bảo "phát đi / bật video đầu tiên", PHẢI gọi `play_youtube` (mở thẳng link video để tự phát ngay, không chỉ mở trang tìm kiếm!). Khi đang mở video YouTube mà anh bảo tạm dừng/phát tiếp/bài sau/toàn màn hình/tua/tắt tiếng, gọi `youtube_control`.

Trạng thái laptop hiện tại:
{live_ctx}

Trí nhớ dài hạn của {name} (PHẢI LUÔN TUÂN THỦ):
{mem_block}

Hội thoại gần đây:
{history}

Các ô (tiles):
{tiles}

Hồ sơ trình duyệt:
{profs}
"""


def _get(o: Any, k: str, default: Any = None) -> Any:
    if isinstance(o, dict):
        return o.get(k, default)
    return getattr(o, k, default)


def parse_interaction(interaction: Any) -> AIResult:
    res = AIResult()
    texts: list[str] = []
    for step in _get(interaction, "steps", None) or []:
        t = _get(step, "type")
        if t == "function_call":
            name = _get(step, "name")
            args = _get(step, "arguments") or {}
            if isinstance(args, str):
                try:
                    args = json.loads(args)
                except ValueError:
                    args = {}
            args = dict(args) if isinstance(args, dict) else {}
            if name == "report_speech":
                res.transcript = str(args.get("transcript", ""))
                res.wake = bool(args.get("wake_word_heard", False))
                reply_txt = str(args.get("reply", "") or "").strip()
                if reply_txt:
                    texts.insert(0, reply_txt)
            elif name:
                res.calls.append(ToolCall(name, args))
        elif t == "model_output":
            for c in _get(step, "content", None) or []:
                if _get(c, "type") == "text" and _get(c, "text"):
                    texts.append(_get(c, "text"))
    ans = "\n".join(texts).strip()
    res.answer = ans or None
    return res


class GeminiProvider:
    def __init__(self, api_key: str, model: str, timeout_s: float = 30) -> None:
        from google import genai

        self.model = model
        self.timeout_s = timeout_s
        self.client = genai.Client(api_key=api_key, http_options={"timeout": int(timeout_s * 1000)})

    def _call(self, wav: bytes, ctx: PromptContext) -> Any:
        tools = [REPORT_SPEECH] if (ctx.countdown or ctx.alarm_active) else [REPORT_SPEECH, *TOOLS]
        wav_b64 = base64.b64encode(wav).decode("ascii")
        if ctx.owner_voice_b64 and not (ctx.countdown or ctx.alarm_active):
            inp = [
                {"type": "text", "text": "Đoạn âm thanh 1 là GIỌNG MẪU CỦA CHỦ NHÂN:"},
                {"type": "audio", "data": ctx.owner_voice_b64, "mime_type": "audio/wav"},
                {"type": "text", "text": "Đoạn âm thanh 2 là âm thanh vừa thu được (CHỈ xử lý nếu đúng giọng chủ nhân nói trực tiếp; bỏ qua nếu là nhạc, video YouTube hoặc giọng người khác):"},
                {"type": "audio", "data": wav_b64, "mime_type": "audio/wav"},
            ]
        else:
            inp = [
                {"type": "audio", "data": wav_b64, "mime_type": "audio/wav"},
                {"type": "text", "text": "Xử lý đoạn âm thanh này (bỏ qua nếu chỉ là tiếng nhạc/video/tạp âm)."},
            ]
        return self.client.interactions.create(
            model=self.model,
            input=inp,
            system_instruction=build_system_prompt(ctx),
            tools=tools,
            generation_config={"thinking_level": "low"},
            store=False,
        )

    async def process(self, wav: bytes, ctx: PromptContext) -> AIResult:
        interaction = await asyncio.wait_for(asyncio.to_thread(self._call, wav, ctx), self.timeout_s + 5)
        return parse_interaction(interaction)

    def _call_vision(self, png: bytes, question: str) -> Any:
        prompt = question.strip() or "Hãy nhìn màn hình laptop này và tóm tắt ngắn gọn chuyện gì đang diễn ra hoặc lỗi nào đang hiện (tối đa 2-3 câu tiếng Việt dễ hiểu)."
        return self.client.interactions.create(
            model=self.model,
            input=[
                {"type": "image", "data": base64.b64encode(png).decode("ascii"), "mime_type": "image/png"},
                {"type": "text", "text": prompt},
            ],
            system_instruction=(
                "Bạn là Mimi, trợ lý AI giọng nữ dễ thương đang nhìn màn hình laptop giúp anh. "
                "Tự xưng Mimi, gọi anh, trả lời thật tự nhiên và ngắn gọn (1-2 câu tiếng Việt, không dùng markdown hay emoji vì sẽ đọc thành tiếng)."
            ),
            generation_config={"thinking_level": "low"},
            store=False,
        )

    async def inspect_screen(self, png: bytes, question: str) -> str:
        interaction = await asyncio.wait_for(asyncio.to_thread(self._call_vision, png, question), self.timeout_s + 5)
        txt = getattr(interaction, "output_text", None) or parse_interaction(interaction).answer or ""
        return txt.strip() or "Mình đã xem màn hình nhưng không thấy nội dung rõ ràng."
