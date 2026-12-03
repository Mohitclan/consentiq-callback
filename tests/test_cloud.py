"""Cloud layout, run locally: ONE voice service (A2A voice agent + push receiver + shared store API, as on Cloud Run)
and the planner in another process with its own empty disk (as on Agent Runtime), sharing data only over HTTPS."""
import asyncio
import os
import subprocess
import sys
import time

import httpx
import pytest

from tests.conftest import ROOT, _free_port, _wait

TOKEN = "test-store-token"


@pytest.fixture
def cloud(monkeypatch, tmp_path):
    port = _free_port()
    env = {**os.environ, "VOICE_PORT": str(port), "VOICE_BACKEND": "mock", "VOICE_CHANNEL": "auto",
           "CONSENTIQ_STORE_TOKEN": TOKEN, "CONSENTIQ_DB": str(tmp_path / "server.db"),
           "CONSENTIQ_OUT": str(tmp_path / "server_out"), "GEMINI_API_KEY": "", "GOOGLE_API_KEY": "",
           "GOOGLE_GENAI_USE_VERTEXAI": ""}
    env.pop("CONSENTIQ_STORE_URL", None)
    log = open(tmp_path / "voice.log", "w")
    proc = subprocess.Popen([sys.executable, "-m", "app.voice.server"], cwd=ROOT, env=env, stdout=log, stderr=log)
    base = f"http://127.0.0.1:{port}"
    try:
        _wait(f"{base}/healthz")
        # the "planner" process: its own (unused) local DB, everything else over HTTPS
        monkeypatch.setenv("CONSENTIQ_DB", str(tmp_path / "planner_local.db"))
        monkeypatch.setenv("CONSENTIQ_STORE_URL", base)
        monkeypatch.setenv("CONSENTIQ_STORE_TOKEN", TOKEN)
        monkeypatch.setenv("VOICE_AGENT_URL", base)
        monkeypatch.setenv("PUSH_RECEIVER_URL", f"{base}/a2a/push")
        yield base, tmp_path
    finally:
        proc.terminate()
        proc.wait(timeout=10)


def test_store_api_requires_token(cloud):
    base, _ = cloud
    assert httpx.post(f"{base}/store/list_cases", json={}, headers={"Authorization": "Bearer nope"}).status_code == 401
    assert httpx.post(f"{base}/store/connect", json={}, headers={"Authorization": f"Bearer {TOKEN}"}).status_code == 404


def test_planner_campaign_through_one_cloud_service(cloud):
    from app.planner import case_store, tools

    base, tmp = cloud
    sid = case_store.save_sample({"note": "cloud test"}, 7, 2, {"POL-26012": 1.0, "POL-99999": 1.0},
                                 ["POL-26012", "POL-99999"])
    camp = asyncio.run(tools.start_campaign(sid, "cloud layout test"))
    assert "error" not in camp, camp
    st = None
    for _ in range(600):
        st = asyncio.run(tools.campaign_status(camp["campaign_id"]))
        if st["finished"] == 2:
            break
        time.sleep(0.25)
    assert st["finished"] == 2 and st["outcomes"].get("UNREACHED") >= 1, st
    # data lives on the service, not on the planner's disk
    assert not (tmp / "planner_local.db").exists()
    assert (tmp / "server.db").exists()
    assert [c["campaign_id"] for c in case_store.list_campaigns()] == [camp["campaign_id"]]
