"""Generate the persona clips (clean, 16 kHz mono WAV) with macOS `say` – Lekha (hi_IN) / Rishi (en_IN).

    python eval/make_persona_audio.py            # skips clips that already exist; --force to redo

Output: eval/audio/personas/<persona_id>/<NN>.wav and fillers/<language>_<NN>.wav. Noise is NOT baked in; the
simulator mixes traffic / kitchen noise at run time (eval/noise.py), so one clean set serves every condition.
These are SYNTHETIC TTS voices standing in for customers. macOS only (teammates on Windows use the committed clips).
"""
from __future__ import annotations

import json
import pathlib
import shutil
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
OUT = HERE / "audio" / "personas"


def tts(text: str, voice: str, rate: int, wav: pathlib.Path) -> None:
    wav.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        aiff = pathlib.Path(tmp) / "x.aiff"
        subprocess.run(["say", "-v", voice, "-r", str(rate), "-o", str(aiff), text], check=True)
        subprocess.run(["afconvert", "-f", "WAVE", "-d", "LEI16@16000", "-c", "1", str(aiff), str(wav)], check=True)


def main() -> None:
    if not shutil.which("say"):
        raise SystemExit("needs macOS `say` + `afconvert`; use the committed clips in eval/audio/personas/")
    force = "--force" in sys.argv
    spec = json.loads((HERE / "personas.json").read_text(encoding="utf-8"))
    n = 0
    for p in spec["personas"]:
        for i, line in enumerate(p["lines"]):
            wav = OUT / p["id"] / f"{i:02d}.wav"
            if force or not wav.exists():
                tts(line["text"], p["voice"], p["rate"], wav)
                n += 1
    voices = {"hindi": "Lekha", "hinglish": "Lekha", "english": "Rishi"}
    for lang, lines in spec["fillers"].items():
        for i, line in enumerate(lines):
            wav = OUT / "fillers" / f"{lang}_{i:02d}.wav"
            if force or not wav.exists():
                tts(line["text"], voices[lang], 150, wav)
                n += 1
    print(f"generated {n} clips in {OUT}")


if __name__ == "__main__":
    main()
