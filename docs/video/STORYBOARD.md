# Demo video storyboard (1:45 target, hard cap 2:00)

Follows the golden path in the root README §5. Record on a fresh day's Gemini quota (or Vertex AI once credits land).
Screen: 1920×1080, browser zoom 110%, dark mode off, notifications off. Customer = Raj (slow Hinglish), traffic noise
playing from a phone speaker next to the mic.

**Rule for every number on screen:** only measured values from a real (non-mock) run, with N and conditions in the
caption. Fill the `[…]` slots from `eval/results/<run>/report.md` on the day. Never show a MOCK run's numbers.

| # | Time | Screen | Voice-over / on-screen text | Proves |
|---|---|---|---|---|
| 1 | 0:00–0:10 | Title card: "ConsentIQ Callback" + RBI/2026-27/115 ¶85Y clip | VO: "From 1 January 2027 every bank must call customers within 30 days of a sale and check they understood it." | Why now |
| 2 | 0:10–0:22 | Gemini Enterprise (fallback: `adk web`) → Planner: *"Run callbacks for November sales, customers 60 and above, sample 8."* → sample table with seed | Caption: "Seeded, risk-weighted sample – reproducible" | Planner + audit trail |
| 3 | 0:22–0:27 | Planner: start campaign → "sent over A2A" | Caption: "Planner → Voice agent over A2A" | A2A |
| 4 | 0:27–0:40 | Call screen (`app.ui.server`), customer *Prakash Patel, 61, ULIP*, agent = Gemini Live. Agent: AI disclosure + soft ID (name, product, month – no codes) | Caption: "Says it is an AI · no OTP / account numbers" | Trust + safety |
| 5 | 0:40–0:58 | Raj, slowly, with traffic noise, **interrupts**: *"FD jaisa bola tha… guaranteed…"* → audio stops instantly (barge-in), captions continue | Caption: "Barge-in · Hinglish · traffic noise" | **Jury ask #1** |
| 6 | 0:58–1:15 | Agent corrects from policy facts (tool chip `get_policy_facts`), runs the 3-fact teach-back; Raj answers slowly | Caption: "Corrects only from the policy record · teach-back on 3 facts" | Understanding, not a tick box |
| 7 | 1:15–1:22 | Close: "an officer will call you" + free-look days | Caption: "[N] free-look days left" | Customer outcome |
| 8 | 1:22–1:30 | Latency panel: per-turn bars, p50/p95 | Caption: "Measured this call: p50 [x] ms · p95 [y] ms (browser clock)" | Measured latency |
| 9 | 1:30–1:40 | Cases panel → case with verbatim quote, rule BELIEF_GUARANTEED, "checks agree"; Planner: officer OFF-301 opens case, says *"Refund review – customer was told it's FD-like"*, ADK confirm step | Caption: "Officer decides · the model never approves" | Human in the loop |
| 10 | 1:40–1:50 | Eval table (report.md): dispute recall, false disputes, p50/p95 by clean / traffic 10 dB / kitchen 5 dB + ₹/call vs Exotel | Caption: "[N] simulated calls · [model] · cost ₹[z]/call (WP2)" | **Jury ask #2** |
| 11 | 1:50–1:55 | Architecture strip: Gemini Live · ADK · Agent Runtime · A2A · Gemini Enterprise | "Built with Gemini" | Google stack |

## Shot checklist

- [ ] Fresh DB (`var/` cleared) so the cases panel only shows the demo flow.
- [ ] `CONSENTIQ_TODAY` pinned so "last week" and free-look days match the script.
- [ ] Senior-pacing slider at 1500 ms for Raj's take; mention it in shot 5 if there is time.
- [ ] Two takes of shots 4–7; keep the one with the cleanest barge-in.
- [ ] Captions burned in (judges often watch muted).
- [ ] Upload unlisted (YouTube or Drive, no login needed); check the link in a private window.

## What is real vs mocked (say it in the description)

Synthetic customers and policies; the voice agent shown is [stand-in Gemini Live | WP1 agent]; the phone leg is a
browser call (Exotel in production). Latency excludes the telephony hop.
