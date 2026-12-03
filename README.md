# ConsentIQ Callback — the bank's AI call that checks you understood what you bought

**In 30 seconds.** From **1 Jan 2027** every bank in India must call customers within 30 days of selling them a
financial product and check they understood it (RBI/2026-27/115 ¶85Y). ConsentIQ makes that call with a
**Gemini Live** voice agent in Hindi, English or Hinglish: it says it is an AI, does a soft identity check (no OTP or
account numbers), asks *"What were you told?"*, corrects false beliefs only from the policy record, and asks the
customer to **explain the product back** in their own words. **Rules in code** flag possible mis-selling, a **second
Gemini pass must agree**, and a **human officer decides**. A **Callback Planner** agent (ADK, deployed on Vertex AI Agent
Runtime; Gemini Enterprise registration script included) picks the risk-weighted sample and hands it to the voice agent over **A2A**.

> Team **we build the future** · Mohit Kumar (lead, voice agent) · Raj Gupta (data, rules, cost) · Mohd. Abdullah Meraj
> (planner, A2A, officer flow) · Purab Negi (UI, simulator, video) · PS03 – Customer & Frontline Voice Agents.
> **Measured (1 Dec 2026, real Gemini Live call):** reply latency 2.0–2.7 s including a deliberate 1.2 s senior pause;
> correct outcome + rule; second check agreed. 46 automated tests. All customers and products are synthetic.

```mermaid
flowchart LR
  A[Analyst / Officer<br/>ADK web · Gemini Enterprise next] --> P[Callback Planner<br/>ADK agent · Agent Runtime]
  P -- "A2A: campaign {policy_ids}" --> V[Voice agent service · Cloud Run]
  V -- "Gemini Live (native audio)" --> C((Customer<br/>browser call))
  V -- "tools: policy facts, identity,<br/>beliefs, free-look, call-back" --> T[(Policy records<br/>versioned fact sheets)]
  V -- "post-call check" --> F[Gemini Flash]
  V -- "A2A push: one result per call" --> S[(Case store + audit log)]
  P -- "flags, officer decision,<br/>audit pack, ¶85Y report" --> S
```

| What | Real | Simulated / not yet |
|---|---|---|
| Voice call | Gemini Live speech-to-speech, tools, barge-in, senior pacing, Hinglish | Phone leg is a **browser call** (production: an Indian telephony provider, e.g. Exotel) |
| Decisions | Rules in code + second Gemini pass + human officer with confirm step | — |
| Agents | Planner (ADK) ↔ voice agent over **A2A** (agent card, push notifications) | — |
| Data | Policy records, fact sheets, sales register | **Synthetic** (24 customers, 3 products) |
| Evaluation | Simulator: 8 senior personas, traffic / pressure-cooker noise at 10 & 5 dB | Persona voices are TTS clips or a second Gemini voice |
| Cloud | Cloud Run + Agent Runtime + Gemini Enterprise scripts (`scripts/cloud_setup.sh`) | Case store is SQLite in one Cloud Run instance (production: Firestore / Cloud SQL) |

**Built for a regulated bank:** product details are never said before identity is verified; facts only from the
policy record + fact-sheet version (cited in the audit pack); the model never decides an outcome or approves a
refund; call-back reasons are fixed codes; no audio or phone numbers cross between agents; the selling RM cannot
review their own case. Production checklist: DPDP Act consent and notice, India data residency (asia-south1 / 2),
calling hours and DND scrubbing, TRAI-registered outbound numbers, call recordings in the bank's own storage.

**Run it** (3 commands): see §4 below · **Cloud**: `docs/CLOUD_SETUP.md` · **Demo script**: `docs/DEMO_SCRIPT.md`.

---



> Status (4 Dec 2026): live on Cloud Run (voice agent, A2A, case store) and Vertex AI Agent Runtime (planner).
> Evaluation: 16 simulated senior calls, 75% correct outcome, 0 false disputes, replies ~3 s (`docs/EVAL_RESULTS.md`).

---

## 1. The idea in one paragraph

**ConsentIQ Callback** is a Gemini Live voice agent that runs the **RBI-mandated 30-day post-sale feedback call** for banks. From **1 Jan 2027**, RBI (RBI/2026-27/115, **¶85Y**) requires every bank to seek feedback within 30 days of selling any financial product — via call-backs or surveys by a team independent of sales — to confirm the customer understood its features and risks, with a half-yearly report; **¶85Z**: where mis-selling is established the bank refunds the full amount.
A service-quality analyst starts a campaign by chatting with the planner (ADK web today; a Gemini Enterprise app is the next step); a **Callback Planner** agent (ADK, Agent Runtime) draws a seeded, risk-weighted sample and hands it over **A2A** to a **Callback Voice Agent** (ADK `run_live` + Gemini Live native audio) that calls each customer in Hindi, English or mid-sentence Hinglish. The agent says it is an AI from the bank, does a **soft identity check** (name, product, purchase month — no codes), asks *"What were you told?"*, corrects false beliefs only from the customer's **policy record + verified fact sheet**, and runs a **teach-back** on 3 key facts. **Rules in code** flag a dispute only when the live capture and a post-call Gemini Flash pass agree; an **officer approves a refund review** with an explicit confirmation step (the model never approves). Every case gets an audit pack and feeds the half-yearly report.

