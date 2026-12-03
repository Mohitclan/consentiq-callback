# WP3 – Callback Planner, A2A and officer review

Owner: Abdullah (Dev 3). Implements WP3 from [`docs/team/WORK_SPLIT.md`](../../docs/team/WORK_SPLIT.md).

The Planner is an ADK agent used by two kinds of people:
- **Analysts** run RBI ¶85Y post-sale feedback campaigns: pick who to call, send the list to the voice agent, track progress.
- **Officers** (outside sales) review flagged cases and record a decision. The model never decides; code checks who may decide and ADK asks the officer to confirm.

```mermaid
flowchart LR
  A[Analyst / Officer<br/>Gemini Enterprise or adk web] --> P[Callback Planner<br/>ADK agent + tools]
  P -- query_sales / draw_sample --> S[(sales register<br/>synthetic)]
  P -- "A2A message/send {campaign_id, policy_ids[]}<br/>+ push config (token)" --> V[Callback Voice Agent<br/>WP1 – mocked here]
  V -- "A2A push: one artifact per call" --> R[Push receiver<br/>/a2a/push]
  R --> DB[(case store<br/>SQLite now, Firestore later)]
  P -- list_flags / open_case / approve_case<br/>rm_pattern / draft_report / audit_pack --> DB
```

## Tools

| Tool | Who | What |
|---|---|---|
| `query_sales` | analyst | Filter sales by product, dates, age, branch, RM; counts by product and age band |
| `draw_sample` | analyst | Seeded, risk-weighted, reproducible sample; only sales inside the 30-day window; seed + weights logged |
| `start_campaign` | analyst | Sends `{campaign_id, policy_ids[]}` to the voice agent over A2A with a push-notification config |
| `campaign_status` | analyst | Progress and outcomes; pulls the A2A task if pushes are missing |
| `list_flags` | both | Cases needing an officer, confirmed disputes first |
| `open_case` | officer | Identity + independence checks, then shows the evidence |
| `approve_case` | officer | Records `refund_review` / `re_explain_call` / `no_action`; **ADK `require_confirmation`** asks the human to confirm |
| `rm_pattern` | both | Flag rate by RM or branch (coaching signals) |
| `draft_report` | analyst | Half-yearly ¶85Y report draft (Markdown) in `var/reports/` |
| `audit_pack` | both | Per-case JSON + PDF in `var/audit/` |

**Risk weight** = age (60+ ×2, 70+ ×3, 80+ ×4) × product (ULIP/annuity ×1.5) × premium ≥ ₹5 lakh (×1.5) × RM flag rate ≥ 20% (×1.5). Sampling is Efraimidis–Spirakis with `random.Random(seed)`; same seed + same sales gives the same sample.

**Officer rules** (`officer.py`): the signed-in user must map to an officer (`demo_data/officers.json`; local dev may type an `officer_id`, turned off with `CONSENTIQ_STRICT_IDENTITY=1`). Sales staff and the selling RM are refused, as is anyone without `can_decide`. The officer must open the case before deciding. `refund_review` needs a confirmed dispute (live capture and post-call check agree) or an override note. Every step goes into `audit_log`.

## Contracts with the other packages

Defined in [`contracts.py`](contracts.py), matching WORK_SPLIT §1:
- **Planner → voice agent (A2A):** one message with a data part `{campaign_id, policy_ids[]}`, plus `TaskPushNotificationConfig{url, token}`, sent with `return_immediately=True`.
- **Voice agent → planner (A2A push, one artifact per call):** a data part `{policy_id, outcome, beliefs[], quotes[], rule_ids[], latency_ms[], tokens_in, tokens_out}`. Optional fields: `post_call_check{agrees}`, `language`, `callback_booked`. Messages with phone numbers or audio are rejected.
- **Outcomes:** `CONFIRMED, CONFUSED, POSSIBLE_DISPUTE, HUMAN_REVIEW, REFUSED, UNREACHED`. `CONFUSED`, `HUMAN_REVIEW` and `POSSIBLE_DISPUTE` open a case.
- **Case record:** `{case_id, policy_id, outcome, rule_ids, quotes, status: flagged|officer_review|decided, approver, decided_at}` plus `dispute_confirmed, priority, rm_id, branch_id, decision, decision_note`.

