import os
import pathlib
import socket
import subprocess
import sys
import time

import httpx
import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(autouse=True)
def isolated_env(tmp_path, monkeypatch):
    monkeypatch.setenv("CONSENTIQ_DB", str(tmp_path / "test.db"))
    monkeypatch.setenv("CONSENTIQ_OUT", str(tmp_path / "out"))
    monkeypatch.setenv("CONSENTIQ_TODAY", "2026-11-28")
    monkeypatch.delenv("CONSENTIQ_STRICT_IDENTITY", raising=False)
    yield


def _wait(url: str) -> None:
    for _ in range(150):
        try:
            httpx.get(url, timeout=0.5)
            return
        except httpx.HTTPError:
            time.sleep(0.1)
    raise RuntimeError(f"server did not start: {url}")


@pytest.fixture
def servers(monkeypatch):
    """Mock voice agent + push receiver as real processes on free ports, sharing the test DB."""
    vport, rport = _free_port(), _free_port()
    env = {**os.environ, "VOICE_MOCK_PORT": str(vport), "PUSH_RECEIVER_PORT": str(rport),
           "MOCK_CALL_DELAY_S": "0.02"}
    procs = [
        subprocess.Popen([sys.executable, "-m", "app.voice_mock.server"], cwd=ROOT, env=env,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL),
        subprocess.Popen([sys.executable, "-m", "app.planner.push_receiver"], cwd=ROOT, env=env,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL),
    ]
    try:
        _wait(f"http://127.0.0.1:{vport}/.well-known/agent-card.json")
        _wait(f"http://127.0.0.1:{rport}/healthz")
        monkeypatch.setenv("VOICE_AGENT_URL", f"http://127.0.0.1:{vport}")
        monkeypatch.setenv("PUSH_RECEIVER_URL", f"http://127.0.0.1:{rport}/a2a/push")
        yield
    finally:
        for p in procs:
            p.terminate()
            p.wait(timeout=10)
