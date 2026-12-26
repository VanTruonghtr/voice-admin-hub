"""Energy-based voice activity detection producing utterances from 16 kHz PCM16."""
from __future__ import annotations

import io
import wave
from collections import deque

import numpy as np

SAMPLE_RATE = 16000


def pcm_to_wav(pcm: bytes, rate: int = SAMPLE_RATE) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm)
    return buf.getvalue()


class Vad:
    def __init__(
        self,
        *,
        sample_rate: int = SAMPLE_RATE,
        frame_ms: int = 20,
        min_rms: float = 500.0,
        noise_mult: float = 3.0,
        silence_s: float = 0.9,
        max_s: float = 15.0,
        preroll_s: float = 0.4,
        min_speech_s: float = 0.25,
        start_frames: int = 3,
    ) -> None:
        self.frame_bytes = sample_rate * frame_ms // 1000 * 2
        self.frame_s = frame_ms / 1000
        self.min_rms = min_rms
        self.noise_mult = noise_mult
        self.silence_frames = max(1, round(silence_s / self.frame_s))
        self.max_frames = max(1, round(max_s / self.frame_s))
        self.preroll_frames = round(preroll_s / self.frame_s)
        self.min_speech_s = min_speech_s
        self.start_frames = start_frames
        self.reset()

    def reset(self) -> None:
        self._rem = b""
        self._pre: deque[bytes] = deque(maxlen=self.preroll_frames + self.start_frames)
        self._utt: list[bytes] = []
        self._voiced_run = 0
        self._voiced_total = 0
        self._silence = 0
        self._floor = 0.0
        self.speaking = False

    def feed(self, data: bytes) -> list[bytes]:
        out: list[bytes] = []
        buf = self._rem + data
        n = len(buf) // self.frame_bytes * self.frame_bytes
        self._rem = buf[n:]
        for i in range(0, n, self.frame_bytes):
            u = self._frame(buf[i : i + self.frame_bytes])
            if u is not None:
                out.append(u)
        return out

    def _frame(self, frame: bytes) -> bytes | None:
        x = np.frombuffer(frame, dtype="<i2").astype(np.float32)
        rms = float(np.sqrt(np.mean(x * x))) if x.size else 0.0
        voiced = rms > max(self.min_rms, self._floor * self.noise_mult)
        if not self.speaking:
            self._pre.append(frame)
            if voiced:
                self._voiced_run += 1
            else:
                self._voiced_run = 0
                self._floor = 0.95 * self._floor + 0.05 * rms
            if self._voiced_run >= self.start_frames:
                self.speaking = True
                self._utt = list(self._pre)
                self._voiced_total = self._voiced_run
                self._silence = 0
            return None
        self._utt.append(frame)
        if voiced:
            self._voiced_total += 1
            self._silence = 0
        else:
            self._silence += 1
        if self._silence >= self.silence_frames or len(self._utt) >= self.max_frames:
            utt = b"".join(self._utt) if self._voiced_total * self.frame_s >= self.min_speech_s else None
            self._utt, self._pre = [], deque(maxlen=self._pre.maxlen)
            self._voiced_run = self._voiced_total = self._silence = 0
            self.speaking = False
            return utt
        return None
