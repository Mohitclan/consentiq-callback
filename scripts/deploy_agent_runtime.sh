#!/usr/bin/env bash
# Deploy the Callback Planner to Vertex AI Agent Runtime (Agent Engine) on a PERSONAL, credited project.
# Flags checked against google-adk 2.15.1 `adk deploy agent_engine --help`; first real run needs your credited project.
#
#   export GOOGLE_CLOUD_PROJECT=my-personal-project   GOOGLE_CLOUD_LOCATION=us-central1
#   gcloud auth login && gcloud auth application-default login
#   bash scripts/deploy_agent_runtime.sh
#
# The planner keeps no data of its own in the cloud: CONSENTIQ_STORE_URL/TOKEN point it at the voice service's
# shared case store (/store/*), which also hosts the push receiver. Normally run through scripts/cloud_setup.sh.
set -euo pipefail
: "${GOOGLE_CLOUD_PROJECT:?set GOOGLE_CLOUD_PROJECT}"
: "${GOOGLE_CLOUD_LOCATION:=us-central1}"
cd "$(dirname "$0")/.."

gcloud services enable aiplatform.googleapis.com discoveryengine.googleapis.com run.googleapis.com \
  --project "$GOOGLE_CLOUD_PROJECT"

# The planner needs the voice agent + push receiver URLs it will run against (Cloud Run services).
cat > app/planner/.env <<EOF
GOOGLE_GENAI_USE_VERTEXAI=TRUE
GOOGLE_CLOUD_PROJECT=$GOOGLE_CLOUD_PROJECT
GOOGLE_CLOUD_LOCATION=$GOOGLE_CLOUD_LOCATION
VOICE_AGENT_URL=${VOICE_AGENT_URL:?set VOICE_AGENT_URL to the Cloud Run voice agent}
PUSH_RECEIVER_URL=${PUSH_RECEIVER_URL:?set PUSH_RECEIVER_URL to the Cloud Run receiver /a2a/push}
CONSENTIQ_STORE_URL=${CONSENTIQ_STORE_URL:?set CONSENTIQ_STORE_URL to the Cloud Run voice service}
CONSENTIQ_STORE_TOKEN=${CONSENTIQ_STORE_TOKEN:?set CONSENTIQ_STORE_TOKEN}
PLANNER_MODEL=${PLANNER_MODEL:-gemini-3-flash-preview}
PLANNER_LOCATION=${PLANNER_LOCATION:-global}
CONSENTIQ_STRICT_IDENTITY=1
EOF

python -m google.adk.cli deploy agent_engine \
  --project "$GOOGLE_CLOUD_PROJECT" \
  --region "$GOOGLE_CLOUD_LOCATION" \
  --display_name "ConsentIQ Callback Planner" \
  --description "Plans RBI 85Y post-sale callback campaigns and runs officer review of flagged cases." \
  app/planner

echo "Note the reasoningEngines/<ID> printed above, then run scripts/register_gemini_enterprise.sh"
