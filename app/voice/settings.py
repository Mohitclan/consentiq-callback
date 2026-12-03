"""Auth + model settings for the voice agent.

Two ways to reach Gemini (both read from .env / environment; never commit keys):
  * Gemini API key (free tier):  GEMINI_API_KEY=...            (AI Studio key on a personal account)
  * Vertex AI ($100 credits):    GOOGLE_GENAI_USE_VERTEXAI=TRUE
                                 GOOGLE_CLOUD_PROJECT=<your-project-id>
                                 GOOGLE_CLOUD_LOCATION=us-central1
                                 + `gcloud auth application-default login` (or a Cloud Run service account)
ADK and google-genai pick these variables up themselves; this module only decides model names and reports mode.
"""
from __future__ import annotations

import os

from app.planner import config as _planner_config  # noqa: F401  (loads .env / prototype/.env)

VERTEX_LIVE_DEFAULT = "gemini-live-2.5-flash-native-audio"
_cache: dict[str, str] = {}


def _truthy(v: str | None) -> bool:
    return (v or "").strip().lower() in ("1", "true", "yes")


def use_vertex() -> bool:
    return _truthy(os.environ.get("GOOGLE_GENAI_USE_VERTEXAI")) and bool(os.environ.get("GOOGLE_CLOUD_PROJECT"))


def api_key() -> str | None:
    return os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")


def auth_mode() -> str | None:
    """'vertex' | 'api_key' | None (no credentials → only the mock backend works)."""
    if use_vertex():
        return "vertex"
    if api_key():
        return "api_key"
    return None


def client(retries: int | None = None, text: bool = False):
    """retries=N caps the SDK's own retry loop (post-call: fall through to the next model instead of waiting).
    text=True: plain text models. On a fresh Vertex project they are served from the `global` endpoint
    (TEXT_LOCATION), while Gemini Live stays in the regional one (GOOGLE_CLOUD_LOCATION)."""
    from google import genai
    from google.genai import types

    http = types.HttpOptions(retry_options=types.HttpRetryOptions(attempts=retries)) if retries else None
    if use_vertex():
        return genai.Client(vertexai=True, project=os.environ["GOOGLE_CLOUD_PROJECT"],
                            location=(os.environ.get("TEXT_LOCATION", "global") if text
                                      else os.environ.get("GOOGLE_CLOUD_LOCATION", "us-central1")),
                            http_options=http)
    return genai.Client(api_key=api_key(), http_options=http)


def live_model() -> str:
    """VOICE_LIVE_MODEL / LIVE_MODEL, else Vertex GA native-audio model, else the newest native-audio model on the key."""
    want = os.environ.get("VOICE_LIVE_MODEL") or os.environ.get("LIVE_MODEL")
    if want:
        return want
    if use_vertex():
        return VERTEX_LIVE_DEFAULT
    if "live" not in _cache:
        # Prefer a DATED native-audio model: "-latest" aliases moved between versions in testing and some
        # rejected realtime audio ("CONTENT_TYPE_AUDIO is not supported for this model configuration").
        c = client()  # keep a reference: a temporary client is closed before the listing finishes
        names = [m.name.replace("models/", "") for m in c.models.list()
                 if "bidiGenerateContent" in (getattr(m, "supported_actions", None) or [])]
        # Tested 1 Dec 2026: gemini-3.1-flash-live-preview ran the whole call with tools (2.0-2.7 s per reply);
        # 2.5 native-audio previews emitted broken tool-call tokens mid-call.
        preferred = [n for n in ("gemini-3.1-flash-live-preview",) if n in names]
        dated = sorted(n for n in names if "native-audio" in n and "latest" not in n)
        if preferred:
            _cache["live"] = preferred[0]
        elif dated:
            _cache["live"] = max(dated, key=lambda n: (n[-4:], n[-7:-5]) if n[-4:].isdigit() else ("0", "0"))
        else:
            from app.ui.backends import live_model as pick

            _cache["live"] = pick(c)
    return _cache["live"]


def post_call_model() -> str:
    return os.environ.get("POST_CALL_MODEL", "gemini-flash-latest")  # 2.5-flash is closed to new keys


def post_call_fallbacks() -> list[str]:
    """Tried in order when the post-call model is busy (503) or missing (404)."""
    extra = [m for m in os.environ.get("POST_CALL_FALLBACKS", "gemini-3.5-flash,gemini-flash-lite-latest").split(",") if m]
    return [post_call_model(), *[m for m in extra if m != post_call_model()]]


def voice_name() -> str:
    return os.environ.get("LIVE_VOICE", "Kore")
