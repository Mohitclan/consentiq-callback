"""Synthetic background noise for the simulator: traffic and kitchen (pressure-cooker whistle), mixed at a target SNR.

All noise is generated from a seed (no downloaded recordings), so every run is reproducible.
    python eval/noise.py            # writes eval/audio/noise_preview_{traffic,kitchen}.wav to listen to
"""
from __future__ import annotations

import pathlib
import wave

import numpy as np

RATE = 16000


def _lowpass(x: np.ndarray, k: int) -> np.ndarray:
    return np.convolve(x, np.ones(k) / k, mode="same")


def traffic(n: int, rng: np.random.Generator, rate: int = RATE) -> np.ndarray:
    """Road rumble (brown-ish noise), passing-engine swell, and occasional two-tone horns."""
    rumble = np.cumsum(rng.standard_normal(n))
    rumble = rumble - _lowpass(rumble, 801)            # remove drift, keep low-frequency rumble
    rumble /= np.max(np.abs(rumble)) + 1e-9
    hiss = _lowpass(rng.standard_normal(n), 6) * 0.25  # tyre / wind noise
    t = np.arange(n) / rate
    swell = 0.6 + 0.4 * np.sin(2 * np.pi * t / 4.5 + rng.random() * 6)
    x = (rumble + hiss) * swell
    for _ in range(max(1, n // (rate * 3))):          # ~one horn every 3 s
        start = int(rng.integers(0, max(1, n - rate // 2)))
        dur = int(rate * (0.25 + 0.35 * rng.random()))
        tt = np.arange(min(dur, n - start)) / rate
        f = 420 + 80 * rng.random()
        horn = (np.sign(np.sin(2 * np.pi * f * tt)) + np.sign(np.sin(2 * np.pi * f * 1.26 * tt))) * 0.35
        horn *= np.minimum(1, np.minimum(tt, tt[::-1]) * 40)  # 25 ms fade in/out
        x[start:start + len(tt)] += _lowpass(horn, 3)
    return x


def kitchen(n: int, rng: np.random.Generator, rate: int = RATE) -> np.ndarray:
    """Pressure-cooker whistle bursts (~2.6-3.2 kHz, wavering), utensil clatter and a hissing burner."""
    t = np.arange(n) / rate
    x = _lowpass(rng.standard_normal(n), 2) * 0.15    # burner hiss
    for _ in range(max(1, n // (rate * 4))):
        start = int(rng.integers(0, max(1, n - rate)))
        dur = int(rate * (0.8 + 1.2 * rng.random()))
        tt = t[: min(dur, n - start)]
        f = 2600 + 500 * rng.random() + 120 * np.sin(2 * np.pi * 7 * tt)
        phase = 2 * np.pi * np.cumsum(f) / rate
        env = np.minimum(1, tt * 8) * np.minimum(1, (tt[::-1]) * 8) * (0.7 + 0.3 * np.sin(2 * np.pi * 11 * tt))
        x[start:start + len(tt)] += np.sin(phase) * env * 0.8
    for _ in range(max(1, n // (rate // 2))):          # clatter: short decaying clicks
        start = int(rng.integers(0, max(1, n - rate // 10)))
        dur = int(rate * 0.06)
        tt = np.arange(min(dur, n - start)) / rate
        x[start:start + len(tt)] += rng.standard_normal(len(tt)) * np.exp(-tt * 60) * 0.9
    return x


KINDS = {"traffic": traffic, "kitchen": kitchen}
CONDITIONS = {"clean": None, "snr10": 10, "snr5": 5}


def mix(speech: np.ndarray, snr_db: float | None, kind: str, seed: int) -> np.ndarray:
    """speech: int16 or float samples at 16 kHz. Noise power is set from the speech's active (non-silent) part."""
    s = speech.astype(np.float32)
    if snr_db is None:
        return s
    rng = np.random.default_rng(seed)
    noise = KINDS[kind](len(s), rng).astype(np.float32)
    active = s[np.abs(s) > 0.02 * (np.max(np.abs(s)) + 1e-9)]
    p_s = float(np.mean(active ** 2)) if active.size else float(np.mean(s ** 2))
    p_n = float(np.mean(noise ** 2)) + 1e-12
    noise *= np.sqrt(p_s / (p_n * 10 ** (snr_db / 10)))
    return s + noise


def measured_snr(speech: np.ndarray, mixed: np.ndarray) -> float:
    s = speech.astype(np.float64)
    n = mixed.astype(np.float64) - s
    active = np.abs(s) > 0.02 * (np.max(np.abs(s)) + 1e-9)
    return float(10 * np.log10(np.mean(s[active] ** 2) / np.mean(n ** 2)))


def to_pcm16(x: np.ndarray) -> bytes:
    return np.clip(x, -32768, 32767).astype("<i2").tobytes()


def read_wav(path: pathlib.Path) -> np.ndarray:
    with wave.open(str(path)) as w:
        assert w.getframerate() == RATE and w.getnchannels() == 1, f"{path} must be 16 kHz mono"
        return np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").astype(np.float32)


def write_wav(path: pathlib.Path, x: np.ndarray) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(to_pcm16(x))


if __name__ == "__main__":
    out = pathlib.Path(__file__).resolve().parent / "audio"
    rng = np.random.default_rng(1)
    for kind, fn in KINDS.items():
        x = fn(RATE * 6, rng)
        write_wav(out / f"noise_preview_{kind}.wav", x / (np.max(np.abs(x)) + 1e-9) * 12000)
        print("wrote", out / f"noise_preview_{kind}.wav")
