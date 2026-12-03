"""Pre-flight for the cloud: which Gemini Live model works on THIS project (Vertex AI or API key)?

    python scripts/check_live_models.py            # prints the first model that opens a live session + takes audio
Opens a live session per candidate, sends 0.5 s of silence and closes (a few tokens). Exit code 1 if none work.
"""
from __future__ import annotations

import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app.voice import settings  # noqa: E402  (loads .env)

CANDIDATES = [m for m in os.environ.get("LIVE_CANDIDATES", "").split(",") if m] or [
    "gemini-3.1-flash-live-preview",            # tested end to end on 1 Dec (API key)
    "gemini-live-2.5-flash-native-audio",       # Vertex GA native audio
    "gemini-2.5-flash-native-audio-preview-12-2025",
]


async def works(model: str) -> str | None:
    from google.genai import types

    cfg = types.LiveConnectConfig(response_modalities=["AUDIO"],
                                  realtime_input_config=types.RealtimeInputConfig(
                                      automatic_activity_detection=types.AutomaticActivityDetection(disabled=True)))
    try:
        async with settings.client().aio.live.connect(model=model, config=cfg) as s:
            await s.send_realtime_input(activity_start=types.ActivityStart())
            await s.send_realtime_input(audio=types.Blob(data=b"\0" * 16000, mime_type="audio/pcm;rate=16000"))
            await s.send_realtime_input(activity_end=types.ActivityEnd())
        return None
    except Exception as e:  # noqa: BLE001
        return f"{type(e).__name__}: {str(e)[:160]}"


async def main() -> int:
    print(f"auth: {settings.auth_mode()}  project: {os.environ.get('GOOGLE_CLOUD_PROJECT', '-')}")
    for m in CANDIDATES:
        err = await works(m)
        print(f"  {'OK ' if not err else 'no '} {m}{'' if not err else '  – ' + err}")
        if not err:
            print(f"\nVOICE_LIVE_MODEL={m}")
            return 0
    return 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
