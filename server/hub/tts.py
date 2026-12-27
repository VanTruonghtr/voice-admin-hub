"""Natural expressive Vietnamese female TTS for Mimi.

Primary engine: Gemini 3.8 Expressive TTS (`gemini-3.8-flash-tts`, v1beta) using NATIVE Vietnamese
female voices (default `vi-vn-assistant-8`: 24-year-old Vietnamese female companion/assistant voice),
transcoded in-memory WAV -> MP3 (~40 KB) via ffmpeg for crisp Android MediaPlayer playback.
Fallback / fast option: `edge:vi-VN-HoaiMyNeural` (natural pitch +0Hz, rate +0%).
"""
from __future__ import annotations

import asyncio
import base64
import logging
import re
import subprocess
import threading
from collections import OrderedDict

log = logging.getLogger("hub.tts")

DEFAULT_TTS_MODEL = "gemini-3.8-flash-tts"
DEFAULT_TTS_VOICE = "vi-vn-assistant-8"
MIMI_STYLE = (
    "Speak naturally in everyday Vietnamese with a warm, friendly, gentle smile. "
    "Natural conversational pacing and subtle breathing."
)

VOICE_PRESETS = [
    {"id": "vi-vn-assistant-8", "label": "Mimi Trẻ Trung (Nữ 24t Việt Nam · Bạn đồng hành · Tự nhiên nhất)"},
    {"id": "vi-vn-tutor-8", "label": "Mimi Năng Động (Nữ 22t Việt Nam · Giọng cao dễ thương)"},
    {"id": "vi-vn-tutor-5", "label": "Mimi Dịu Dàng (Nữ 22t Việt Nam · Giọng trung ấm áp)"},
    {"id": "vi-vn-csagent-4", "label": "Mimi Nhẹ Nhàng (Nữ 24t Việt Nam · Thân thiện, rõ ràng)"},
    {"id": "vi-vn-assistant-2", "label": "Mimi Thư Giãn (Nữ Việt Nam · Trầm ấm, dễ chịu)"},
    {"id": "edge:vi-VN-HoaiMyNeural", "label": "Hoài My Bản Xứ (Nhanh, miễn phí · Giọng Việt chuẩn)"},
]

EDGE_VOICE = "vi-VN-HoaiMyNeural"
EDGE_RATE = "+0%"
EDGE_PITCH = "+0Hz"

_CACHE: OrderedDict[tuple[str, str], str] = OrderedDict()
_CACHE_MAX = 64

_CLEAN_RE = re.compile(r"[*_`#~<>|\[\]]+")
_WS_RE = re.compile(r"\s+")

_CFG_LOCK = threading.Lock()
_API_KEY: str | None = None
_TTS_MODEL: str = DEFAULT_TTS_MODEL
_TTS_VOICE: str = DEFAULT_TTS_VOICE
_CLIENT = None


def configure_tts(*, api_key: str | None = None, model: str | None = None, voice: str | None = None) -> None:
    global _API_KEY, _TTS_MODEL, _TTS_VOICE, _CLIENT
    with _CFG_LOCK:
        if api_key is not None:
            _API_KEY = api_key.strip() or None
            _CLIENT = None
        if model:
            _TTS_MODEL = model.strip()
        if voice:
            _TTS_VOICE = voice.strip()


def _get_client():
    global _CLIENT
    with _CFG_LOCK:
        if not _API_KEY:
            return None
        if _CLIENT is None:
            from google import genai

            _CLIENT = genai.Client(api_key=_API_KEY, http_options={"api_version": "v1beta", "timeout": 15000})
        return _CLIENT


def clean_for_speech(text: str) -> str:
    s = _CLEAN_RE.sub(" ", text or "")
    s = s.replace("·", ", ").replace("—", ", ")
    s = _WS_RE.sub(" ", s).strip()
    return s[:360]


def _wav_to_mp3(wav_bytes: bytes) -> bytes | None:
    try:
        res = subprocess.run(
            [
                "ffmpeg",
                "-hide_banner",
                "-loglevel",
                "error",
                "-f",
                "wav",
                "-i",
                "pipe:0",
                "-codec:a",
                "libmp3lame",
                "-b:a",
                "96k",
                "-f",
                "mp3",
                "pipe:1",
            ],
            input=wav_bytes,
            capture_output=True,
            timeout=5,
            check=False,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if res.returncode == 0 and res.stdout:
            return res.stdout
    except Exception as e:
        log.debug("ffmpeg wav->mp3 failed: %s", e)
    return None


def _synth_gemini_sync(cleaned: str, voice_id: str) -> bytes | None:
    client = _get_client()
    if client is None:
        return None
    inter = client.interactions.create(
        model=_TTS_MODEL,
        input=[
            {
                "type": "text",
                "text": cleaned,
                "annotations": [{"type": "speech_metadata", "style": MIMI_STYLE}],
            }
        ],
        response_modalities=["audio"],
        generation_config={"speech_config": [{"voice": voice_id, "language": "vi-VN"}]},
        store=False,
    )
    aud = getattr(inter, "output_audio", None)
    if not aud or not getattr(aud, "data", None):
        return None
    wav_bytes = base64.b64decode(aud.data)
    if not wav_bytes:
        return None
    return _wav_to_mp3(wav_bytes) or wav_bytes


async def _synth_edge_fallback(cleaned: str, edge_voice: str = EDGE_VOICE) -> bytes | None:
    import edge_tts

    comm = edge_tts.Communicate(cleaned, voice=edge_voice, rate=EDGE_RATE, pitch=EDGE_PITCH)
    buf = bytearray()
    async for chunk in comm.stream():
        if chunk.get("type") == "audio":
            buf.extend(chunk["data"])
    return bytes(buf) if buf else None


async def synthesize_mimi(text: str, *, voice: str | None = None, timeout_s: float = 12.0) -> str | None:
    """Synthesize natural Vietnamese female voice for Mimi (base64 MP3)."""
    cleaned = clean_for_speech(text)
    if not cleaned:
        return None
    chosen = (voice or _TTS_VOICE or DEFAULT_TTS_VOICE).strip()
    cache_key = (chosen, cleaned)
    cached = _CACHE.get(cache_key)
    if cached is not None:
        _CACHE.move_to_end(cache_key)
        return cached

    raw: bytes | None = None
    if chosen.startswith("edge:"):
        try:
            raw = await asyncio.wait_for(_synth_edge_fallback(cleaned, chosen.split(":", 1)[1] or EDGE_VOICE), timeout=6.0)
        except Exception as e:
            log.warning("edge-tts failed: %s", e)
            return None
    else:
        if _API_KEY:
            try:
                raw = await asyncio.wait_for(asyncio.to_thread(_synth_gemini_sync, cleaned, chosen), timeout=timeout_s)
            except Exception as e:
                log.warning("Gemini 3.8 TTS (%s) failed (%s), falling back to HoaiMyNeural", chosen, e)
        if not raw:
            try:
                raw = await asyncio.wait_for(_synth_edge_fallback(cleaned), timeout=6.0)
            except Exception as e:
                log.warning("edge-tts fallback failed: %s", e)
                return None

    b64 = base64.b64encode(raw).decode("ascii")
    _CACHE[cache_key] = b64
    if len(_CACHE) > _CACHE_MAX:
        _CACHE.popitem(last=False)
    return b64