**Why this idea:** dated regulatory mandate (clear buyer + "why now"), human story (88-year-old sold an annuity; ₹1 crore IRDAI fine), voice is essential (a spoken teach-back tests understanding — an SMS tick can't), deep Google stack (Gemini Live, ADK, Agent Runtime, A2A, Gemini Enterprise), and it beat 12 alternative ideas in a judged tournament (see `docs/research/Idea_Tournament_75.md`).

**Buyer:** Head of Service Quality / CX (runs the independent call-back cell); sponsor: Chief Compliance Officer.
**Price:** ₹45 per audit-ready case (+ ₹2 lakh/yr platform) vs ₹50–100 for a manual verification call. Modelled cost ₹22–45/call, target ₹15–20 after context compression — **must be measured**.

## 2. Golden-path demo (what the video must show)
1. Analyst starts a callback campaign (Gemini Enterprise or ADK UI) → seeded sample.
2. Web call: agent says it is an AI from the bank, soft identity check.
3. Customer (team member, slow Hinglish, traffic noise) interrupts: *"FD jaisa bola tha, guaranteed…"*
4. Agent corrects from policy facts, runs the 3-fact teach-back, says *"an officer will call you"* + free-look days.
5. Post-call check agrees → case flagged → officer reviews quotes and approves a refund review (identity-checked).
6. Screen shows measured latency and ₹/call.

## 3. Repository map
```
docs/
  submission/        Idea-stage deck v15 (PDF) and the idea-stage form answers
  project-plan/      Prototype project plan PDF (deadlines, owners, risks)
  research/          Idea tournament (how we chose this problem)
  CREDITS.md         How to use the $100 Google Cloud credits (Vertex AI, Cloud Run, Agent Runtime, budget, cost per call)
  EVAL_RESULTS.md    Measured evaluation (16 simulated calls) with its limits
  video/STORYBOARD.md Shot list for the 1–2 min demo video
app/
  voice/             WP1 voice agent (Mohit): ADK run_live + Gemini Live; serves call screen + /ws/call + A2A – app/voice/README.md
  tools/             WP2 tools + rules + cost per call (Raj): get_policy_facts, verify_soft, record_belief, free_look_status, book_callback, evaluate_rules
  data/              WP2 SYNTHETIC seed data: sales.json (24 sales), policies.json, fact_sheets.json (versioned), pricing.json
  planner/           WP3 Callback Planner (Abdullah): ADK agent, A2A client, push receiver, officer flow, report, audit pack – app/planner/README.md
  ui/                WP4 call screen (Purab): latency + case panels, /ws/call bridge, backends mock / gemini_live stand-in / adk_live – app/ui/README.md
  voice_mock/        MOCK A2A voice agent (scripted outcomes) – used by planner tests only
eval/                WP4 simulator (8 senior personas, traffic/kitchen noise at 10/5 dB) + eval report + cost table – eval/README.md
scripts/             run_local.py (--real-voice), demo_cli.py, deploy_voice_cloud_run.sh, Agent Runtime / Gemini Enterprise scripts
tests/               pytest: units + end-to-end over real A2A (no API key needed)
prototype/
  spike/             Gemini Live latency + tool-call spike (synthetic Hinglish clips, clean + 10/5 dB noise)
  .env.example       copy to .env and add YOUR OWN Gemini API key (never commit .env)
```

## 4. How to run

**Setup once** (Python 3.12+):
```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
cp prototype/.env.example .env        # put YOUR OWN key: GEMINI_API_KEY=...  (or the 3 Vertex AI lines – docs/CREDITS.md)
.venv/bin/python -m pytest -q         # 40 tests, no key needed
```
**Everything (voice agent + planner receiver)**
```bash
.venv/bin/python scripts/run_local.py --real-voice   # http://127.0.0.1:8001 call screen · A2A agent · push receiver :8002
```
Open http://127.0.0.1:8001 → pick a customer → **Start call** → talk (simple guided page; the real ADK agent is used automatically when a key is set).
Bank staff / demo video: http://127.0.0.1:8001/console (latency, tools, ledger, backend choice, pacing slider).
**Planner / officer (Gemini Enterprise fallback)**: in another terminal `.venv/bin/adk web app` → pick `planner` →
"draw a sample of 60+ customers and start a campaign" → flagged cases → "open case … as OFF-301" → decide.
Campaign calls are answered by simulated customers (`VOICE_CHANNEL=auto`) or by you on the call screen (`VOICE_CHANNEL=web`).

**Eval + cost (jury asks)**
```bash
.venv/bin/python eval/simulator.py --backend adk_live              # 8 personas × clean/traffic10/kitchen5 → report.md + cost_report.md
.venv/bin/python -m app.tools.cost var/calls                       # ₹/call for calls made on the call screen
```
Before quoting ₹: check `app/data/pricing.json` against the official price pages, set `verified: true`, add the Exotel ₹/min quote.

**Offline (no key)**: everything above works with the `mock` backend; results are labelled MOCK and must not be quoted.
**Cloud (credits)**: `scripts/deploy_voice_cloud_run.sh`, then `scripts/deploy_agent_runtime.sh` – see `docs/CREDITS.md`.

**Latency spike / deck**: `prototype/spike/` (see `prototype/.env.example`) and `tools/deck/build.sh` (paths are absolute to the
original laptop – update `T=`, `SK=`, `TPL=` first).
