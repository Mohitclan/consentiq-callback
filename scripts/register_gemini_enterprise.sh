#!/usr/bin/env bash
# Register the deployed Planner (Agent Runtime) as a custom agent in a Gemini Enterprise app.
# UNTESTED: needs a Gemini Enterprise app (trial) on the personal project. Check the current API shape in
# "Register and manage ADK agents hosted on Agent Engine" (Gemini Enterprise docs) before running.
# Fallback for the demo if access does not come through by Wed 2 Dec: `adk web app` (declared in the deck).
#
#   export PROJECT_ID=... PROJECT_NUMBER=... GE_APP_ID=<Gemini Enterprise app/engine id>
#   export REASONING_ENGINE=projects/<PROJECT_NUMBER>/locations/us-central1/reasoningEngines/<ID>
#   bash scripts/register_gemini_enterprise.sh
set -euo pipefail
: "${PROJECT_ID:?}" "${PROJECT_NUMBER:?}" "${GE_APP_ID:?}" "${REASONING_ENGINE:?}"
GE_LOCATION="${GE_LOCATION:-global}"
HOST="discoveryengine.googleapis.com"
[ "$GE_LOCATION" != "global" ] && HOST="${GE_LOCATION}-discoveryengine.googleapis.com"

curl -sS -X POST \
  -H "Authorization: Bearer $(gcloud auth print-access-token)" \
  -H "Content-Type: application/json" \
  -H "X-Goog-User-Project: ${PROJECT_ID}" \
  "https://${HOST}/v1alpha/projects/${PROJECT_NUMBER}/locations/${GE_LOCATION}/collections/default_collection/engines/${GE_APP_ID}/assistants/default_assistant/agents" \
  -d @- <<EOF
{
  "displayName": "ConsentIQ Callback Planner",
  "description": "Run RBI 85Y post-sale callback campaigns; review and decide flagged cases (officers).",
  "adk_agent_definition": {
    "tool_settings": {"tool_description": "Plans callback campaigns, hands them to the voice agent over A2A, and runs officer review."},
    "provisioned_reasoning_engine": {"reasoning_engine": "${REASONING_ENGINE}"}
  }
}
EOF
echo
echo "Then in Gemini Enterprise: Agents -> ConsentIQ Callback Planner. Add officer logins to officers.json."
