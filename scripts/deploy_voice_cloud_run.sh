#!/usr/bin/env bash
# Deploy the voice service to Cloud Run on your PERSONAL credited project. One service serves:
# call page + /console, /ws/call bridge, A2A voice agent (/a2a + agent card), planner push receiver (/a2a/push)
# and the shared case store API (/store/*) used by the planner on Agent Runtime.
#   Normally run through scripts/cloud_setup.sh. Needs: GOOGLE_CLOUD_PROJECT, CONSENTIQ_STORE_TOKEN, VOICE_LIVE_MODEL.
# Single instance on purpose (the SQLite case store must have one owner; production = Firestore / Cloud SQL).
set -euo pipefail
: "${GOOGLE_CLOUD_PROJECT:?set GOOGLE_CLOUD_PROJECT}"
: "${CONSENTIQ_STORE_TOKEN:?set CONSENTIQ_STORE_TOKEN (cloud_setup.sh makes one)}"
: "${GOOGLE_CLOUD_LOCATION:=us-central1}"
: "${VOICE_LIVE_MODEL:=gemini-3.1-flash-live-preview}"
SERVICE=${SERVICE:-consentiq-voice}
cd "$(dirname "$0")/.."

SA="${SERVICE}@${GOOGLE_CLOUD_PROJECT}.iam.gserviceaccount.com"
gcloud iam service-accounts describe "$SA" --project "$GOOGLE_CLOUD_PROJECT" >/dev/null 2>&1 || \
  gcloud iam service-accounts create "$SERVICE" --project "$GOOGLE_CLOUD_PROJECT" --display-name "ConsentIQ voice"
gcloud projects add-iam-policy-binding "$GOOGLE_CLOUD_PROJECT" --member "serviceAccount:$SA" \
  --role roles/aiplatform.user --condition None >/dev/null

ENVS="GOOGLE_GENAI_USE_VERTEXAI=TRUE,GOOGLE_CLOUD_PROJECT=$GOOGLE_CLOUD_PROJECT,GOOGLE_CLOUD_LOCATION=$GOOGLE_CLOUD_LOCATION"
ENVS="$ENVS,VOICE_LIVE_MODEL=$VOICE_LIVE_MODEL,CONSENTIQ_STORE_TOKEN=$CONSENTIQ_STORE_TOKEN"
ENVS="$ENVS,VOICE_CHANNEL=${VOICE_CHANNEL:-web},VOICE_WEB_WAIT_S=${VOICE_WEB_WAIT_S:-300},POST_CALL_MODEL=${POST_CALL_MODEL:-gemini-3-flash-preview}"
ENVS="$ENVS,SILENCE_MS=${SILENCE_MS:-800},POST_CALL_FALLBACKS=${POST_CALL_FALLBACKS:-gemini-3.1-flash-lite},TEXT_LOCATION=${TEXT_LOCATION:-global}"
gcloud run deploy "$SERVICE" --source . --project "$GOOGLE_CLOUD_PROJECT" --region "$GOOGLE_CLOUD_LOCATION" \
  --service-account "$SA" --set-env-vars "$ENVS" --timeout 3600 --min-instances 1 --max-instances 1 \
  --no-cpu-throttling --cpu 1 --memory 1Gi --session-affinity \
  --allow-unauthenticated   # demo only: synthetic data; share the URL only with judges; delete after Demo Day

URL=$(gcloud run services describe "$SERVICE" --project "$GOOGLE_CLOUD_PROJECT" --region "$GOOGLE_CLOUD_LOCATION" \
  --format 'value(status.url)')
gcloud run services update "$SERVICE" --project "$GOOGLE_CLOUD_PROJECT" --region "$GOOGLE_CLOUD_LOCATION" \
  --update-env-vars "VOICE_PUBLIC_URL=$URL" >/dev/null
echo "VOICE_URL=$URL"
