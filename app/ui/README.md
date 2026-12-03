# WP4 – Call screen, latency panel, case panel

Owner: Purab (Dev 4). Implements the UI part of WP4 from [`docs/team/WORK_SPLIT.md`](../../docs/team/WORK_SPLIT.md).

```mermaid
flowchart LR
  B[Browser call screen<br/>mic 16 kHz / speaker 24 kHz] -- "/ws/call (PROTOCOL.md)" --> S[app.ui.server<br/>call bridge]
  SIM[eval/simulator.py<br/>senior personas + noise] -- "/ws/call" --> S
  S --> M[MockBackend<br/>offline, tone voice]
  S --> G[GeminiLiveBackend<br/>STAND-IN agent]
  S -. "WP1: Mohit's ADK run_live agent<br/>(same protocol)" .-> W1[real voice agent]
  S -- "finished call: contract result" --> DB[(WP3 case store<br/>campaign WEB-CALLS)]
  UI[Case + latency panels] -- "/api/*  read-only" --> DB
```

## Run it

```bash
.venv/bin/python -m app.ui.server        # http://127.0.0.1:8080   (Windows: .venv\Scripts\python)
```

Open the page in Chrome, pick a customer, press **Start call** and allow the microphone. Speak as the customer and
interrupt the agent whenever you like.

| Agent option | What it is |
|---|---|
| **Mock** | Offline, no key. The agent "speaks" in tone bursts (not speech) with captions. Turn taking, barge-in and the senior-pacing silence window are real; the outcome is scripted (`app/voice_mock/mock_calls.json`). |
| **Gemini Live (stand-in)** | Needs your own `GEMINI_API_KEY` in `.env` (or `prototype/.env`). One Gemini Live native-audio session with the stand-in tools and rules in `standin_agent.py`. Model: `LIVE_MODEL` or auto-picked; voice: `LIVE_VOICE` (default Kore). |

**Senior pacing** slider = how long the agent waits after the customer stops talking (`silence_duration_ms` for Gemini
Live, the VAD window for the mock). Default 1200 ms (`SILENCE_MS`).

## Look and motion

Dark "control room" layout: **01 Dossier** (customers, filters, agent, pacing) · **02 Line** (three.js voice orb,
call steps, captions) · **03 Instruments** (latency readout and per-turn chart, tokens, barge-ins) · **04 Ledger**
(case board). The orb rests in teal (agent), swells with the agent's voice, leans saffron while the customer speaks,
ripples on a barge-in and recolours to the call's outcome. GSAP drives the intro, step rail, captions, verdict stamp,
case board and side sheets. Keyboard: **Space** places / ends the call, **Esc** closes panels.

three.js 0.160 and GSAP 3.12.5 load from jsDelivr (pinned) and the fonts from Google Fonts; offline, the page still
works without the 3D and the animation (`static/fx.js`). `prefers-reduced-motion` is respected.

## Panels

* **Call** – customer picker (synthetic sales), call steps (AI disclosure → soft ID → "What were you told?" →
  correction → teach-back → close), live captions, tool calls, and the final result with verbatim quotes and the case
  it opened.
* **Latency** – per-turn bar chart with hover, p50/p95 for this call, a per-turn table (browser and server clock),
  tokens, and the last 10 web calls. Browser latency = the browser's end of speech → first agent audio frame received
  (includes the network). Server latency = measured at the bridge.
* **Cases** – everything the WP3 case store holds (campaign calls from the Planner and web calls), refreshed every 5 s.
  Click a row for quotes, rules, post-call check, RM/branch and the audit trail. **Read-only**: officers decide through
  the Planner (Gemini Enterprise / `adk web`).

## For Mohit (WP1)

The bridge speaks a small WebSocket protocol ([PROTOCOL.md](PROTOCOL.md)). To put the real ADK `run_live` agent behind
the UI, either add a backend class in `backends.py` (same `run(inbox)` shape as `GeminiLiveBackend`) or serve the same
protocol from your own bridge and point the simulator at it with `--bridge ws://…/ws/call`. The call result must use
the shared contract (WORK_SPLIT §1).

## For Raj (WP2)

`standin_agent.py` calls `app.tools.<name>` when that module exists (`get_policy_facts`, `verify_soft`,
`record_belief`, `free_look_status`, `book_callback`, `evaluate_rules`), so your tools and rules replace the
placeholders without UI changes. Product facts in the stand-in are synthetic (`v0-standin`).

## What is real vs stand-in

| Part | State |
|---|---|
| Browser mic capture, resampling, playback, barge-in flush, latency clock | Real; checked in Chrome with a synthetic mic |
| WebSocket bridge, case-store hand-off, read-only API | Real; covered by `tests/test_wp4.py` |
| Mock agent | **Mock**: tone voice, scripted outcomes, numbers not real |
| Gemini Live agent | **Stand-in** for WP1 with placeholder tools/rules; not yet run with a key on this branch |
