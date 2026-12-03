#!/usr/bin/env bash
# Planner chat on your laptop (ADK web). It uses Gemini on Vertex (global endpoint) and sends campaigns to the CLOUD voice
# service, so the cloud call page rings. Needs: gcloud login + .cloud.env (written by scripts/cloud_setup.sh).
#   bash scripts/run_planner_chat.sh      then open http://127.0.0.1:8000 and choose "planner"
set -euo pipefail
cd "$(dirname "$0")/.."
set -a; . ./.cloud.env; set +a
export GOOGLE_GENAI_USE_VERTEXAI=TRUE GOOGLE_CLOUD_PROJECT="${GOOGLE_CLOUD_PROJECT:-consent-iq}" GOOGLE_CLOUD_LOCATION=us-central1 \
  GEMINI_API_KEY= GOOGLE_API_KEY= PLANNER_MODEL="${PLANNER_MODEL:-gemini-3-flash-preview}" PLANNER_LOCATION=global \
  CONSENTIQ_STORE_URL="$VOICE_URL" VOICE_AGENT_URL="$VOICE_URL" PUSH_RECEIVER_URL="$VOICE_URL/a2a/push" \
  CONSENTIQ_DB="${TMPDIR:-/tmp}/planner_local.db"
exec .venv/bin/adk web --port 8000 app
