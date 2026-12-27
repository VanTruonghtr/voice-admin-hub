"""Local pure-NumPy speaker voiceprint + music/non-speech rejection (~8ms per clip).

Layer 1 of Mimi's Owner-Only Voice Protection:
- Extracts 32-dim normalized MFCC (mean + std of c1..c16) + voiced F0 pitch + music/speech metrics
  using only NumPy (zero PyTorch/heavy native dependencies).
- Enrolls 3 short utterances directly from the K50 Pro microphone and persists:
  - `config/voiceprint.json` (speaker embedding vectors + pitch baseline)
  - `config/owner_voice.wav` (clean ~3.5s reference clip for Gemini Layer-2 multimodal verification)
- Rejects background music, steady noise, and other speakers locally in <10ms before calling Gemini.
"""
from __future__ import annotations

import base64
import logging
import math
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import numpy as np

from .util import read_json, write_json
from .vad import pcm_to_wav

log = logging.getLogger("hub.voiceprint")

SAMPLE_RATE = 16000
ENROLL_PROMPTS = [
    "Mimi ơi, mở YouTube và phát nhạc lofi trên Cốc Cốc giúp anh",
    "Mimi ơi, kiểm tra trạng thái laptop và giảm nhỏ âm lượng xuống",
    "Mimi ơi, mở cài đặt máy tính và chụp màn hình gửi anh nhé",
]

STRICTNESS_THRESHOLDS = {
    "relaxed": 0.72,
    "medium": 0.78,
    "strict": 0.84,
}


@dataclass
class AudioFeatures:
    vector: np.ndarray  # 32-dim L2-normalized MFCC mean+std
    pitch_hz: float | None
    speech_band_ratio: float
    modulation_cv: float
    spectral_flatness: float
    duration_s: float
    rms: float


@dataclass
class VerifyResult:
    accepted: bool
    score: float
    reason: str
    is_music: bool = False
    pitch_hz: float | None = None


def _hz_to_mel(hz: float) -> float:
    return 2595.0 * math.log10(1.0 + hz / 700.0)


def _mel_to_hz(mel: float) -> float:
    return 700.0 * (10.0 ** (mel / 2595.0) - 1.0)


def _build_mel_bank(n_fft: int = 512, n_mels: int = 26, sr: int = SAMPLE_RATE, fmin: float = 100.0, fmax: float = 6500.0) -> np.ndarray:
    mels = np.linspace(_hz_to_mel(fmin), _hz_to_mel(fmax), n_mels + 2)
    hz = np.array([_mel_to_hz(float(m)) for m in mels])
    bins = np.floor((n_fft + 1) * hz / sr).astype(int)
    n_bins = n_fft // 2 + 1
    fb = np.zeros((n_mels, n_bins), dtype=np.float64)
    for m in range(1, n_mels + 1):
        left, center, right = int(bins[m - 1]), int(bins[m]), int(bins[m + 1])
        if center <= left:
            center = left + 1
        if right <= center:
            right = center + 1
        for k in range(left, min(center, n_bins)):
            fb[m - 1, k] = (k - left) / max(1, center - left)
        for k in range(center, min(right, n_bins)):
            fb[m - 1, k] = (right - k) / max(1, right - center)
    return fb


def _build_dct_matrix(n_mfcc: int = 17, n_mels: int = 26) -> np.ndarray:
    n = np.arange(n_mels, dtype=np.float64)
    k = np.arange(n_mfcc, dtype=np.float64)[:, None]
    return np.cos(math.pi * k * (2.0 * n + 1.0) / (2.0 * n_mels))


_MEL_BANK = _build_mel_bank()
_DCT = _build_dct_matrix()
_WIN = np.hanning(400)


