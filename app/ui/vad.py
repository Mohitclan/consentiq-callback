"""Tiny energy-based voice activity detector for PCM16 mono audio.

Used by the mock backend (turn taking + barge-in) and for server-side latency (end of customer speech).
Not a production VAD – Gemini Live does its own; this only needs to be good enough for timing.
"""
from __future__ import annotations

import time

import numpy as np

FRAME_MS = 20


def rms_dbfs(pcm: bytes) -> float:
    if not pcm:
        return -120.0
    x = np.frombuffer(pcm[: len(pcm) - len(pcm) % 2], dtype=np.int16).astype(np.float32)
    if x.size == 0:
        return -120.0
    rms = float(np.sqrt(np.mean(x * x))) / 32768.0
    return 20 * np.log10(rms) if rms > 0 else -120.0


class EnergyVAD:
    """Feeds 16 kHz PCM16; reports speech start / end with a configurable silence window (senior pacing)."""

    def __init__(self, rate: int = 16000, threshold_dbfs: float = -38.0, silence_ms: int = 1200,
                 min_speech_ms: int = 160, warmup_ms: int = 0) -> None:
        self.warmup_frames = warmup_ms // FRAME_MS
        self.frame_bytes = rate * 2 * FRAME_MS // 1000
        self.threshold = threshold_dbfs
        self.silence_ms = silence_ms
        self.min_speech_ms = min_speech_ms
        self._buf = b""
        self.in_speech = False
        self._voiced_ms = 0
        self._silent_ms = 0
        self._recent: list[float] = []  # last ~3 s of frame loudness (dBFS) to estimate the room's noise floor
        self.margin_db = 11.0  # speech must be this much louder than the noise floor
        self.last_voiced_t: float | None = None  # perf_counter of the last loud frame
        self.speech_started_t: float | None = None

    def feed(self, pcm: bytes, now: float | None = None) -> list[str]:
        """Returns events: 'start' when speech begins, 'end' when silence_ms of quiet follows speech."""
        now = time.perf_counter() if now is None else now
        self._buf += pcm
        events: list[str] = []
        while len(self._buf) >= self.frame_bytes:
            frame, self._buf = self._buf[: self.frame_bytes], self._buf[self.frame_bytes:]
            db = rms_dbfs(frame)
            self._recent.append(db)
            if len(self._recent) > 150:
                del self._recent[0]
            # A fixed level fails in a noisy room: the mic never gets "quiet", so the customer never seems to stop
            # talking. Use the larger of the fixed level and (noise floor + margin).
            self._seen = getattr(self, "_seen", 0) + 1
            # cap: a room noisier than this is hopeless anyway, and continuous speech must not raise the bar for itself
            floor = min(float(np.percentile(self._recent, 20)), -36.0)
            # warm-up (calls only): the first moments just learn the room; a call starts with the agent speaking
            loud = self._seen > self.warmup_frames and db > max(self.threshold, floor + self.margin_db)
            if loud:
                self.last_voiced_t = now
                self._silent_ms = 0
                self._voiced_ms += FRAME_MS
                if not self.in_speech and self._voiced_ms >= self.min_speech_ms:
                    self.in_speech = True
                    self.speech_started_t = now
                    events.append("start")
            else:
                if not self.in_speech:
                    self._voiced_ms = 0
                else:
                    self._silent_ms += FRAME_MS
                    if self._silent_ms >= self.silence_ms:
                        self.in_speech = False
                        self._voiced_ms = 0
                        events.append("end")
        return events
