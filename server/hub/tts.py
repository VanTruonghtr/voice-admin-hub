"""Natural expressive Vietnamese female TTS for Mimi.

Primary engine: Gemini 3.8 Expressive TTS (`gemini-3.8-flash-tts`, v1beta, voice `Leda`, `vi-VN`)
with natural conversational style direction and in-memory WAV -> MP3 transcoding (via ffmpeg)
so Android MediaPlayer plays crisp ~40-50 KB MP3 clips directly with human breathing & intonation.
Fallback engine: edge-tts (`vi-VN-HoaiMyNeural`, natural pitch +0Hz / rate +0%) if offline or API fails.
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
DEFAULT_TTS_VOICE = "Leda"
MIMI_STYLE = (
    "Speak in natural everyday Vietnamese like a warm, cheerful, cute young Vietnamese girl "
    "chatting gently with someone close. Soft natural smile in voice, subtle natural breathing, "
    "lively human cadence, expressive intonation, completely natural and never robotic."
)

EDGE_VOICE = "vi-VN-HoaiMyNeural"
EDGE_RATE = "+0%"
EDGE_PITCH = "+0Hz"

_CACHE: OrderedDict[str, str] = OrderedDict()
_CACHE_MAX = 64

_CLEAN_RE = re.compile(r"[*_`#~<>|\[\]]+")
_WS_RE = re.compile(r"\s+")

_CFG_LOCK = threading.Lock()
_API_KEY: str | None = None
_TTS_MODEL: str = DEFAULT_TTS_MODEL
_TTS_VOICE: str = DEFAULT_TTS_VOICE
_CLIENT = None


def configure_tts(*, api_key: str | None, model: str | None = None, voice: str | None = None) -> None:
    global _API_KEY, _TTS_MODEL, _TTS_VOICE, _CLIENT
    with _CFG_LOCK:
        _API_KEY = (api_key or "").strip() or None
        if model:
            _TTS_MODEL = model.strip()
        if voice:
            _TTS_VOICE = voice.strip()
        _CLIENT = None
        _CACHE.clear()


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


def _synth_gemini_sync(cleaned: str) -> bytes | None:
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
        generation_config={"speech_config": [{"voice": _TTS_VOICE, "language": "vi-VN"}]},
        store=False,
    )
    aud = getattr(inter, "output_audio", None)
    if not aud or not getattr(aud, "data", None):
        return None
    wav_bytes = base64.b64decode(aud.data)
    if not wav_bytes:
        return None
    return _wav_to_mp3(wav_bytes) or wav_bytes


async def _synth_edge_fallback(cleaned: str) -> bytes | None:
    import edge_tts

    comm = edge_tts.Communicate(cleaned, voice=EDGE_VOICE, rate=EDGE_RATE, pitch=EDGE_PITCH)
    buf = bytearray()
    async for chunk in comm.stream():
        if chunk.get("type") == "audio":
            buf.extend(chunk["data"])
    return bytes(buf) if buf else None


async def synthesize_mimi(text: str, *, timeout_s: float = 12.0) -> str | None:
    """Synthesize natural expressive Vietnamese female voice for Mimi (base64 MP3)."""
    cleaned = clean_for_speech(text)
    if not cleaned:
        return None
    cached = _CACHE.get(cleaned)
    if cached is not None:
        _CACHE.move_to_end(cleaned)
        return cached

    raw: bytes | None = None
    if _API_KEY:
        try:
            raw = await asyncio.wait_for(asyncio.to_thread(_synth_gemini_sync, cleaned), timeout=timeout_s)
        except Exception as e:
            log.warning("Gemini 3.8 TTS failed (%s), falling back to natural edge-tts", e)

    if not raw:
        try:
            raw = await asyncio.wait_for(_synth_edge_fallback(cleaned), timeout=6.0)
        except Exception as e:
            log.warning("edge-tts fallback failed: %s", e)
            return None

    b64 = base64.b64encode(raw).decode("ascii")
    _CACHE[cleaned] = b64
    if len(_CACHE) > _CACHE_MAX:
        _CACHE.popitem(last=False)
    return b64
