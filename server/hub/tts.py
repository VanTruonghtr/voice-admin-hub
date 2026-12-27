"""Cute Vietnamese female neural TTS for Mimi (edge-tts vi-VN-HoaiMyNeural + LRU cache)."""
from __future__ import annotations

import asyncio
import base64
import logging
import re
from collections import OrderedDict

log = logging.getLogger("hub.tts")

MIMI_VOICE = "vi-VN-HoaiMyNeural"
MIMI_RATE = "+6%"
MIMI_PITCH = "+12Hz"

_CACHE: OrderedDict[str, str] = OrderedDict()
_CACHE_MAX = 64

_CLEAN_RE = re.compile(r"[*_`#~<>|\[\]]+")
_WS_RE = re.compile(r"\s+")


def clean_for_speech(text: str) -> str:
    s = _CLEAN_RE.sub(" ", text or "")
    s = s.replace("·", ", ").replace("—", ", ")
    s = _WS_RE.sub(" ", s).strip()
    return s[:360]


async def synthesize_mimi(text: str, *, timeout_s: float = 6.0) -> str | None:
    """Synthesize cute Vietnamese female voice MP3 and return base64 string (or None on fallback)."""
    cleaned = clean_for_speech(text)
    if not cleaned:
        return None
    cached = _CACHE.get(cleaned)
    if cached is not None:
        _CACHE.move_to_end(cleaned)
        return cached
    try:
        import edge_tts

        async def _gen() -> bytes:
            comm = edge_tts.Communicate(cleaned, voice=MIMI_VOICE, rate=MIMI_RATE, pitch=MIMI_PITCH)
            buf = bytearray()
            async for chunk in comm.stream():
                if chunk.get("type") == "audio":
                    buf.extend(chunk["data"])
            return bytes(buf)

        raw = await asyncio.wait_for(_gen(), timeout=timeout_s)
        if not raw:
            return None
        b64 = base64.b64encode(raw).decode("ascii")
        _CACHE[cleaned] = b64
        if len(_CACHE) > _CACHE_MAX:
            _CACHE.popitem(last=False)
        return b64
    except Exception as e:
        log.warning("Mimi neural TTS failed (falling back to device TTS): %s", e)
        return None
