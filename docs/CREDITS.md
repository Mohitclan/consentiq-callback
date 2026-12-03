# Using the $100 Google Cloud credits

The prototype runs on a free Gemini API key. The credits move the same code to **Vertex AI + Cloud Run** — the
"deep Google stack" judges score — without code changes (environment variables only). Personal project only.

## 1. One-time setup (≈15 min)
1. console.cloud.google.com → new project (e.g. `consentiq-demo`) → Billing → link the billing account that holds the
   credits. Billing → Credits: check the $100 shows and its **expiry date**.
2. **Budget alert**: Billing → Budgets & alerts → $100 budget, alerts at 25/50/75/90 %. (Alerts don't stop spend.)
3. Install gcloud, then: `gcloud auth login && gcloud auth application-default login && gcloud config set project <id>`
4. Enable APIs: `gcloud services enable aiplatform.googleapis.com run.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com`
   (later, optional: `firestore.googleapis.com bigquery.googleapis.com discoveryengine.googleapis.com`)

## 2. Use it from our code (the "API" part)
In `.env` (never committed):
```
GOOGLE_GENAI_USE_VERTEXAI=TRUE
GOOGLE_CLOUD_PROJECT=<id>
GOOGLE_CLOUD_LOCATION=us-central1
```
That's it: ADK and google-genai switch from the API key to Vertex AI. Voice agent (`app/voice`), post-call Flash pass
and the planner (`app/planner`) all bill to the credits. Live model on Vertex defaults to
`gemini-live-2.5-flash-native-audio` (`VOICE_LIVE_MODEL` to change). Check: `python -m app.voice.server` prints `auth vertex`.

## 3. What to spend it on (priority order)
| # | Service | Why | Script |
|---|---|---|---|
| 1 | **Vertex AI Gemini Live** | real Hinglish calls without free-tier limits; measured latency + ₹/call | `.env` above |
| 2 | **Cloud Run** | public URL for the call screen + A2A voice agent (judges can open it) | `scripts/deploy_voice_cloud_run.sh` |
| 3 | **Agent Runtime** (Agent Engine) | planner hosted by Google, then registered in Gemini Enterprise | `scripts/deploy_agent_runtime.sh`, `register_gemini_enterprise.sh` |
| 4 | Firestore (stretch) | shared case store between Cloud Run and Agent Runtime (SQLite is per container) | — |
| 5 | BigQuery (stretch) | billing export → exact cost per call; RM patterns | — |

## 4. Cost per call (jury ask #2)
Every call result has `tokens_in` / `tokens_out` (Live session + post-call pass) and `duration_s`. Multiply by the
**current** Vertex AI price for the model (cloud.google.com/vertex-ai/generative-ai/pricing → Live API, audio in /
audio out rows) and convert to ₹; compare with the Exotel per-minute price × `duration_s`. For the exact figure, turn on
Billing export → BigQuery and filter by SKU after a run of ≥20 simulator calls. Only quote measured numbers.

## 5. Keep spend safe
- `--max-instances 2`, `--min-instances 0` on Cloud Run (no idle cost); delete services after Demo Day.
- Run the eval with `--concurrency 1`; a 24-call simulator run is a few minutes of audio.
- Never commit `.env`, keys or the coupon code.
