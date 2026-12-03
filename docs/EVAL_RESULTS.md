# Evaluation results (3 Dec 2026) – measured, with the limits stated

Setup: 8 simulated senior customers (second Gemini Live voice, "persona-mode live"), noise conditions *clean* and *traffic 10 dB*,
agent = ConsentIQ voice agent on Vertex AI, model `gemini-live-2.5-flash-native-audio`, post-call check `gemini-3-flash-preview`.
Calls ran one at a time. **The noisy-kitchen condition was not run.** Raw files: `eval/results/cloud-eval-3` (15 calls),
`eval/results/cloud-eval-4` (4 calls re-run after a fix); these folders are git-ignored.

## What we ran
- Run 1: 15 calls, 13 completed, 2 lost to connection/quota errors.
- The run found a real bug: a customer who believed returns were guaranteed was **not flagged** when the model wrote the
  belief as free text ("8% guaranteed returns") instead of "true". Fixed (rule reads free text; prompt asks for true/false;
  regression test `test_free_text_guaranteed_belief_still_flags`).
- Run 2: the 2 affected personas re-run after the fix (4 calls).

## Combined result (16 calls: 12 from run 1 that were unaffected + 4 re-run)
| Metric | Value |
|---|---|
| Outcome accuracy | 12 / 16 (75%) |
| Dispute recall (customers who should be flagged) | 4 / 6 (67%) |
| False disputes (flagged when they should not be) | 0 / 10 |
| Reply time p50 / p95 | about 3.1 s / 4.1 s (includes the 1.2 s senior pause we leave on purpose) |
| Tokens per call (in / out) | about 54,000 / 2,100 |

## The 4 misses, honestly
- `confused_charges` x2: ended HUMAN_REVIEW instead of CONFUSED (the agent asked for a person: cautious, not wrong-safe-to-ignore).
- `guaranteed_fd` in traffic noise: speech recognition garbled the name, identity check failed, agent booked a callback (HUMAN_REVIEW). Safe, but the dispute was not caught.
- `slow_senior` in clean audio: the simulated customer kept answering with greetings; the agent ended and booked a callback (REFUSED + age rule).
No call was wrongly marked CONFIRMED after the fix. Barge-in (customer interrupts) was detected in 0 of 2 interrupter calls; not claimed as working in the eval.

## Cost (UNVERIFIED prices in `app/data/pricing.json`)
AI cost per call (Gemini only, no phone line): median about Rs 11, mean about Rs 14 (15 priced calls, 0.6 to 5.2 min each).
Telephony price is not set, so the end-to-end Rs/call is **not claimed**. Do not quote Rs 22-45 as validated until the Gemini and
phone prices are verified.

## What to say in the video / submission
"Measured on 16 simulated senior calls (clean and traffic noise): 75% outcome accuracy, 0 false disputes, replies in about 3 seconds.
The evaluation found and fixed a missed-dispute bug. Gemini cost about Rs 11 per call before telephony (prices unverified)."
