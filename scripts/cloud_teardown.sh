#!/usr/bin/env bash
# Stop spending after Demo Day (19 Dec): deletes the Cloud Run service and the Agent Runtime engine.
#   GOOGLE_CLOUD_PROJECT=<id> bash scripts/cloud_teardown.sh
set -uo pipefail
: "${GOOGLE_CLOUD_PROJECT:?set GOOGLE_CLOUD_PROJECT}"
REGION="${GOOGLE_CLOUD_LOCATION:-us-central1}"
cd "$(dirname "$0")/.."
ENGINE=$(grep -E '^REASONING_ENGINE=' .cloud.env 2>/dev/null | tail -1 | cut -d= -f2-)
read -r -p "Delete Cloud Run 'consentiq-voice' and the planner engine in $GOOGLE_CLOUD_PROJECT? type yes: " a
[ "$a" = "yes" ] || { echo "cancelled"; exit 0; }
gcloud run services delete consentiq-voice --region "$REGION" --project "$GOOGLE_CLOUD_PROJECT" --quiet
if [ -n "$ENGINE" ]; then
  curl -s -X DELETE -H "Authorization: Bearer $(gcloud auth print-access-token)" \
    "https://$REGION-aiplatform.googleapis.com/v1/$ENGINE?force=true" && echo "planner engine delete requested"
else echo "no REASONING_ENGINE in .cloud.env – delete it in Console → Vertex AI → Agent Engine"; fi
