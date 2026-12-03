# WP1 — ConsentIQ Callback Voice Agent (Gemini Live)

**First real call, 1 Dec 2026** (simulated customer "told it is like an FD", Hindi, clean audio, free API key):
all 5 steps, 7 tool calls, outcome POSSIBLE_DISPUTE / BELIEF_GUARANTEED, post-call Flash check agrees,
reply latency 2.0–2.7 s including the 1.2 s senior pause. Model `gemini-3.1-flash-live-preview`.

**Engines** (`VOICE_ENGINE`): `direct` (default) drives the Gemini Live session with google-genai; `adk` uses ADK
`Runner.run_live`. With google-adk 2.15.1 a live tool call ran twice and real sessions hung or were closed at the
first tool call, so `direct` is the default; agent script, tools, rules and post-call check are the same.
**Turn-taking** (`VOICE_TURNS`): `local` (default) – our VAD with the senior-pacing silence window sends
activity start/end to Gemini (its automatic end-of-speech took 10–20 s or never fired in testing); `auto` – Gemini VAD.
Gemini 2.5 native-audio previews broke tool calls mid-call (`<ctrl46>` tokens); 3.1 Flash Live is preferred.

The real voice agent. It replaces the stand-in agent behind Purab's `/ws/call` bridge **and** the mock A2A voice
agent the planner used (`app/voice_mock`). One process serves the call screen, the bridge and the A2A server.

```bash
python -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
cp prototype/.env.example .env      # add GEMINI_API_KEY, or the Vertex AI lines (credits)
.venv/bin/python -m app.voice.server              # http://127.0.0.1:8001 → pick a customer → Start call  (/console = detailed staff view)
.venv/bin/python scripts/run_local.py --real-voice   # voice agent :8001 + planner push receiver :8002
.venv/bin/python eval/simulator.py --backend adk_live   # 8 senior personas × noise conditions through the agent
```

## What it does on a call
| Step | How |
|---|---|
| Disclosure | "AI assistant from your bank", recorded, "is now a good time?"; refusal → `end_call(refused)` → REFUSED |
| Soft identity | name + product + purchase month → `verify_soft`; never OTP/PAN/account numbers; fail → `book_callback` |
| Discovery | "What were you told?" → `record_belief` with the customer's **verbatim** words (first belief = evidence) |
| Correction | only from `get_policy_facts` (policy record + versioned fact sheet) |
| Teach-back | 3 facts one at a time (returns, lock-in, charges), recorded; one re-explain per wrong fact |
| Close | callback booked if anything looked wrong, free-look days, `end_call` |
| Senior pacing | `silence_duration_ms` (default 1200, slider on the call screen) + `END_SENSITIVITY_LOW`; short sentences |
| Barge-in | Gemini Live `interrupted` → `{"type":"interrupted"}` → client flushes playback; agent answers what was said |
| Rules + outcome | in code (`app/ui/standin_agent.py` → Raj's `app.tools` when it lands), never by the model |
| Post-call check | second Gemini Flash pass over the transcript extracts the same slots; rules re-run; `post_call_check.agrees` |
| Latency | server: last voiced customer frame → first agent audio frame (`turn` events, `latency_ms[]`) |
| Cost inputs | `tokens_in` / `tokens_out` per call (Live + post-call pass) → cost table (jury ask #2) |

## Files
`settings.py` auth (API key or Vertex AI) and models · `agent.py` ADK agent, prompt, tools · `backend.py`
`AdkLiveBackend` (registered as `adk_live`) · `post_call.py` Flash pass + agreement · `campaigns.py` queue between
A2A and bridge · `server.py` one-process server.

## A2A (planner ↔ voice agent)
Agent card at `/.well-known/agent-card.json` (push notifications on), JSON-RPC at `/a2a`. The planner sends
`{campaign_id, policy_ids[]}`; the agent calls each customer one at a time and emits one artifact per call with the
contract fields (`app/planner/contracts.py`) + `post_call_check`, `language`, `callback_booked`, `duration_s`,
`backend`, `mock`, `channel`. No transcript, audio or phone number leaves the process.

Who answers a campaign call (`VOICE_CHANNEL`): `auto`/`sim` — a simulated senior (eval personas, voice clips) for
policies that have one, others are UNREACHED (no telephony in the prototype); `web` — the call waits for a person on
the call screen (`/api/queue` lists who is waiting), which is how we record the demo with a real Hinglish speaker.

## Honesty rules
Results from the `mock` backend say `mock: true` — never quote them. Latency/₹ per call only from real `adk_live`
runs. Synthetic customers and fact sheets only.
