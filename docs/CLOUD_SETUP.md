# Cloud setup – your steps (about 45 minutes, most of it waiting)

Everything is scripted except the parts that need **your Google login, billing and terms acceptance**.
Use your **personal** Google account and project (hackathon rule: no company accounts).

## 0. Credits are on a teammate's Google account? (easiest: they add you, you deploy)
The teammate does only this, in a browser, ~5 min – no code, no terminal:
1. console.cloud.google.com → **New project** `consentiq-demo` → Billing → link the billing account with the $100
   credits → Budgets & alerts → $100 budget.
2. **IAM & Admin → IAM → Grant access** → New principal: *your personal Gmail* → Role: **Owner** → Save.
3. Send you the **Project ID**.
Then you do steps 2–5 below from your own laptop with your own login; usage is billed to their project's credits.
(If Gemini Enterprise asks for billing permission when starting the trial, the teammate clicks that one button.)

## 1. Project + credits (Google Cloud console, 10 min) – YOU
1. console.cloud.google.com → project picker → **New project** → name `consentiq-demo` → note the **Project ID**.
2. **Billing** → link the billing account that holds the $100 credits to this project.
   Billing → **Credits** must show the $100 and its expiry date.
3. **Billing → Budgets & alerts → Create budget**: $100, alerts at 25 / 50 / 75 / 90 %. (Alerts email you; they don't stop spend.)

## 2. Sign in from the terminal (3 min) – YOU (opens your browser)
```bash
gcloud auth login
```
```bash
gcloud auth application-default login
```
```bash
gcloud config set project YOUR_PROJECT_ID
```
```bash
gcloud auth application-default set-quota-project YOUR_PROJECT_ID
```

## 3. Deploy everything with one command (15–20 min, mostly building) – script
```bash
cd ~/Desktop/gemhack && export GOOGLE_CLOUD_PROJECT=YOUR_PROJECT_ID && bash scripts/cloud_setup.sh
```
It enables the APIs, picks a Gemini Live model that works on your Vertex project, deploys the **voice service to Cloud
Run** (call page, A2A voice agent, push receiver, shared case store) and the **planner to Agent Runtime**, and prints the
URLs. URLs and the internal store token are saved in `.cloud.env` (git-ignored — never commit or share it).
If it asks to create an Artifact Registry repository or to enable an API, answer **y**.

`cloud_setup.sh` first runs `scripts/cloud_preflight.sh`, which refuses company Google accounts and checks billing is linked.
After deploy, `bash scripts/cloud_smoke.sh` checks health, agent card and store auth. Use `--no-launch-browser` for both
logins (incognito window, personal Gmail, tick Select all). After Demo Day: `bash scripts/cloud_teardown.sh`.

Check: open the printed call-page URL **on your phone**, choose a customer, Answer, talk.

## 4. Gemini Enterprise (15 min) – YOU (needs a Gemini Enterprise trial/edition on this project)
1. Console → search **Gemini Enterprise** → start the free trial if offered → **Create app** (any name, e.g.
   `ConsentIQ`) → note the **app ID**.
2. Let Gemini Enterprise call your agent (one command):
   ```bash
   gcloud projects add-iam-policy-binding YOUR_PROJECT_ID --member="serviceAccount:service-$(gcloud projects describe YOUR_PROJECT_ID --format='value(projectNumber)')@gcp-sa-discoveryengine.iam.gserviceaccount.com" --role=roles/aiplatform.user
   ```
3. Add the planner to the app – either in the console (**Agents → Add agent → Custom agent via Agent Engine** → pick
   the reasoning engine printed in step 3), or with the script:
   ```bash
   cd ~/Desktop/gemhack && source .cloud.env && PROJECT_ID=YOUR_PROJECT_ID PROJECT_NUMBER=$(gcloud projects describe YOUR_PROJECT_ID --format='value(projectNumber)') GE_APP_ID=YOUR_APP_ID REASONING_ENGINE=$REASONING_ENGINE bash scripts/register_gemini_enterprise.sh
   ```
4. Open the Gemini Enterprise app → Agents → **ConsentIQ Callback Planner** → *"Run callbacks for November sales,
   customers 60 and above, sample 3."* → the call page on your phone rings → answer → back in Gemini Enterprise:
   *"Show flagged cases"*, *"I'm officer OFF-301, open the top case"*, *"Refund review – customer was told it's FD-like"*.
   This is the scene for the video.

If Gemini Enterprise access is not available on your account by Thursday: use `adk web app` locally for the
planner scenes and say so in the submission ("Gemini Enterprise registration script included; ADK web UI shown").

## 5. Use the credits locally too (2 min) – YOU
Replace the key line in `~/Desktop/gemhack/.env` with:
```
GOOGLE_GENAI_USE_VERTEXAI=TRUE
GOOGLE_CLOUD_PROJECT=YOUR_PROJECT_ID
GOOGLE_CLOUD_LOCATION=us-central1
VOICE_LIVE_MODEL=<the model step 3 printed>
```
Then the 24-call evaluation (≈ 25–40 min, a few dollars):
```bash
cd ~/Desktop/gemhack && .venv/bin/python eval/simulator.py --backend adk_live --persona-mode live
```
Report: `eval/results/<run>/report.md` and `cost_report.md` → numbers for the video and README.

## 6. Costs and clean-up
- The voice service keeps **one instance always on** (so calls start instantly): roughly $1.5–2.5 a day — check
  **Billing → Reports** after the first day. Gemini calls are a few cents each.
- After Demo Day (19 Dec) delete everything:
  ```bash
  gcloud run services delete consentiq-voice --region us-central1
  ```
  and delete the Agent Runtime engine in the console (Vertex AI → Agent Engine).

## Troubleshooting
| Problem | Fix |
|---|---|
| `check_live_models.py` finds no model on Vertex | Run `LIVE_CANDIDATES=gemini-live-2.5-flash-native-audio python scripts/check_live_models.py` to see the error; quota or region – try `GOOGLE_CLOUD_LOCATION=us-east4`; or deploy with your API key (ask) |
| Cloud Build permission error | Wait 2 minutes after enabling APIs and re-run `cloud_setup.sh` (it is safe to re-run) |
| Planner deploy fails | Send the last 30 lines of `.cloud_planner_deploy.log` |
| Phone shows "Microphone is blocked" | The Cloud Run URL is https, so mic works – allow it in the browser's site settings |
