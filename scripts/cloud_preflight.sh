#!/usr/bin/env bash
# Safety + readiness check BEFORE deploying. Run automatically by cloud_setup.sh.
# Refuses company accounts (hackathon rule: personal accounts only) and checks billing is linked.
#   GOOGLE_CLOUD_PROJECT=<id> bash scripts/cloud_preflight.sh
# Extra blocked domains: BLOCKED_ACCOUNT_DOMAINS="panscience.ai panscience.xyz otherco.com"
set -uo pipefail
: "${GOOGLE_CLOUD_PROJECT:?export GOOGLE_CLOUD_PROJECT=<your-project-id> first}"
BLOCKED="${BLOCKED_ACCOUNT_DOMAINS:-panscience.ai panscience.xyz panscience.com}"
fail=0
bad() { echo "  FAIL: $*"; fail=1; }
ok()  { echo "  ok:   $*"; }

echo "== preflight for project $GOOGLE_CLOUD_PROJECT"
ACCT=$(gcloud config get-value account 2>/dev/null)
[ -n "$ACCT" ] && [ "$ACCT" != "(unset)" ] || { bad "no gcloud account – run: gcloud auth login --no-launch-browser"; ACCT=""; }
if [ -n "$ACCT" ]; then
  dom="${ACCT##*@}"
  for b in $BLOCKED; do [ "$dom" = "$b" ] && bad "active account $ACCT is a COMPANY account. Run: gcloud auth revoke --all, then log in with your personal Gmail (incognito + --no-launch-browser)"; done
  [ $fail -eq 0 ] && ok "account $ACCT"
fi

if command -v curl >/dev/null && TOK=$(gcloud auth application-default print-access-token 2>/dev/null); then
  AEM=$(curl -s "https://oauth2.googleapis.com/tokeninfo?access_token=$TOK" | sed -n 's/.*"email": *"\([^"]*\)".*/\1/p')
  if [ -z "$AEM" ]; then bad "application-default login missing – run: gcloud auth application-default login --no-launch-browser"
  elif [ "$AEM" != "$ACCT" ]; then bad "application-default account ($AEM) differs from gcloud account ($ACCT) – redo: gcloud auth application-default revoke; gcloud auth application-default login --no-launch-browser"
  else
    for b in $BLOCKED; do [ "${AEM##*@}" = "$b" ] && bad "application-default account $AEM is a COMPANY account"; done
    ok "application-default credentials = $AEM"
  fi
else bad "no application-default credentials – run: gcloud auth application-default login --no-launch-browser"; fi

if gcloud projects describe "$GOOGLE_CLOUD_PROJECT" >/dev/null 2>&1; then ok "project visible"
else bad "project $GOOGLE_CLOUD_PROJECT not visible to $ACCT (access not granted yet, or wrong id)"; fi

BILL=$(gcloud billing projects describe "$GOOGLE_CLOUD_PROJECT" --format='value(billingEnabled)' 2>/dev/null)
[ "$BILL" = "True" ] && ok "billing linked" || bad "billing is not linked to this project (Billing → link the account that holds the credits)"

if [ $fail -ne 0 ]; then echo "== preflight FAILED – fix the lines above, then re-run"; exit 1; fi
echo "== preflight passed"
