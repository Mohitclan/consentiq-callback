#!/usr/bin/env bash
# ONE command to put ConsentIQ on Google Cloud with your $100 credits (run after the login steps in docs/CLOUD_SETUP.md).
#
#   export GOOGLE_CLOUD_PROJECT=<your-project-id>      # personal project linked to the credits billing account
#   bash scripts/cloud_setup.sh
#
# Does: enable APIs → pick a working Gemini Live model on Vertex → deploy the voice service to Cloud Run (call page,
# A2A voice agent, push receiver, shared case store) → deploy the planner to Agent Runtime pointed at it →
# save URLs + token to .cloud.env (git-ignored). Safe to re-run (updates in place).
set -euo pipefail
: "${GOOGLE_CLOUD_PROJECT:?export GOOGLE_CLOUD_PROJECT=<your-project-id> first}"
export GOOGLE_CLOUD_LOCATION="${GOOGLE_CLOUD_LOCATION:-us-central1}"
cd "$(dirname "$0")/.."
PY=.venv/bin/python
STATE=.cloud.env
touch "$STATE"; chmod 600 "$STATE"
get() { grep -E "^$1=" "$STATE" | tail -1 | cut -d= -f2- || true; }
put() { grep -v -E "^$1=" "$STATE" > "$STATE.tmp" || true; echo "$1=$2" >> "$STATE.tmp"; mv "$STATE.tmp" "$STATE"; }

bash scripts/cloud_preflight.sh || exit 1

echo "== 1/5 project + APIs ($GOOGLE_CLOUD_PROJECT, $GOOGLE_CLOUD_LOCATION)"
gcloud config set project "$GOOGLE_CLOUD_PROJECT" >/dev/null
gcloud services enable aiplatform.googleapis.com run.googleapis.com cloudbuild.googleapis.com \
  artifactregistry.googleapis.com discoveryengine.googleapis.com iam.googleapis.com --project "$GOOGLE_CLOUD_PROJECT"

echo "== 2/5 which Gemini Live model works on Vertex AI here?"
MODEL=$(GOOGLE_GENAI_USE_VERTEXAI=TRUE GEMINI_API_KEY= GOOGLE_API_KEY= $PY scripts/check_live_models.py | tee /dev/stderr \
  | sed -n 's/^VOICE_LIVE_MODEL=//p')
[ -n "$MODEL" ] || { echo "No Live model worked on Vertex – see docs/CLOUD_SETUP.md (troubleshooting)"; exit 1; }
put VOICE_LIVE_MODEL "$MODEL"

TOKEN=$(get CONSENTIQ_STORE_TOKEN); [ -n "$TOKEN" ] || TOKEN=$(openssl rand -hex 24)
put CONSENTIQ_STORE_TOKEN "$TOKEN"

echo "== 3/5 voice service → Cloud Run (5-10 min, builds the container)"
URL=$(CONSENTIQ_STORE_TOKEN="$TOKEN" VOICE_LIVE_MODEL="$MODEL" bash scripts/deploy_voice_cloud_run.sh | tee /dev/stderr \
  | sed -n 's/^VOICE_URL=//p' | tail -1)
[ -n "$URL" ] || { echo "Cloud Run deploy did not return a URL"; exit 1; }
put VOICE_URL "$URL"
curl -sf "$URL/api/queue" >/dev/null && echo "   healthy: $URL"  # Cloud Run reserves /healthz

echo "== 4/5 planner → Agent Runtime (5-10 min)"
VOICE_AGENT_URL="$URL" PUSH_RECEIVER_URL="$URL/a2a/push" CONSENTIQ_STORE_URL="$URL" CONSENTIQ_STORE_TOKEN="$TOKEN" \
  PATH="$PWD/.venv/bin:$PATH" bash scripts/deploy_agent_runtime.sh 2>&1 | tee .cloud_planner_deploy.log
ENGINE=$(grep -oE 'projects/[0-9]+/locations/[a-z0-9-]+/reasoningEngines/[0-9]+' .cloud_planner_deploy.log | tail -1 || true)
[ -n "$ENGINE" ] && put REASONING_ENGINE "$ENGINE"

echo "== 5/5 done"
echo "   Call page (share with judges):  $URL"
echo "   Staff console:                  $URL/console"
echo "   A2A agent card:                 $URL/.well-known/agent-card.json"
echo "   Planner on Agent Runtime:       ${ENGINE:-see .cloud_planner_deploy.log}"
echo "   Check it:                       bash scripts/cloud_smoke.sh"
echo "   Next: register the planner in Gemini Enterprise – docs/CLOUD_SETUP.md step 6."
