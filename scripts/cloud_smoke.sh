#!/usr/bin/env bash
# After deploy: prove the cloud service works. Reads VOICE_URL / CONSENTIQ_STORE_TOKEN from .cloud.env.
#   bash scripts/cloud_smoke.sh
set -uo pipefail
cd "$(dirname "$0")/.."
get() { grep -E "^$1=" .cloud.env 2>/dev/null | tail -1 | cut -d= -f2-; }
URL="${VOICE_URL:-$(get VOICE_URL)}"; TOKEN="${CONSENTIQ_STORE_TOKEN:-$(get CONSENTIQ_STORE_TOKEN)}"
[ -n "$URL" ] || { echo "no VOICE_URL (run scripts/cloud_setup.sh first)"; exit 1; }
fail=0
chk() { # name, expected-code, curl args...
  local name=$1 want=$2; shift 2
  got=$(curl -s -o /dev/null -w '%{http_code}' --max-time 20 "$@")
  if [ "$got" = "$want" ]; then echo "  ok   $name ($got)"; else echo "  FAIL $name: got $got, want $want"; fail=1; fi
}
echo "== smoke test $URL"
chk "call page"            200 "$URL/"
chk "staff console"        200 "$URL/console"
chk "A2A agent card"       200 "$URL/.well-known/agent-card.json"
chk "queue api"            200 "$URL/api/queue"
chk "store rejects no token" 401 -X POST -H 'Content-Type: application/json' -d '{}' "$URL/store/list_cases"
[ -n "$TOKEN" ] && chk "store accepts token" 200 -X POST -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' -d '{}' "$URL/store/list_cases"
[ $fail -eq 0 ] && echo "== all good – now open $URL on your phone and take one real call" || { echo "== FAILED"; exit 1; }
