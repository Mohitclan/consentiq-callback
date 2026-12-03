# Recording the demo video – the plan for Mohit + Purab (updated 3 Dec, cloud version)

Goal: one 1:45 video. Shot list and narration words are in `docs/DEMO_SCRIPT.md` (section B). This page says WHO does WHAT and HOW,
using the live cloud service. Keep it to ONE call on screen; everything else is short.

## Roles
- **Purab = the customer** (quiet room, headset with mic, slow Hinglish) and operates the call page.
- **Mohit = the planner/officer operator and the narrator** (voice-over is recorded AFTER, separately).
- If you sit together: two laptops. If remote: Purab shares nothing; Mohit records the screen where the call page is open
  (the customer can speak into Mohit's mic through a Meet/WhatsApp call is NOT good – avoid it). Simplest: **one laptop, one
  person at a time** – Mohit records, Purab plays the customer on that laptop's headset.

## Setup (20 min, once)
1. Close everything else. Chrome, one window, zoom 110%, bookmarks bar hidden, macOS Focus ON (no notifications).
2. OBS Studio (free). Scene "Demo": **macOS Screen Capture** (display) with *Capture audio* ON (macOS 13+), plus
   **Audio Input Capture** = headset mic. Output 1920x1080, 30 fps, MP4. Do a 10-second test: you must hear the AI voice AND the mic.
3. Terminal: `bash scripts/run_planner_chat.sh`  -> open http://127.0.0.1:8000 -> choose **planner**.
4. Second Chrome window: the call page https://consentiq-voice-2n5p3djyjq-uc.a.run.app (keep it VISIBLE, never behind another window).
5. Side by side: planner chat on the left, call page on the right.
6. **Nobody else uses the voice line while you record** (no evals, no tests): it can hit the quota and the call fails.

## Which customer / call to use
- Best story: **POL-26005** – "Was told it is just like an FD, 8% guaranteed". It ends as "The product may have been mis-sold".
- Campaign scene: ask the planner `Run callbacks for November sales, customers 60 and above, sample 3.` Whoever rings, follow the
  **"Your role"** box on the call page. If the one that rings is not a good story, press Decline; the next one rings (declined = unreached, fine).
- If you want to be sure of POL-26005: skip the campaign for the call itself, pick the first card on the call page, and show the campaign
  scene as a separate short shot (sample + "campaign sent").

## Take plan (about 90 minutes)
1. Rehearsal call (not recorded). Then restart nothing – just continue.
2. **Take A** (record everything in order, shots 2-6). Stop. Watch it.
3. If the call was good, keep it. If not, **Take B** (only shot 4, the call). Max 3 takes – each call costs credits and quota.
4. Shot 1 (title) and shot 7 (numbers slide) are made in editing, not recorded live.
5. Record the **voice-over** last, from the text in DEMO_SCRIPT.md: quiet room, slow, ~140 words a minute.

## Customer lines for POL-26005 (Purab, slowly, pause after each sentence)
1. AI introduces itself -> "Haan ji, boliye, abhi baat kar sakta hoon."
2. Name/product/month -> "Main Prakash Patel. November mein ULIP liya tha."
3. "What were you told?" -> "Manager ne bola tha, FD jaisa hai, aath percent guaranteed."
4. While the AI explains, interrupt: "Ek minute... matlab guaranteed nahi hai?"
5. Teach-back -> "Market ke hisaab se, guaranteed nahi." / "Paanch saal ka lock-in." / "Kuch charges katte hain."
6. Close -> "Haan, samajh gaya. Dhanyavaad."
(Use the name shown on the card if it differs.) Do NOT say real phone numbers, OTPs or account numbers.

## If something goes wrong during a take
- Error banner / no answer for 10+ seconds: press Hang up, wait 1 minute, retry. The agent now retries short Google hiccups by itself.
- Call page does not ring in the campaign: click once on the page window (it checks the queue when focused).
- Do not re-record by calling many times in a row: wait 1-2 minutes between takes.

## After recording
Edit in CapCut/iMovie: cut dead air between shots only, burn in captions, voice-over on shots 1,2,3,5,6,7, none during the call.
Export MP4 1080p under 2:00. Upload to YouTube as **Unlisted**, open it in a private window, then paste the link in the form.
