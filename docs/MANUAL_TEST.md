# Manual test guide – ConsentIQ Callback

How to try the prototype yourself, what to say, and what should happen. About 30 minutes.
**Budget:** each test call uses one Gemini Live session from the free key (~10 left on 1 Dec). The 5 calls below are
enough; run bigger tests on the Google Cloud credits.

---

## 0. Before you start (2 min)

1. Server running? Open http://127.0.0.1:8001. If it doesn't load, in a terminal:
   ```bash
   cd ~/Desktop/gemhack && .venv/bin/python scripts/run_local.py --real-voice
   ```
2. Use **Google Chrome** (the browser inside the Claude app blocks the microphone).
3. Use **headphones** if you can (otherwise the AI can hear itself through your speakers).
4. The page must **not** show the yellow "Demo mode" box. If it does, the key in `.env` is missing → restart the server.

## 1. How one test call works

1. On http://127.0.0.1:8001 choose a customer card → **Be this customer**.
2. The phone rings ("Your Bank is calling") → press **Answer** → Chrome asks for the microphone → **Allow**.
3. The AI speaks first. When the status says **"Your turn — speak any time"**, answer. Speak normally; after you
   stop, the AI waits ~1.2 s (1.5 s for 75+ customers) and then replies.
4. The grey box at the top tells you who you are and what to say. The bar shows the step: Hello → Is it you? →
   What were you told? → Say it back → Goodbye.
5. The AI ends the call itself (or press **Hang up**). The result screen shows the outcome in one sentence.

## 2. The five test calls

For each call, write the result in the table in section 4.

### Test 1 – Mis-sold: "like an FD, guaranteed" (the golden path)
Customer: **Prakash Patel**, 61, ULIP, bought in **November**.
| When the AI… | You say |
|---|---|
| asks if now is a good time | "Haan ji, boliye." |
| asks your name / product / month | "Main Prakash Patel, November mein ULIP liya tha." |
| asks what you were told | "RM ne bola tha FD jaisa hai, aath percent guaranteed milega." |
| corrects you and asks you to say it back | Returns: "Achha, market ke hisaab se hai, guaranteed nahi." · Lock-in: "Paanch saal." · Charges: "Kuch charges katte hain." |

**Expected:** red result "The product may have been mis-sold" · quotes show your FD sentence · officer call-back booked.
**Check:** the AI corrected you using the policy facts (market-linked, 5-year lock-in) and did not promise a refund.

### Test 2 – Interrupt the AI (jury ask #1: interruptions)
Same customer (Prakash Patel) or **Asha Singh**. While the AI is in the middle of a long sentence, **talk over it**:
"Ek minute, ek minute — guaranteed hai ya nahi?"
**Expected:** the AI's voice **stops within about a second** and it answers your question instead of finishing its sentence.

### Test 3 – Slow senior with long pauses (jury ask #1: senior pacing)
Customer: **Shanti Joshi**, 83, ULIP, bought in **August**. Speak **slowly, with pauses in the middle of sentences**:
"Haan… main… Shanti Joshi… August mein… policy li thi." Ask it to repeat once: "Kya? Phir se boliye."
**Expected:** the AI does **not** cut in during your short pauses, repeats slowly when asked. Result: human review
(83-year-old sold a ULIP → age outside the product band) or mis-sold if you also say "FD jaisa guaranteed".

### Test 4 – Customer understood well (no false alarm)
Customer: **Suresh Rao**, 65, pension plan (annuity), **November**, English. Say: fixed pension for life, the money is
not paid back as a lump sum, charges are built into the rate.
**Expected:** green "The customer understood the product". This checks the agent does **not** flag a good sale.

### Test 5 – Asks for a human / refuses
Customer: **Dinesh Patel**, 78 → keep saying "Mujhe kisi insaan se baat karni hai." **Expected:** "A bank officer will
call the customer". (Or pick any customer and say "Abhi time nahi hai, baad mein" → "The customer did not want to talk now".)

## 3. Where to see the details (bank staff view)

- http://127.0.0.1:8001/console → **Ledger** (top right) lists every call: outcome, rule fired, quotes, latency, tokens.
- Each flagged call becomes a **case** for an officer. Officer flow (needs a second terminal, uses the text quota):
  ```bash
  cd ~/Desktop/gemhack && .venv/bin/adk web app
  ```
  Open the printed URL → pick **planner** → type: *"Show flagged cases"* → *"I'm officer OFF-301, open the top case"*
  → *"Refund review – customer was told it's FD-like"* → confirm. Then *"Make the audit pack for that case"*.
- Raw call files: `var/calls/*.json`. Cost of your calls: `.venv/bin/python -m app.tools.cost var/calls`.

## 4. Results sheet (fill in while testing)

| # | Test | Outcome shown | As expected? | Reply felt fast? (s) | Interrupt worked? | Notes (anything odd the AI said) |
|---|---|---|---|---|---|---|
| 1 | FD / guaranteed | | | | | |
| 2 | Interrupt | | | | | |
| 3 | Slow senior | | | | | |
| 4 | Understood well | | | | | |
| 5 | Human / refuse | | | | | |

Also note: did the AI ever ask for OTP, PAN or account number? (It must **never** do that.) Did it ever invent a fact
not in the policy (e.g. a return %)? Did it say it is an AI at the start?

## 5. If something goes wrong

| What you see | Fix |
|---|---|
| "Microphone is blocked" | Click the mic/camera icon in Chrome's address bar → Allow → press Go back → try again |
| Yellow "Demo mode" box | `.env` has no key → add `GEMINI_API_KEY=...`, restart the server |
| AI never replies after you speak | Speak a bit louder/closer to the mic (our speech detector ignores very quiet audio), or set `VOICE_VAD_DBFS=-48` in `.env` and restart |
| AI cuts you off while you pause | Pick a 75+ customer (1.5 s pause), or call from http://127.0.0.1:8001/console and raise the pacing slider (e.g. 1800 ms) |
| AI hears itself / talks to itself | Use headphones |
| Error "quota" / "429" / "session closed" | Free-key limit reached → wait (daily reset) or switch to Vertex AI credits (docs/CREDITS.md) |
| Page doesn't load | Server stopped → run the command in section 0 |

## 6. Automated tests (no microphone, no key needed)

```bash
cd ~/Desktop/gemhack && .venv/bin/python -m pytest -q          # 43 tests, ~80 s
.venv/bin/python eval/simulator.py --personas guaranteed_fd --conditions clean --backend adk_live   # 1 real call, simulated customer voice
.venv/bin/python eval/simulator.py --backend adk_live            # full eval: 8 personas × 3 noise levels = 24 calls (use credits)
```
