"""Generate synthetic Hinglish test utterances (macOS `say`, voice Lekha) as 16 kHz mono PCM WAV,
plus noisy copies at 10 dB and 5 dB SNR. These are SYNTHETIC test inputs, not real customer audio."""
import subprocess, wave, pathlib, numpy as np

OUT = pathlib.Path(__file__).parent / "audio"
OUT.mkdir(exist_ok=True)
UTTERANCES = {
    "u1_guaranteed": "उन्होंने बोला था FD जैसा है, eight percent guaranteed.",
    "u2_need_date": "मुझे पैसा अगले साल चाहिए, बेटी की शादी है।",
    "u3_lockin": "Lock-in के बारे में किसी ने कुछ नहीं बताया।",
    "u4_human": "मुझे किसी इंसान से बात करनी है।",
    "u5_identity": "हाँ जी, मैं रमेश बोल रहा हूँ।",
}

def read_pcm(path):
    with wave.open(str(path)) as w:
        return np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32)

def write_pcm(path, x):
    x = np.clip(x, -32768, 32767).astype(np.int16)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000); w.writeframes(x.tobytes())

rng = np.random.default_rng(7)
for name, txt in UTTERANCES.items():
    aiff, wav = OUT / f"{name}.aiff", OUT / f"{name}_clean.wav"
    subprocess.run(["say", "-v", "Lekha", "-r", "165", "-o", str(aiff), txt], check=True)
    subprocess.run(["afconvert", "-f", "WAVE", "-d", "LEI16@16000", "-c", "1", str(aiff), str(wav)], check=True)
    aiff.unlink()
    speech = read_pcm(wav)
    p_s = np.mean(speech ** 2)
    for snr in (10, 5):
        # babble-like noise: pink-ish noise with slow amplitude modulation (stand-in for TV / street noise)
        white = rng.standard_normal(len(speech) + 16000)
        pink = np.convolve(white, np.ones(8) / 8, mode="same")[: len(speech)]
        mod = 0.6 + 0.4 * np.sin(np.linspace(0, 12 * np.pi, len(speech)))
        noise = pink * mod
        noise *= np.sqrt(p_s / (np.mean(noise ** 2) * 10 ** (snr / 10)))
        write_pcm(OUT / f"{name}_snr{snr}.wav", speech + noise)
    print("ok", name, f"{len(speech)/16000:.2f}s")
