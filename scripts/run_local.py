"""Start the local WP3 back end: mock voice agent (A2A, :8001) + push receiver (:8002). Ctrl+C stops both.

    python scripts/run_local.py               # then, in another terminal:  adk web app   (pick "planner")
    python scripts/run_local.py --no-mock     # only the receiver, when the voice agent runs elsewhere on :8001
    python scripts/run_local.py --real-voice  # WP1 voice agent (app.voice.server, :8001: call screen + A2A) + receiver
"""
from __future__ import annotations

import os
import pathlib
import subprocess
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent


def main() -> None:
    real = "--real-voice" in sys.argv
    voice = [] if "--no-mock" in sys.argv else ["app.voice.server" if real else "app.voice_mock.server"]
    mods = ["app.planner.push_receiver"] + voice
    procs = [subprocess.Popen([sys.executable, "-m", m], cwd=ROOT, env=os.environ.copy()) for m in mods]
    print("push receiver   http://127.0.0.1:8002/a2a/push")
    if real:
        print("voice agent      http://127.0.0.1:8001  (call screen) · /.well-known/agent-card.json (A2A)")
    elif "--no-mock" not in sys.argv:
        print("mock voice agent http://127.0.0.1:8001/.well-known/agent-card.json  (MOCK – scripted outcomes)")
    print("Ctrl+C to stop")
    try:
        while all(p.poll() is None for p in procs):
            time.sleep(0.5)
    except KeyboardInterrupt:
        pass
    finally:
        for p in procs:
            p.terminate()


if __name__ == "__main__":
    main()