**For Mohit (WP1):** to swap the mock for the real voice agent, the real agent must serve an A2A agent card with `push_notifications=true`, accept the data part above, and call `TaskUpdater.add_artifact(parts=[new_data_part(result)])` once per finished call. [`app/voice_mock/server.py`](../voice_mock/server.py) is the reference: about 40 lines of A2A wiring around a fake call.

**For Raj (WP2):** the planner reads `app/data/sales.json` if it exists (falls back to `demo_data/sales.json`). The expected row fields are `policy_id, customer_name, age, product_type (ULIP|ANNUITY|MUTUAL_FUND), product_name, premium_inr, sale_date, rm_id, branch_id, branch_name, language`. The post-call Flash pass should set `post_call_check.agrees` on the call result.

## Run it locally

```bash
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements-dev.txt      # macOS/Linux: .venv/bin/python
.venv/Scripts/python -m pytest -q                                # 9 tests, no API key needed

# terminal 1 – mock voice agent (:8001) + push receiver (:8002)
.venv/Scripts/python scripts/run_local.py
# terminal 2a – the golden path without an LLM (prints every step)
.venv/Scripts/python scripts/demo_cli.py
# terminal 2b – the real agent UI (needs GEMINI_API_KEY in .env, your OWN key)
.venv/Scripts/python -m google.adk.cli web app                   # open http://127.0.0.1:8000, pick "planner"
```

Things to try in `adk web`:
- *"Run callbacks for November sales, customers 60 and above, sample 8."*
- *"Campaign status?"*
- *"Show flagged cases."*
- *"I'm officer OFF-301, open the top case."*
- *"Refund review – customer was told it's FD-like."* ADK then asks you to confirm.
- *"RM patterns."*
- *"Draft the half-yearly report for Jun–Nov 2026."*

Scripted chat check against the real model (prints every tool call): `.venv/Scripts/python scripts/chat_smoke.py`.

**Free tier:** about 5 requests a minute and a small daily cap per model; the agent backs off and retries on 429/503. `gemini-3-flash` ran out after about 20 requests in one day of testing, so the default is `gemini-3.1-flash-lite`. Record the demo on a fresh day's quota, or switch to Vertex AI once the credits arrive.

Settings (env or `.env`): `PLANNER_MODEL` (default `gemini-3.1-flash-lite`), `VOICE_AGENT_URL`, `PUSH_RECEIVER_URL`, `CONSENTIQ_DB`, `CONSENTIQ_OUT`, `CONSENTIQ_SALES`, `CONSENTIQ_TODAY` (pin the date for demos), `CONSENTIQ_STRICT_IDENTITY`.

## What is real vs mocked (say this in the README and the video)

| Part | State |
|---|---|
| Sampling, case store, officer rules, report, audit pack | Real code, covered by tests |
| A2A planner ↔ voice agent (send + push + pull fallback) | Real A2A 1.0 over HTTP (a2a-sdk 1.3), covered by tests |
| Voice agent | **Mock** with scripted outcomes (`voice_mock/mock_calls.json`). Its latency and token numbers are **fake**. |
| Planner LLM conversation | Run end to end with the real model (`scripts/chat_smoke.py`) on 28 Nov 2026: analyst and officer golden path, confirm step, override-reason rule |
| Agent Runtime deploy + Gemini Enterprise registration | Scripts written in `scripts/`, **untested**: needs the credits and Gemini Enterprise access. Fallback is `adk web` |
| Case store in the cloud | SQLite now; must move to Firestore before the planner (Agent Runtime) and receiver (Cloud Run) are deployed apart |
| Data | Synthetic only |
