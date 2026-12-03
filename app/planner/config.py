"""Runtime settings for the Callback Planner (all overridable with environment variables / .env)."""
from __future__ import annotations

import os
import pathlib

from dotenv import load_dotenv

PLANNER_DIR = pathlib.Path(__file__).resolve().parent
REPO_ROOT = PLANNER_DIR.parent.parent
load_dotenv(REPO_ROOT / ".env")
load_dotenv(REPO_ROOT / "prototype" / ".env")  # same key file the latency spike uses


def _path(env: str, default: pathlib.Path) -> pathlib.Path:
    value = os.environ.get(env)
    return pathlib.Path(value) if value else default


def sales_path() -> pathlib.Path:
    """Raj's WP2 seed file wins when it exists; otherwise the planner's own synthetic demo data."""
    if os.environ.get("CONSENTIQ_SALES"):
        return pathlib.Path(os.environ["CONSENTIQ_SALES"])
    wp2 = REPO_ROOT / "app" / "data" / "sales.json"
    return wp2 if wp2.exists() else PLANNER_DIR / "demo_data" / "sales.json"


def officers_path() -> pathlib.Path:
    return _path("CONSENTIQ_OFFICERS", PLANNER_DIR / "demo_data" / "officers.json")


def db_path() -> pathlib.Path:
    return _path("CONSENTIQ_DB", REPO_ROOT / "var" / "consentiq.db")


def out_dir() -> pathlib.Path:
    """Where reports and audit packs are written."""
    return _path("CONSENTIQ_OUT", REPO_ROOT / "var")


def voice_agent_url() -> str:
    return os.environ.get("VOICE_AGENT_URL", "http://127.0.0.1:8001")


def push_receiver_url() -> str:
    return os.environ.get("PUSH_RECEIVER_URL", "http://127.0.0.1:8002/a2a/push")


def planner_model() -> str:
    # Default suits the free tier (gemini-flash-latest is often overloaded; gemini-3-flash allows ~20 requests/day).
    # With credits / Vertex AI, set PLANNER_MODEL to a stronger flash model.
    return os.environ.get("PLANNER_MODEL", "gemini-3.1-flash-lite")


def allow_dev_officer_id() -> bool:
    """Local dev only: accept an officer_id typed in chat when the session user is not a known login.

    Set CONSENTIQ_STRICT_IDENTITY=1 in Gemini Enterprise so only the signed-in Google identity counts."""
    return os.environ.get("CONSENTIQ_STRICT_IDENTITY", "0") != "1"


def planner_client_kwargs() -> dict:
    """PLANNER_LOCATION=global: on a fresh Vertex project the text models are served from the global endpoint."""
    loc = os.environ.get("PLANNER_LOCATION")
    return {"client_kwargs": {"location": loc}} if loc else {}
