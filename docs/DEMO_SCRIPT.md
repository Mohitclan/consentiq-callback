# Demo video – exact script, recording steps and submission

Target **1:50** (official limit 1–2 min; check the dashboard). Narrator = Mohit (voice-over, recorded separately).
Customer = a teammate (Raj or Purab) on a headset, slow Hinglish. Everything on screen is real and unedited inside the call.

## A. One-time setup (day before)
1. Fresh quota: record on a **new day** (free key resets) or switch `.env` to Vertex AI credits (docs/CREDITS.md).
2. Install **OBS Studio** (free). Scene "Demo": source *macOS Screen Capture* → Chrome window (captures the AI's voice
   too) + source *Audio Input Capture* → the narrator/customer mic. Output 1920×1080, 30 fps, MP4.
3. Chrome: one window 1440×900, zoom 110%, light theme, bookmarks bar hidden, macOS Focus on (no notifications).
4. Clean state:
   ```bash
   cd ~/Desktop/gemhack && rm -rf var/ && VOICE_CHANNEL=web VOICE_WEB_WAIT_S=60 .venv/bin/python scripts/run_local.py --real-voice
   ```
   (`VOICE_CHANNEL=web` = campaign calls ring the browser and wait for a person; extra customers time out after 60 s.)
5. Second terminal (planner / officer UI): `cd ~/Desktop/gemhack && .venv/bin/adk web app` → open the URL → pick
   **planner**. (If Gemini Enterprise registration is done by then, use Gemini Enterprise instead — better score.)
6. Do **one full rehearsal call**, then `rm -rf var/` again and restart before recording.

## B. Shot list with exact words

| # | Time | On screen | Narrator (voice-over) | Caption |
|---|---|---|---|---|
| 1 | 0:00–0:09 | Title card "ConsentIQ Callback" + line from RBI/2026-27/115 ¶85Y | "From 1 January 2027, every bank in India must call customers within 30 days of a sale and check they understood what they bought." | RBI ¶85Y · effective 1 Jan 2027 |
| 2 | 0:09–0:20 | Planner (Gemini Enterprise / adk web). Type: *"Run callbacks for November sales, customers 60 and above, sample 3."* → sample table → "campaign sent" | "Our Callback Planner agent picks a risk-weighted sample and hands it to the voice agent over A2A." | Planner agent → A2A → Voice agent |
| 3 | 0:20–0:26 | Call page rings by itself: "Your Bank · Campaign CMP-… started by the Callback Planner" → click **Answer** | "The customer's phone rings." | — |
| 4 | 0:26–1:12 | **Live call, no cuts.** Right panel fills in as it happens. | (no narration – let the call play) | see below |
| 5 | 1:12–1:22 | Result screen: "The product may have been mis-sold", quotes, rules, "Second check: Agrees", reply time | "Rules in code decide. A second Gemini pass re-reads the call and must agree." | Rules in code · 2 checks agree |
| 6 | 1:22–1:36 | Planner: *"I'm officer OFF-301, show flagged cases and open the top one."* → *"Refund review – customer was told it's FD-like."* → confirm | "An officer reviews the evidence and decides. The AI never approves a refund." | Human officer decides |
| 7 | 1:36–1:50 | Numbers slide: reply time p50/p95, dispute recall on N simulated calls with traffic and kitchen noise, ₹ per call vs ₹50–100 manual call; logos Gemini Live · ADK · A2A · Gemini Enterprise | "Every customer actually understands what they bought – at about ₹[x] a call." | Measured on [N] calls |

**Shot 4 – what the customer says (Hinglish, slowly):**
1. AI introduces itself → *"Haan ji, boliye, abhi baat kar sakta hoon."*
2. AI asks name/product/month → *"Main Prakash Patel… November mein ULIP liya tha."*  → ✓ Identity appears
3. AI: "What were you told?" → *"RM ne bola tha… FD jaisa hai, aath percent guaranteed."* → red belief card appears
4. While the AI is explaining, **interrupt**: *"Ek minute — matlab guaranteed nahi hai?"* → AI stops instantly and answers
5. Teach-back answers: returns *"Market ke hisaab se, guaranteed nahi."* · lock-in *"Paanch saal."* · charges *"Kuch charges katte hain."* → ✓ ✓ ✓
6. AI books the officer call-back and says goodbye.
(If the planner rang a different customer, follow the "Your role" box on the right — it says what to say.)

Captions during shot 4 (add in editing): "Says it is an AI" → "No OTP / PAN / account number" → "Customer interrupts – AI stops" → "Corrects only from the policy record" → "Teach-back in the customer's own words".

## C. Editing (CapCut or iMovie, ~1 hour)
- Record shots 1–7 separately (2 takes of shot 4, keep the cleaner one). Cut dead air *between* shots only.
- Auto-captions on (English + keep Hinglish as spoken), burn them in. Background music very low or none.
- Export 1080p MP4, under 2:00. Watch once on a phone with sound off — it must still make sense.
- Upload to YouTube as **Unlisted** (or Google Drive, "Anyone with the link"). Open the link in a private window to check.

## D. Submitting (Hack2skill dashboard → Build with Gemini → Prototype submission)
Fill exactly what the form asks; have these ready:
1. **Demo video link** (unlisted YouTube/Drive).
2. **GitHub repository link** – github.com/Mohitclan/gemhack. The repo is private: either make it public for judging
   (no keys are in it – `.env` is ignored) or give access to the account the form names.
3. **Live prototype link** (if asked): Cloud Run URL from `scripts/deploy_voice_cloud_run.sh`, else write
   "runs locally – see README, 3 commands".
4. **Short description / what's built / tech used** – reuse README §1 and app/voice/README.md (first real call numbers).
5. Team details exactly as registered. Submit **by Fri 4 Dec, 9 PM** (official close 6 Dec – confirm time on dashboard).
6. Screenshot the confirmation page and post it in the team chat.

## E. Day-by-day until submission
| Day | Mohit | Abdullah | Purab | Raj |
|---|---|---|---|---|
| **Tue 1 Dec** | Manual test calls ✓; LinkedIn post 1 | — | — | — |
| **Wed 2 Dec** | Vertex AI on credits; Cloud Run deploy; run 24-call eval | Agent Runtime deploy + **Gemini Enterprise** registration | Record rehearsal, set up OBS | Verify prices in pricing.json, get Exotel ₹/min quote; cost table |
| **Thu 3 Dec** | Fix anything from rehearsal; **freeze 11 PM** | Officer flow in Gemini Enterprise rehearsed | Numbers slide + title card | README numbers filled in |
| **Fri 4 Dec** | Record narration; final check | Fill submission form | Record + edit video; upload | Act as customer; LinkedIn post 2 |