def _estimate_pitch_hz(frames: np.ndarray, sr: int = SAMPLE_RATE) -> float | None:
    """Autocorrelation pitch estimator over active speech frames (75..340 Hz)."""
    min_lag = sr // 340  # ~47
    max_lag = sr // 75   # ~213
    pitches: list[float] = []
    # Sample up to 35 frames evenly for speed
    step = max(1, len(frames) // 35)
    for fr in frames[::step]:
        x = fr - float(np.mean(fr))
        energy = float(np.dot(x, x))
        if energy < 1e-6:
            continue
        ac = np.correlate(x, x, mode="full")[len(x) - 1 :]
        if max_lag >= len(ac):
            continue
        seg = ac[min_lag : max_lag + 1]
        idx = int(np.argmax(seg))
        peak = float(seg[idx]) / energy
        if peak >= 0.42:
            lag = min_lag + idx
            pitches.append(sr / lag)
    if len(pitches) < 3:
        return None
    return float(np.median(pitches))


def extract_features(pcm: bytes, sr: int = SAMPLE_RATE) -> AudioFeatures | None:
    if not pcm or len(pcm) < 3200:  # < 0.1s
        return None
    raw = np.frombuffer(pcm, dtype="<i2").astype(np.float64)
    if raw.size < 640:
        return None
    duration_s = raw.size / sr
    rms = float(np.sqrt(np.mean(raw * raw)))
    sig = raw / 32768.0
    if rms < 1e-3:
        return None

    # Frame into 25ms (400 samples) with 10ms (160 samples) hop
    win_len, hop = 400, 160
    n_frames = 1 + (sig.size - win_len) // hop
    if n_frames < 5:
        return None
    idx = np.arange(win_len)[None, :] + np.arange(n_frames)[:, None] * hop
    raw_frames = sig[idx]
    frame_rms = np.sqrt(np.mean(raw_frames * raw_frames, axis=1) + 1e-12)

    # Syllabic modulation (human speech has crisp pauses/peaks; steady lofi/music is flatter)
    mean_rms = float(np.mean(frame_rms))
    modulation_cv = float(np.std(frame_rms) / max(mean_rms, 1e-6))

    # Active frame selection
    thr = max(float(np.percentile(frame_rms, 75)) * 0.28, 0.005)
    active_mask = frame_rms >= thr
    if int(np.sum(active_mask)) < 4:
        active_mask = frame_rms >= float(np.median(frame_rms))
    active_raw = raw_frames[active_mask]

    # Pitch on non-preemphasized active frames
    pitch_hz = _estimate_pitch_hz(active_raw, sr)

    # Pre-emphasis + Hann window + FFT
    pre = np.empty_like(active_raw)
    pre[:, 0] = active_raw[:, 0]
    pre[:, 1:] = active_raw[:, 1:] - 0.97 * active_raw[:, :-1]
    windowed = pre * _WIN[None, :]
    spec = np.abs(np.fft.rfft(windowed, n=512, axis=1)) ** 2  # (N, 257)

    # Speech-band ratio (180..3800 Hz vs full 0..8000 Hz) using non-preemphasized spectrum
    raw_spec = np.abs(np.fft.rfft(active_raw * _WIN[None, :], n=512, axis=1)) ** 2
    freqs = np.fft.rfftfreq(512, d=1.0 / sr)
    speech_mask = (freqs >= 180.0) & (freqs <= 3800.0)
    total_e = float(np.sum(raw_spec)) + 1e-12
    speech_band_ratio = float(np.sum(raw_spec[:, speech_mask]) / total_e)

    # Spectral flatness (geometric / arithmetic mean of power spectrum)
    safe_spec = raw_spec[:, 2:160] + 1e-12
    geo = np.exp(np.mean(np.log(safe_spec), axis=1))
    ari = np.mean(safe_spec, axis=1)
    spectral_flatness = float(np.median(geo / ari))

    # Log-Mel -> 16 MFCCs (c1..c16; drop c0 so loudness doesn't skew speaker identity)
    mel_e = np.dot(spec, _MEL_BANK.T)
    log_mel = np.log(mel_e + 1e-9)
    mfcc_all = np.dot(log_mel, _DCT.T)[:, 1:17]  # (N, 16)
    mu = np.mean(mfcc_all, axis=0)
    sd = np.std(mfcc_all, axis=0)
    vec = np.concatenate([mu, sd])
    norm = float(np.linalg.norm(vec))
    if norm < 1e-9:
        return None
    vec = vec / norm

    return AudioFeatures(
        vector=vec,
        pitch_hz=pitch_hz,
        speech_band_ratio=speech_band_ratio,
        modulation_cv=modulation_cv,
        spectral_flatness=spectral_flatness,
        duration_s=duration_s,
        rms=rms,
    )


def _cosine(a: np.ndarray, b: np.ndarray) -> float:
    na = float(np.linalg.norm(a))
    nb = float(np.linalg.norm(b))
    if na < 1e-9 or nb < 1e-9:
        return 0.0
    return float(np.dot(a, b) / (na * nb))


class VoiceprintStore:
    """Manages owner speaker enrollment, local verification, and reference WAV for Gemini."""

    def __init__(self, json_path: Path, wav_path: Path) -> None:
        self.json_path = json_path
        self.wav_path = wav_path
        self.centroid: np.ndarray | None = None
        self.samples: list[np.ndarray] = []
        self.pitch_hz: float | None = None
        self.updated_at: str = ""
        self._owner_wav_b64: str | None = None
        self._load()

    def _load(self) -> None:
        data = read_json(self.json_path, {})
        if isinstance(data, dict) and data.get("centroid"):
            try:
                self.centroid = np.array(data["centroid"], dtype=np.float64)
                self.samples = [np.array(v, dtype=np.float64) for v in (data.get("samples") or [])]
                p = data.get("pitch_hz")
                self.pitch_hz = float(p) if p is not None else None
                self.updated_at = str(data.get("updated_at") or "")
            except Exception as e:
                log.warning("Failed loading voiceprint.json: %s", e)
                self.centroid = None
                self.samples = []
        if self.wav_path.exists():
            try:
                self._owner_wav_b64 = base64.b64encode(self.wav_path.read_bytes()).decode("ascii")
            except Exception:
                self._owner_wav_b64 = None

    @property
    def enrolled(self) -> bool:
        return self.centroid is not None and len(self.samples) > 0

    @property
    def owner_wav_b64(self) -> str | None:
        return self._owner_wav_b64

    def status_dict(self) -> dict:
        return {
            "enrolled": self.enrolled,
            "sample_count": len(self.samples),
            "pitch_hz": round(self.pitch_hz, 1) if self.pitch_hz is not None else None,
            "updated_at": self.updated_at,
            "has_reference_wav": self._owner_wav_b64 is not None,
        }

    def save_enrollment(self, pcm_samples: list[bytes]) -> dict:
        feats: list[tuple[AudioFeatures, bytes]] = []
        for pcm in pcm_samples:
            f = extract_features(pcm)
            if f is not None:
                feats.append((f, pcm))
        if not feats:
            raise ValueError("Không trích xuất được đặc trưng giọng nói từ các mẫu vừa thu")

        vecs = [f.vector for f, _ in feats]
        mean_v = np.mean(np.stack(vecs, axis=0), axis=0)
        mean_v = mean_v / max(float(np.linalg.norm(mean_v)), 1e-9)
        pitches = [f.pitch_hz for f, _ in feats if f.pitch_hz is not None]
        med_pitch = float(np.median(pitches)) if pitches else None

        self.centroid = mean_v
        self.samples = vecs
        self.pitch_hz = med_pitch
        self.updated_at = datetime.now().strftime("%Y-%m-%d %H:%M")

        write_json(
            self.json_path,
            {
                "centroid": mean_v.tolist(),
                "samples": [v.tolist() for v in vecs],
                "pitch_hz": med_pitch,
                "updated_at": self.updated_at,
            },
        )

        # Pick the clearest sample (best speech_band_ratio * rms) and save up to 4.0s WAV for Gemini Layer-2
        best_feat, best_pcm = max(feats, key=lambda pair: pair[0].speech_band_ratio * min(pair[0].duration_s, 4.0))
        max_bytes = int(SAMPLE_RATE * 2 * 4.0)
        wav_bytes = pcm_to_wav(best_pcm[:max_bytes])
        self.wav_path.parent.mkdir(parents=True, exist_ok=True)
        self.wav_path.write_bytes(wav_bytes)
        self._owner_wav_b64 = base64.b64encode(wav_bytes).decode("ascii")
        log.info(
            "Voiceprint enrolled: %d samples, pitch=%.1f Hz, ref_wav=%d bytes",
            len(vecs),
            med_pitch or 0.0,
            len(wav_bytes),
        )
        return self.status_dict()

    def clear(self) -> None:
        self.centroid = None
        self.samples = []
        self.pitch_hz = None
        self.updated_at = ""
        self._owner_wav_b64 = None
        for p in (self.json_path, self.wav_path):
            try:
                p.unlink(missing_ok=True)
            except OSError:
                pass

    def verify(self, pcm: bytes, *, owner_only: bool = True, strictness: str = "medium") -> VerifyResult:
        f = extract_features(pcm)
        if f is None:
            return VerifyResult(False, 0.0, "Âm thanh quá ngắn hoặc im lặng", is_music=True)

        # 1. Music / continuous noise gate (always protects against steady background music/fan)
        if f.spectral_flatness > 0.44:
            return VerifyResult(False, 0.0, f"Tạp âm nền (flatness={f.spectral_flatness:.2f})", is_music=True, pitch_hz=f.pitch_hz)
        if f.speech_band_ratio < 0.34:
            return VerifyResult(False, 0.0, f"Âm trầm/nhạc nền (speech_band={f.speech_band_ratio:.2f})", is_music=True, pitch_hz=f.pitch_hz)
        if f.duration_s >= 2.2 and f.modulation_cv < 0.13:
            return VerifyResult(False, 0.0, f"Nhạc nền liên tục (mod={f.modulation_cv:.2f})", is_music=True, pitch_hz=f.pitch_hz)

        # If owner voiceprint isn't enrolled yet or owner_only is off, pass after music gate
        if not owner_only or not self.enrolled or self.centroid is None:
            return VerifyResult(True, 1.0, "OK", pitch_hz=f.pitch_hz)

        # 2. Owner voiceprint cosine similarity
        c_score = _cosine(f.vector, self.centroid)
        best_sample = max((_cosine(f.vector, s) for s in self.samples), default=c_score)
        score = max(c_score, 0.5 * c_score + 0.5 * best_sample)
        threshold = STRICTNESS_THRESHOLDS.get(strictness, 0.78)

        # 3. Pitch range sanity check (e.g. rejects female singer / high-pitched sound vs male owner)
        if self.pitch_hz is not None and f.pitch_hz is not None:
            ratio = f.pitch_hz / self.pitch_hz
            if ratio > 1.75 or ratio < 0.57:
                return VerifyResult(
                    False,
                    score,
                    f"Sai cao độ giọng ({f.pitch_hz:.0f}Hz vs chủ nhân {self.pitch_hz:.0f}Hz)",
                    is_music=False,
                    pitch_hz=f.pitch_hz,
                )

        if score < threshold:
            return VerifyResult(
                False,
                score,
                f"Không khớp giọng chủ nhân ({score:.2f} < {threshold:.2f})",
                is_music=False,
                pitch_hz=f.pitch_hz,
            )

        return VerifyResult(True, score, f"Khớp giọng chủ nhân ({score:.2f})", pitch_hz=f.pitch_hz)
