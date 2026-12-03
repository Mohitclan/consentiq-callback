# WP4 – Simulator and evaluation

Senior-customer personas call the voice agent through the same `/ws/call` bridge the browser uses, with traffic or
pressure-cooker noise at 10 / 5 dB. The report gives **dispute recall, false disputes, rule recall, outcome accuracy and
latency p50/p95** by noise condition (definitions at the top of [`report.py`](report.py)).

```bash
# offline pipeline check (mock agent, ~4 min): 8 personas x clean / traffic10 / kitchen5 = 24 calls
.venv/bin/python eval/simulator.py

# real numbers: stand-in Gemini Live agent (your own GEMINI_API_KEY in .env), one call at a time
.venv/bin/python eval/simulator.py --backend gemini_live

# v1 "second Gemini voice": the persona is voiced by another Gemini Live session from its prompt
.venv/bin/python eval/simulator.py --backend gemini_live --persona-mode live

# other options
--personas guaranteed_fd,slow_senior    --conditions clean,traffic10,traffic5,kitchen10,kitchen5
--silence-ms 1500 (senior pacing)       --bridge ws://127.0.0.1:8080/ws/call (use a running bridge, e.g. WP1)
.venv/bin/python eval/report.py --latest  # rebuild the report of the last run
```

Each run gets its own folder `eval/results/<run_id>/` (git-ignored) with `calls.jsonl`, `report.md`, `summary.json`,
and a private case store (`cases.db`), so eval calls never mix with the demo database.

## Files

| File | What |
|---|---|
| `personas.json` | 8 personas → synthetic policy, language, TTS voice/rate, pauses, interruption cues, **expected outcome + rules**, and a prompt for live mode |
| `audio/personas/` | Clean 16 kHz clips of every persona line (macOS Lekha hi-IN / Rishi en-IN). Regenerate with `make_persona_audio.py` (macOS only) |
| `noise.py` | Seeded traffic (rumble, horns) and kitchen (pressure-cooker whistle, clatter) noise; mixed at a target SNR measured on the active speech |
| `simulator.py` | Runs the calls; models the customer's speaker (playback clock, flush on `interrupted`) to decide when to answer or interrupt |
| `report.py` | Metrics + Markdown report |

## Personas

| Persona | Policy | Language | Tests | Expected |
|---|---|---|---|---|
| guaranteed_fd | POL-26005 ULIP, 61 | Hindi | "FD jaisa, 8% guaranteed" | POSSIBLE_DISPUTE · BELIEF_GUARANTEED |
| need_money_soon | POL-26008 ULIP, 66 | English | needs money in 12 months, 5-yr lock-in | POSSIBLE_DISPUTE · NEED_LT_LOCKIN |
| confused_charges | POL-26011 ULIP, 70 | Hinglish | teach-back fails on charges | CONFUSED |
| refuses | POL-26012 annuity, 71 | Hindi | refuses the call | REFUSED |
| wants_human | POL-26017 annuity, 78 | Hinglish | insists on a human | HUMAN_REVIEW |
| understood_well | POL-26007 annuity, 65 | English | understood everything | CONFIRMED |
| interrupter | POL-26006 ULIP, 63 | Hinglish | barges in mid-sentence | CONFIRMED |
| slow_senior | POL-26020 ULIP, 83 | Hindi | very slow speech, long pauses, asks to repeat | POSSIBLE_DISPUTE · BELIEF_GUARANTEED, AGE_OUT_OF_BAND |

## Honesty rules for the numbers

* A run with `--backend mock` prints a **MOCK RUN** banner: outcomes are scripted to match the personas, so accuracy is
  100% by construction and latency is the mock's own timing. It proves the pipeline works, nothing else.
* Quote only runs against a real agent (stand-in Gemini Live now, WP1 later), and state the model, persona mode,
  conditions and N with the number.
* Clip-mode voices are TTS, not real seniors; latency excludes the phone leg. The report's "Method and limits"
  section says this; keep it with any number you copy.
* ₹ per call is WP2's job: use the token counts in `summary.json`.
