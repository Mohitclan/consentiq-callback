# Idea tournament – target 75/90 (23 Nov 2026)

## Diagnosis

# Why ConsentIQ is stuck at 62-70/90

## 1. What the scores show

Weighted totals across the rounds:

| Round | Judge A | Judge B | Judge C | Mean |
|---|---|---|---|---|
| v5 | 61.5 | 65.3 | 60.5 | 62.4 |
| v6 | 65.8 | 69.5 | 66.5 | 67.3 |
| v7 | 64.0 | 69.5 | 65.3 | 66.3 |

- **Execution has never gone above 7.0 from any judge.** It carries 25% of the weight, so it caps the total on its own.
- **Gemini Enterprise (GE) also stops at 7-8.**
- **The plateau is real.** The deck improved from v6 to v7, but the scores didn't rise. What the judges complained about changed, though:
  - v5: internal contradictions (audio retention, the model able to trigger release).
  - v6: logic gaps (where the pitch claims come from, A2A being muddled).
  - v7: "no field evidence, no named buyer, scope is too heavy, the regulatory and money flow is risky."
- **That pattern is the signature of a ceiling.** Once the deck errors are fixed, judges score the idea and the missing proof, and neither is in the slides.
- **The arithmetic:** 8.0 on every line gives 72/90. Reaching 75 needs an average of about 8.33, so at least two lines must be 8.5 or higher. The best judge so far (8, 8, 7, 8) would need Execution at 8.5 and one more line at 8.5.

## 2. Causes

### (a) Ceilings inherent to the idea

1. **Regulated BFSI domain invites expert doubt.** Every round, a judge challenged the regulation itself: RBI vs IRDAI jurisdiction, PIVC staying the insurer's duty, insurer co-funding read as extra commission, the 20% affordability threshold, mutual funds falling under SEBI. Each fix exposes a new nuance. A compliance product is judged on legal precision, and a 2-week team cannot win that argument on slides.
2. **Buyer and adoption friction.** The RM is paid to sell, and the tool adds 3-5 minutes and can block the sale. The buyer (bank compliance) is a role, not a person. The payback depends on an unknown mis-sale rate (1 in 400-1,000). Judges score Impact at 7-8 because the value is plausible but not felt.
3. **GE is peripheral, and A2A looks ceremonial.** GE chats are started by the user. So the officer has to be alerted by Pub/Sub and then ask "show pending holds". Hold state has to sit in Firestore anyway, so "why A2A at all?" comes up every round. A GE capability built from a side console plus a trial licence will not reach 8.5 from a Google architect.
4. **The scope is inherently wide.** It needs Live, ADK, Flash grading, the state machine, A2A, Agent Runtime, GE, KMS and Pub/Sub just to be complete. Every judge flags 2-week feasibility, which pins Execution at 7.
5. **Weak fit with Gemini Live's limits.**
   - No diarization, so the "second voice" claim was not credible.
   - No confidence signal, which made the hand-off triggers fuzzy.
   - Live inference in us-central1 while bank customer audio is meant to stay in India.
   - Context is re-billed every turn, so the cost model is shaky.

   The idea leans on exactly the capabilities Live lacks.
6. **No "wow" moment.** The best demo moment is a polite hold. There is no visible physical or business action, no live data, no surprise. Innovation and presentation stays around 7-8.

### (b) Ceilings caused by the deck (fixable, worth about +1-2 points)

- The wireframe dialogue is still English. Code-switching, a spoken correction and a teach-back turn are only tags.
- The architecture diagram leaves out the Flash grader, KMS, Bucket Lock, Pub/Sub and the officer, and draws stretch items as core boxes.
- The insights bonus is shown as a headline feature but is marked Stretch on slide 8.
- Dense slides 2, 7 and 10.
- A generic team name.
- The latency target is p50 only.
- The "DPDP: stored in India" wording sits uneasily next to processing in us-central1.

v8 already fixed the payback maths, the regulator wording, the Chirp transcript and the vague hand-off triggers. Those fixes were worth points but cannot lift Execution or GE past about 7.5.

### (c) Things only real-world work fixes

These were flagged by all three judges in v7, and no deck edit can satisfy them:

- Quotes from field interviews: RMs, a compliance head, a senior customer.
- One named buyer signal, such as a pilot or a letter of intent (LOI).
- A measured latency, cost per check and grader agreement from a working prototype, instead of targets.
- A video showing a real Hindi/Hinglish barge-in with noise.

## 3. What an 8.5+ idea needs, by judge

### Google Cloud architect (Gemini Enterprise 25% and Execution 25%)

- Voice is the product, not a step inside a branch workflow. Live function calls trigger real backend actions, are confirmed aloud, and work within Live's limits: no diarization needed, no claims about legal-grade evidence, and tolerant of latency.
- **GE is central and used in its natural direction.** Employees start the conversation in GE (the voice or knowledge agent for staff) and get grounded answers from Vertex AI Search over company documents. A registered ADK agent then performs actions. GE should not be a side inbox for push alerts.
- A multi-agent boundary with a real reason: a different permission, data domain or owner, plus a long-running A2A task.
- Small enough to ship whole in about 2 weeks: Live, ADK, one GE agent, Firestore and Cloud Run. Measured p50/p95 latency and cost shown on screen.

### Hack2skill screener (Innovation and presentation 20%, PS fit)

- Every PS03 checkbox visible in one demo: Hinglish code-switching, a scripted interruption, a noise clip, an action spoken aloud, human hand-off, a latency chip, and a second channel actually working (phone or WhatsApp), not roadmap.
- A human story on slide 2, one hard impact number, and a 1-2 minute video that lands the wow moment in the first 20 seconds.
- Low risk of controversy: no regulated decision resting on AI judgement.

### Industry judge (Impact 20%)

- A named Indian user with friction that is felt and frequent, and an obvious buyer who already pays for the manual version: call-centre minutes, field-agent hours, dispatch staff.
- An outcome metric the buyer already tracks, such as minutes saved, first-contact resolution or fewer missed visits, with interview quotes.
- No conflict between the user and the person deploying the tool.

## Bottom line

ConsentIQ's realistic ceiling with a perfect deck is about **69-72/90**. Getting past 75 needs (c) real proof plus an idea whose GE role and scope are structurally lighter. In practice that means one of two things:

1. **Pivot** to a voice workflow agent for an unregulated frontline operations domain. Staff start it in GE or from a phone line, it executes actions, and a human approves only the exceptions.
2. **Cut ConsentIQ down** to the desk voice agent plus one GE knowledge-and-action agent. Run 5+ real interviews and record a measured prototype before 3 Dec.


## Round 1 (3 blind Opus judges each)

| Idea | Avg /90 | Shortlist |
|---|---|---|
| ConsentIQ v8 (current deck) | 69.7 | yes, yes, yes |
| MeterMitra: Hinglish voice desk and ops agent for smart-meter complaints | 69 | yes, yes, yes |
| ConsentIQ Callback: the independent 30-day check-back call, run from Gemini Enterprise | 68.6 | yes, yes, yes |
| Badli: fill absentee shifts in 2 minutes from one GE request, with parallel Hindi calls across a company boundary | 67.4 | yes, yes, borderline |
| SuryaSetu: voice-to-portal commissioning agent for PM Surya Ghar installers | 65.4 | yes, yes, borderline |
| AQL Bol: hands-free final inspection for garment export lots, where the inspector speaks and the lot verdict is computed live | 64.1 | borderline, yes, borderline |

## Round 2 – refined top 2

| Idea | Avg /90 |
|---|---|
| MeterMitra: Hinglish voice desk and ops agent for smart-meter complaints (refined) | 70.8 |
| ConsentIQ Callback: the independent 30-day check-back call, run from Gemini Enterprise (refined) | 70.6 |

## All 12 candidates generated

- **ConsentIQ Callback: the independent 30-day check-back call, run from Gemini Enterprise** (PS03 + PS02 (with PS01 knowledge grounding)): From 1 Jan 2027, RBI requires banks to call customers back within 30 days of selling them a third-party product, through a team that does not sell. ConsentIQ Callback lets that team start a campaign from Gemini Enterprise. A Gemini Live phone agent then calls each customer in Hindi or Hinglish, has them explain the product back, finds likely mis-sales in code, tells them how many free-look days are left, and passes disputes to a human officer.
- **ConsentIQ Verify: the pre-issuance call where the customer explains the policy back** (PS03 + PS02): Insurers already pay ₹50–100 for each manual pre-issuance verification call (PIVC). ConsentIQ Verify replaces it with a Gemini Live call in Hindi or Hinglish. The customer explains back who gets the money, what is guaranteed and how much they will pay in total. Code checks those answers against the proposal, and the policy is issued or held for an underwriter, who decides in Gemini Enterprise.
- **Samjhao: Hindi voice copilot for microfinance field officers, with a borrower teach-back and RBI guardrails in code** (PS02 + PS03 (+ PS01 policy grounding)): A microfinance field officer speaks the household's income and existing loans in Hindi, and the loan application fills itself. Code checks RBI's 50% repayment cap and MFIN's lender limits against a credit bureau mock. The borrower then hears the Key Facts Statement and explains it back before the loan can be disbursed, and the branch manager clears any exceptions in Gemini Enterprise.
- **MeterMitra: Hinglish voice desk and ops agent for smart-meter complaints** (PS03 + PS02 (frontline voice agent that hands work to a Gemini Enterprise ops agent; cross-org A2A between DISCOM and meter vendor)): A Gemini Live phone agent handles angry Hinglish smart-meter calls ("bill double ho gaya", "recharge kiya phir bhi light nahi"). It checks the meter data, books the check-meter test or restores supply under deterministic rules, and confirms aloud. DISCOM and AMISP ops staff then ask the Gemini Enterprise app which feeders and meter batches are driving complaints, and approve field campaigns. Those campaigns run as A2A tasks against the meter vendor's own agent.
- **WageSaathi: voice wage-verification for principal employers under the Labour Codes** (PS02 + PS01 (voice workflow automation plus a Gemini Enterprise knowledge and decision agent for HR/IR), with PS03 traits (noisy shop floor, Hinglish)): Contract workers get a 2-minute Hindi voice check after payday ("is mahine kitna aaya, overtime mila?"). Gemini Live captures the answer, and plain code reconciles it against the contractor's wage register and minimum-wage and overtime rules. IR and compliance staff then ask the Gemini Enterprise app which contractors are short-paying, and approve invoice holds. The holds run through an A2A task with Finance's own agent, before a Wistron-style blow-up.
- **SuryaSetu: voice-to-portal commissioning agent for PM Surya Ghar installers** (PS02 + PS03 (field voice workflow plus a Gemini Enterprise ops and knowledge agent)): Rooftop-solar technicians close each PM Surya Ghar job by speaking Hinglish from the ground. Gemini Live checks every portal-mandatory field and books the DISCOM inspection. Installer ops staff then ask the Gemini Enterprise app which jobs are stuck at which DISCOM stage, and approve escalations. Finance's subsidy agent is reached over A2A.
- **ChhatCheck: a voice commissioning agent for PM Surya Ghar rooftop crews** (PS03 (frontline voice agent), combined with PS02 (agentic workflow: the agent files and schedules, it does not just chat)): An installer on a windy rooftop, gloves on, talks to ChhatCheck in Hinglish. It checks the PM Surya Ghar commissioning pack against the official rules as he works, and it won't let the crew climb down until every serial number, photo and document will pass. Then it queues the portal filing and the DISCOM inspection request for the vendor's approval.
- **DwaarPar: a doorstep resolution agent for delivery riders** (PS03 (frontline voice agent), with PS02 actions): Before a rider at a locked gate can mark a parcel 'customer not available', he taps once and speaks. DwaarPar calls the customer on a parallel Gemini Live line, tries to solve it in under 60 seconds (landmark, neighbour hand-over, safe drop, reschedule), and if it still fails, logs a verified attempt with geo, call and voice proof.
- **Muddat: a voice co-driver that keeps e-way bills valid** (PS03 (frontline voice agent for truck drivers), with PS02 workflow automation): A truck driver stuck after a breakdown near Kota says it in Hindi. Muddat works out deterministically that his e-way bill will expire before he reaches Ahmedabad, prepares the Rule 138(10) extension with the right reason code, and gets the transporter's desk to approve it in one tap. That avoids detention and a penalty of 200% of the tax.
- **Pakka: an AI witness that turns a spoken B2B deal into a confirmed purchase order (PO) on the call** (PS02 voice agentic workflow automation + PS03 frontline voice (PS01 knowledge in GE back office)): When two traders agree a deal by phone in Hinglish, either one says 'Pakka, deal likho'. A Gemini Live agent joins the call, reads the terms back, catches a contradiction the traders themselves missed ('Pehle ₹48 bola, phir ₹47.50, kaunsa final?'), gets a spoken 'haan' from each party on that party's own phone line, then sends a PO draft and a deal memo to both on WhatsApp before the call ends.
- **Badli: fill absentee shifts in 2 minutes from one GE request, with parallel Hindi calls across a company boundary** (PS02 voice agentic workflow automation + PS03 frontline voice (GE-initiated)): A shift manager types one line in Gemini Enterprise: 'Night shift Line 3 pe 9 packers short.' The plant's agent sends an A2A task to the staffing agency's agent, which holds the worker phone numbers, and that agent calls 20 standby ('badli') workers in parallel in Hindi. The workers interrupt, negotiate a pickup, accept or decline, and the GE screen fills in live, '9/9 confirmed, ETA 9:40 pm', before the manager finishes his tea.
- **AQL Bol: hands-free final inspection for garment export lots, where the inspector speaks and the lot verdict is computed live** (PS03 frontline voice + PS02 workflow (PS01 grounding on buyer QA manuals)): A QC inspector on a loud Noida export floor holds each garment up to a phone camera and says 'collar pe daag, minor'. Gemini Live checks the defect against the buyer's QA manual and corrects the class when needed ('manual mein front-panel stain major hai'). An AQL counter computed by code ticks on screen. When majors hit the reject number, the agent announces FAIL, puts the shipment on hold, and phones the line supervisor with the rework instruction.

## Refined brief: MeterMitra: Hinglish voice desk and ops agent for smart-meter complaints (refined)

## Target user & setting
- **Product:** MeterMitra, a Hindi/Hinglish voice agent for smart-meter complaints. It does the work: it checks the meter, re-sends the command or books the test, and confirms aloud. It does not just chat.
- **Caller (persona, illustrative only):** "Shanti Devi, 62, Muzaffarpur". She has a prepaid smart meter and a feature phone, and she calls from a noisy street after a recharge leaves her house dark.
- **Why Bihar and not UP:** Bihar has over 84 lakh smart prepaid meters (Bihar energy department, reported Jan 2026). https://www.downtoearth.org.in/energy/smart-meters-promise-power-sector-turnaround-but-data-gaps-skills-consumer-trust-hurdles-remain
  - UPPCL switched about 83 lakh prepaid smart meters to postpaid mode on 6 May 2026, after complaints about excess billing. https://upstox.com/news/business-news/latest-updates/up-govt-rolls-back-smart-prepaid-electricity-meter-system-all-users-shifted-to-postpaid/article-193400/
  - So UP is now a postpaid use case: bill disputes and check meters. Bihar is the prepaid use case: reconnect after recharge. The same agent covers both through a state config.
- **Staff users:**
  - The AMISP's consumer-service desk and field supervisor. AMISP = Advanced Metering Infrastructure Service Provider, the vendor that installs and runs the meters, head-end system (HES) and meter-data system (MDM) under RDSS.
  - The DISCOM's O&M/billing operations manager.
- **Org boundary (one consistent story):**
  - **The AMISP buys and runs the voice desk.** It owns meter data, the HES relay commands and the field crews, so the voice agent calls the AMISP's own MDM/HES tools directly.
  - **The DISCOM owns** billing, tariffs, the recharge ledger and regulated decisions. The voice agent reads the ledger only through a read-only, allow-listed DISCOM billing API.
  - **DISCOM-to-AMISP work requests** go through A2A, as long-running tasks that an AMISP supervisor approves. The DISCOM never sees raw MDM data, only task results.
  - In real contracts the split varies. Our mock follows this split.

## Problem (sourced)
- **Scale:** RDSS had installed about 5.73 crore smart meters by 30 Jun 2026, against a target of about 20-23 crore. https://thesecretariat.in/article/smart-meter-mission-loses-momentum-as-installation-targets-slip ; https://www.impriindia.com/insights/policy-update/revamped-sector-scheme-funding-push/
- **Hard number: complaint handling now has a political cost.**
  - UP moved about 83 lakh prepaid meters back to postpaid after complaints (6 May 2026, source above).
  - UPERC closed an overcharging case only after a ₹32.74 crore consumer refund. https://solarquarter.com/2026/08/31/uperc-closes-smart-meter-overcharging-case-after-inr-32-74-crore-consumer-refund/
  - A prepaid rollout lives or dies on how fast and how fairly meter complaints get resolved.
- **"Recharge done, light nahi aayi" is a known failure:**
  - Kanpur's KESCO raised delayed reconnection after recharge at a Jan 2026 industry forum (Down To Earth, above).
  - A five-day EESL server failure blocked recharges for about 18 lakh Bihar prepaid consumers (Nov 2024). https://patnapress.com/electricity-company-server-failure-disrupts-recharge-for-18-lakh-consumers/
  - Hindi consumer guides now exist just for "recharge kiya, bijli nahi aayi". https://navbharatlive.com/technology/lights-still-off-even-after-recharging-prepaid-smart-meter-file-complaint-1708424.html
- **Bill backlash:** "bill doubled" protests in Gujarat and Kashmir, and negative-balance protests in Saharsa, Bihar. https://english.gujaratsamachar.com/news/gujarat/amped-up-smart-metre-bills-spark-outrage-among-gujarat-consumers ; https://kashmirtimes.com/news/kashmirs-smart-meter-push-consumers-facing-steep-power-bills ; https://www.prabhatkhabar.com/state/bihar/saharsa/smart-meter-protest-consumers-complain
- **Check-meter rule (primary source):** in Rajya Sabha PQ 267 (10 Feb 2025), the Ministry of Power stated that advisories provide check meters "for up to 5% of the Smart meters installed and mandatorily in case of complaints related to Smart meters". https://rsdebate.nic.in/bitstream/123456789/758578/1/PQ_267_10022025_U800_p464_p465.pdf
  - A 2026-27 parliamentary committee report repeated the call for mandatory check meters on complaint. https://dailypioneer.com/news/parliamentary-panel-asks-power-ministry-to-expedite-installation-of-smart-meters
  - This is encoded as rule CM-1.
- **Today's tooling:** the 1912 helpline with touch-tone IVR, WhatsApp/text chatbots, and human agents who check the DISCOM and AMISP systems by hand. https://www.freepressjournal.in/indore/indore-power-consumers-can-now-lodge-complaints-in-20-seconds-without-speaking-to-call-centre-staff ; https://www.tataworld.com/news/openinside/tata-power-ddl-launches-chatbot-roshni-to-enhance-digital-experience-of-consumers
- **Operational friction:**
  - Each call needs a ledger check on the DISCOM side and a relay/HES check on the AMISP side. Routine cases sit in queues or need a truck roll.
  - AMISPs work under 10-year TOTEX contracts and are paid a per-meter-per-month (PMPM) fee with performance/SLA conditions. Slow complaint resolution puts that payment and the rollout at risk. https://energy.prayaspune.org/power-perspectives/balancing-costs-and-benefits-need-for-strengthening-regulatory-frameworks-in-smart-metering

## Why voice is essential
- The people who protest are often older, Hindi-first and on feature phones, with no app and no literacy for forms. The phone line is the channel they already use.
- An angry caller in the dark interrupts. Only native speech-to-speech with barge-in can calm a caller and still finish the task.
- The voice is the thing that acts. One sentence from the caller triggers diagnosis, a relay re-command or a check-meter booking, and the confirmation is spoken back with a ticket ID.

## Solution & how it works
1. **Intake and consent:** a phone call (or web call) reaches the ADK `run_live` agent on Gemini Live native audio. A 6-second pre-recorded consent and purpose notice plays first (DPDP Act 2023).
2. **Identity gate (deterministic, before any account tool):**
   - Caller ID is matched against the registered mobile.
   - If there is no match, the caller types the consumer number by DTMF on the keypad. It is never read out aloud.
   - The agent reads back the last 4 digits and the name on record, and the caller confirms.
   - Account tools stay locked until the gate passes.
3. **Diagnosis tools:**
   - AMISP MDM/HES (mock on Cloud Run): meter status, relay events, 30-day daily consumption, tamper flags, feeder line-work permit flag.
   - DISCOM billing API (read-only mock): recharge ledger and balance.
4. **Grounded answers:** tariff and time-of-day rules come from Vertex AI Search over the state tariff order, supply code and DISCOM FAQ. The citation is shown on the dashboard and summarised aloud.
   - Bill answers stay neutral: show the consumption graph, cite the tariff, offer the check meter, never argue.
5. **Deterministic action engine** (plain Python, unit-tested; every output carries a rule ID and source):
   - **RC-1 (reconnect request):** all of these must hold before the agent submits a reconnect request to the AMISP HES:
     - the recharge has posted in the DISCOM ledger,
     - the relay is OFF,
     - balance > 0,
     - there is no tamper flag,
     - the feeder has no open line-work permit,
     - auto-reconnect is enabled for that feeder,
     - the caller confirms "ghar mein wiring ka kaam to nahi chal raha?".
   - The HES runs its own interlock check and sends an acknowledgement. The agent says "ho gaya" only after that ack.
   - This re-issues the standard auto-reconnect that the prepaid system already owed after the recharge. It is not a new decision.
   - **CM-1 (check meter):** any bill or meter-accuracy complaint books a mandatory check-meter test and a visit slot (MoP advisory, PQ 267, 10 Feb 2025).
   - **HT-1:** everything else becomes a human ticket with a transcript and summary.
6. **Spoken confirmation:** the agent speaks the action and ticket ID. An SMS carries the details and the Live session ends, so read-backs do not burn audio tokens.
7. **Safety pre-emption:**
   - Any sparking, burning, shock or fallen-wire cue triggers a pre-recorded safety clip ("meter ko mat chhuiye, 1912 par…"), not generated audio.
   - A warm transfer to a human follows.
   - The AI never disconnects supply, never overrides a permit and never revises a bill.

## 2-minute demo script
- **0:00-0:08, human lead:** a dark room and a caption: "Shanti Devi (illustrative), 62, Muzaffarpur. Recharged ₹500 three hours ago."
- **0:08-0:40, the wow moment:**
  - Street noise plays. The caller says: "Bhaiya maine 500 ka recharge kiya, 3 ghante ho gaye, light nahi aayi!"
  - The identity gate passes on caller ID.
  - The agent interrupts politely: "Aapka recharge 2:14 pe aa gaya tha, meter ko command fail hua tha. Ghar mein koi wiring ka kaam to nahi chal raha?" The caller says "nahi".
  - The agent says "Command bhej diya, confirm hote hi bataunga" and keeps talking. This is the non-blocking tool call.
  - The HES ack arrives, the meter tile flips OFF to ON, and the agent says "Ho gaya, light aa gayi hogi."
  - The rule trace shows RC-1 with all 7 conditions green. A latency chip shows p50/p95.
- **0:40-1:05, barge-in and Hinglish switch:**
  - The caller cuts in: "aur bill bhi double aa raha hai since smart meter."
  - The agent stops at once (Twilio clear sent), shows the consumption graph and the time-of-day slab with a tariff citation, and stays neutral.
  - It books a check meter (CM-1, MoP advisory cited) and reads back the slot and ticket. The SMS arrives on screen.
- **1:05-1:15, safety cut (10 s):** a second caller says "meter se chingari nikal rahi hai". The pre-recorded safety clip plays, the call transfers warm, and the summary is already on the human's screen.
- **1:15-1:50, Gemini Enterprise and A2A, with a human in the loop:**
  - A DISCOM ops manager asks in the GE app: "Kis meter lot / firmware version mein complaint spike hai?"
  - The answer comes from BigQuery: lot B-17 after firmware v2.3 shows 3x consumption complaints. The panel is labelled "seeded synthetic data, 500 meters".
  - The manager asks for check meters on that lot. The DISCOM Ops Agent opens an A2A task with the AMISP Field Agent.
  - The task streams "submitted, then working: 42 visits proposed, awaiting AMISP supervisor approval".
  - The supervisor clicks Approve, and the task shows "completed: 42 visits scheduled".
- **1:50-2:00, measured card:** results from the 60-call eval: task success, wrong-reconnect count (0), false barge-in rate (noisy vs clean), safety recall, p95 first-audio latency, and measured cost per call.

## Gemini Enterprise & agent design
- **Agent 1: Live Voice Agent (AMISP-owned).**
  - ADK `run_live` on Cloud Run in us-central1, using the Gemini Live native-audio model.
  - Tools: `verify_caller`, `get_meter_status`, `get_recharge_ledger`, `request_reconnect` (NON_BLOCKING, scheduling WHEN_IDLE), `book_check_meter`, `escalate_safety`, `create_ticket`.
  - Input and output audio transcription are on. They feed the transcript, the safety lexicon and the BigQuery logs.
- **Agent 2: DISCOM Ops Agent.**
  - An ADK agent on Agent Runtime, registered in the Gemini Enterprise app. Staff start the chats, which is GE's natural direction.
  - Tools: BigQuery (complaints, consumption by lot/firmware/feeder), Firestore tickets, and Vertex AI Search (tariff order, supply code, SOPs).
  - It drafts Gmail or Docs notices for a human to send.
  - It reaches Agent 3 through ADK `RemoteA2aAgent`.
- **Agent 3: AMISP Field & Meter Agent.**
  - It runs in a separate GCP project, under a separate service account, on a separate Cloud Run service.
  - Its A2A agent card exposes:
    - `schedule_check_meters`: a long-running task with SSE status streaming and a human approval gate inside the AMISP before anything is committed.
    - `meter_lot_health`: aggregates only, no raw MDM rows.
  - A2A is used because a different company owns this data and the field crews.
- **Deterministic parts:** the identity gate, RC-1, CM-1, the safety lexicon, SLA timers and per-feeder config. The LLM chooses intent. Code decides actions.
  - Every tool call is logged with its rule ID, inputs and outcome to BigQuery, with PII redacted.
- **Gemini roles:** Live handles conversation, intent and tool calls. Gemini Flash runs the Ops Agent's reasoning and the hand-off summaries.

## Channel readiness
- **Phone bridge internals:**
  - Twilio Media Streams connects to a Cloud Run WebSocket bridge in us-central1 (min-instances=1, session affinity).
  - Inbound audio is resampled from 8 kHz mu-law to 16 kHz PCM16. Outbound Live audio is resampled from 24 kHz PCM to 8 kHz mu-law.
  - On `serverContent.interrupted`, the bridge sends a Twilio `clear` event so the caller never hears stale speech.
  - `automaticActivityDetection` start/end sensitivity and silence duration are tuned on the noisy half of the eval set.
- **Live session engineering:**
  - Sliding-window context compression is on.
  - The `sessionResumption` handle and `goAway` handling cover connection resets, and audio sessions stay well under the session limit.
  - Short calls end the session as soon as the action is confirmed.
- **Safety, belt and braces:**
  - A deterministic Hindi/Hinglish lexicon runs over input-transcription chunks: chingari, aag, dhuan, jhatka, current laga, taar gira, spark, burning, shock.
  - The model also has an `escalate_safety` tool.
  - Whichever fires first, the bridge pre-empts the model and plays the recorded clip, then does a warm transfer.
- **Latency budget (target p95 first audio):**
  - Phone: under 1.5 s. India PSTN to Twilio to us-central1 adds about 250-400 ms. Bridge plus resampling is under 50 ms. Live time-to-first-byte is the rest.
  - Web: under 1.0 s.
  - Measured p50/p95 go on the metrics card.
- **Demo vs production:** the demo uses a Twilio US number and a softphone, plus the web-call widget. In India, production would use a TRAI/KYC-compliant CPaaS such as Exotel or Ozonetel on a toll-free number, because Indian callers will not dial an international number. Confirmations go by SMS. WhatsApp is a stretch goal.
- **Single caller:** diarization is not needed because each phone call has one caller.
- **Data handling:**
  - A consent notice plays at call start, with purpose limitation.
  - Only the transient audio stream goes to us-central1, because Gemini Live has no India region today. We disclose this on stage.
  - Tickets, transcripts and PII-redacted analytics stay in asia-south1, and audio is not stored.
  - The mock HES sits behind a read-only, allow-listed API gateway, in the spirit of CEA cybersecurity guidance. Real relay commands stay behind the AMISP's own approval and interlock layer.

## Evidence / eval plan (before 3 Dec)
- **Field interviews (status: not yet done; we will report only what we actually get):**
  - 3-5 Hindi phone interviews with Bihar prepaid households.
  - 1-2 conversations with AMISP or DISCOM call-centre staff, or a meter installer, reached through LinkedIn and consumer forums.
  - Two verbatim quotes and one number go into the 3 Dec update, for example "X of 5 waited more than N hours after recharge". We also ask staff for a per-call cost range.
  - We will ask for, but not promise, one "would pilot" email from an AMISP ops contact or a consumer forum.
- **60-call eval set:** scripted Hinglish calls, half with street noise.
  - 25 are recharge/relay calls, including 5 where RC-1 must refuse: tamper, permit, wiring "haan", zero balance, ledger not posted.
  - 15 are bill-dispute calls.
  - 15 are safety utterances.
  - 5 are identity-failure calls.
- **Metrics:**
  - task success,
  - correct tool call,
  - wrong-action rate (target 0 on reconnect),
  - safety recall (target 15/15),
  - false barge-in rate (noisy vs clean),
  - p50/p95 first-audio latency (web and phone),
  - measured cost per call from Cloud Billing.
- **Rule tests:** pytest coverage of every RC-1/CM-1 branch and the identity gate.

## Novelty vs prior art
- **Text channel:** Tata Power-DDL's "Roshni" is a text chatbot. https://tatapower-ddl.com/pr-details/199/1673286/tata-power-ddl-launches-chat-bot-%E2%80%98roshni%E2%80%99-to-enhance-digital-experience-of-consumers
- **Kannada voice bot:** BESCOM is building a Kannada/English complaint voice bot with IISc. https://analyticsindiamag.com/ai-news-updates/bescom-to-use-ai-to-handle-9000-complaints-per-day
- **Generic grievance voice input:** NCH 2.0 offers voice input for consumer grievances. https://indiaai.gov.in/news/national-consumer-helpline-expands-ai-powered-services-in-india
- **Our difference:**
  - A Hindi native-audio agent that executes meter actions under auditable deterministic rules, with regulatory rule IDs.
  - A cross-company DISCOM-to-AMISP A2A workflow with a human approval gate.
  - Safety pre-emption that does not depend on the LLM.
  - We found no Hindi generative voice agent for smart-meter complaints.

## Buyer, pricing & unit economics
- **Buyer:** the AMISP. Its PMPM revenue under TOTEX contracts depends on smooth operations and consumer acceptance, and it runs consumer service for meter issues.
  - Target segment, with no partnership implied: AMISPs active in Bihar such as EESL, Genus and Secure Meters, and large national AMISPs.
  - State DISCOMs are a later route through the AMISP contract. Postpaid UP-style deployments use only the bill-dispute and check-meter flows.
- **Cost per call (published Live rates of $3 per million audio input tokens and $12 per million audio output tokens; 25 audio tokens per second; context re-billed each turn; ₹88/$):**

| Item | 90 s reconnect call (8 turns) | 3 min dispute call (16 turns) |
|---|---|---|
| Audio input, context re-billed (about 9k / 36k tokens) | ₹2.4 | ₹9.5 |
| Text context, prompt + tools about 1.5k tokens per turn | ₹0.5 | ₹1.1 |
| Audio output (45 s / 90 s) | ₹1.2 | ₹2.4 |
| Telephony (Indian CPaaS, assumed about ₹1/min) + SMS + Cloud Run | ₹1.8 | ₹3.3 |
| **Total** | **≈ ₹6** | **≈ ₹16** |

- **Blended cost:** a 60/40 mix of these two call types gives about ₹10 per call. We will replace this with the measured figure from the eval. The model's actual rate is taken from the pricing page at build time. https://cloud.google.com/vertex-ai/generative-ai/pricing
- **Cost levers:** a lean system prompt and tool schemas, sliding-window compression, ending the session as soon as the action is confirmed, SMS for read-backs, and pre-recorded clips for consent and safety.
- **Pricing:** ₹20 per auto-resolved call, or ₹1.5 PMPM to the AMISP.
  - At an assumed 4% of meters calling each month, PMPM costs about ₹0.4 per meter, a gross margin of about 70%.
  - Per-call pricing gives a margin of about 50%.
- **Value (assumptions to validate in interviews):** a human L1 call costs about ₹35-60, and an avoided truck roll saves about ₹300-500. The table will mark measured and assumed figures separately.

## 2-week scope
- **Core, frozen:**
  - web-call Live agent with 7 tools,
  - the identity gate, RC-1, CM-1 and the safety lexicon, with tests,
  - mock MDM/HES and billing with 500 seeded meters,
  - GE-registered Ops Agent with BigQuery and Vertex AI Search,
  - one A2A long-running task with an approval gate,
  - metrics card and evals.
- **Phone bridge:** a day-10 milestone, with a recorded fallback clip.
- **Stretch:** WhatsApp, installer voice exception reporting, the ops agent answering by voice, and a Looker Studio map.
- **Day plan:**

| Day | Date | Work |
|---|---|---|
| D1 | 23 Nov | Activate GE trial (screenshot); Live hello-world in us-central1 |
| D2-3 | 24-25 Nov | Mock APIs and seeded data; Live tools on web call |
| D4-5 | 26-27 Nov | Rule engine and tests; identity gate; safety lexicon |
| D6 | 28 Nov | Full web-call flow; Vertex AI Search grounding |
| D7-8 | 29-30 Nov | Ops Agent on Agent Runtime; GE registration; BigQuery |
| D9 | 1 Dec | A2A AMISP agent in a separate project, with approval gate |
| D10 | 2 Dec | Twilio bridge (clear event, resampling, VAD tuning) |
| D11 | 3 Dec | Idea update with interview quotes and first eval numbers |
| D12-13 | 4-5 Dec | Full 60-call eval; latency and cost measurement; hardening |
| D14 | 6 Dec | Video and submission |

- **Demo safety:** pre-warmed sessions, a second fallback project, and a recorded run of every segment.

## Risks & mitigations
- **Electrical safety (stays outside High-Risk Activities):**
  - The agent only submits a reconnect request. The AMISP HES executes it after its own permit/interlock check and acknowledgement.
  - The 7-condition RC-1 includes the permit flag and a spoken wiring check.
  - The DISCOM can switch auto-reconnect off per feeder, and the AMISP can require a one-click human approval.
  - Safety handling is a pre-recorded clip plus a warm transfer.
  - The AI never disconnects supply, never overrides a permit and never revises a bill.
- **Wrong account:** the caller-ID/DTMF identity gate plus a read-back runs before any account tool. 5 identity-failure cases are in the eval.
- **Wrong reconnect:** deterministic rule, HES ack required before "ho gaya", 5 refusal cases in the eval, target 0 wrong actions.
- **Legal nuance:** the agent books tests and quotes rule IDs. Bill revisions stay with a human under the state supply code. The exact state supply-code clause on reconnection timing will be pinned from the BERC Supply Code and quoted in the rule output. It is not cited yet.
- **Language:** v1 covers Hindi and Hinglish only, which is the team's languages. Bhojpuri, Maithili and Magahi are untested roadmap items, and we will say so on stage.
- **Live region and DPDP:** disclosed. Data is stored in India, audio is not retained, and PII is redacted before analytics.
- **External dependencies:** the GE trial is activated on D1, with a fallback of the ADK web UI plus a recorded GE registration. Twilio India limits are handled by the demo-vs-production split above.
- **Seeded data honesty:** all dashboards are labelled synthetic. Field quotes appear only if the interviews actually happen.

## Refined brief: ConsentIQ Callback: the independent 30-day check-back call, run from Gemini Enterprise (refined)

# Pushti: an AI voice agent for the RBI ¶85Y post-sale callbacks banks must run from 1 Jan 2027

**TL;DR**
- **The mandate:** From 1 Jan 2027, RBI requires commercial banks, RRBs and SFBs to call back a random sample of buyers within 30 days of a third-party product sale. The aim is to confirm the customer understood the product. Where mis-selling is established, the bank must refund the full amount.
- **Who calls whom:** The bank's independent call-back cell starts a campaign in Gemini Enterprise. A Gemini Live voice agent then calls each sampled customer in Hindi or Hinglish. Most are seniors, on ordinary phones, at home.
- **The 30-second moment:** Ramesh ji (67) cuts in with "FD jaisa bola tha, 8% guaranteed" ("they said it's like an FD, 8% guaranteed"). The agent stops, gives the verified fact, books an officer call-back, and tells him aloud how many free-look days he has left. The officer later sees that this RM said "guaranteed" in 3 of 7 sales, and approves a refund review. A rule in code means only a person can approve it.
- **The buyer:** The head of compliance or operations, from a budget that becomes mandatory. Pricing is a platform fee plus ₹30 per audit-ready case. Vendors quote ₹50–100 for a manual verification call.

## Target user & setting
- **Operator:** the bank's call-back cell, which sits in operations or compliance. ¶85Y requires that the department running the feedback is "not involved in sales". Nobody in the loop is paid on the sale.
- **Staff users, in the Gemini Enterprise (GE) app:**
  - *Compliance analyst:* starts campaigns and reviews outcomes.
  - *Grievance officer:* decides on refund reviews.
- **Who gets called:** people who bought insurance or mutual funds at a branch in the last 30 days. Many are 60+ and live in the Hindi belt. They are customers of public-sector banks, private banks, RRBs and SFBs. They take the call on an ordinary phone, often with TV or street noise in the background, and sometimes a family member is nearby.
- **Operational friction today:**
  - Manual verification calls cost ₹50–100 each.
  - Scripts get ticked off without checking whether the customer understood.
  - Nobody links feedback back to the RM's sales pattern.
  - The half-yearly ¶85Y report has to be put together by hand.

## Problem (sourced)
- **The mandate.** RBI (Commercial Banks – Responsible Business Conduct) Second Amendment Directions 2026, RBI/2026-27/115, dated 15 Jun 2026, effective 1 Jan 2027: https://www.rbi.org.in/Scripts/NotificationUser.aspx?Id=13485&Mode=0
  - **¶85Y:** the bank "shall establish a mechanism to seek feedback from customers, within a period of 30 days from the sale". The feedback checks that customers understood the product's features and risks. It may use randomly selected customers, through call-backs or surveys, run by a department not involved in sales. A half-yearly report on the findings is used to review policies and products.
  - **¶85Z:** where mis-selling is established, "the bank shall refund the entire amount paid by the customer". The bank must also compensate any loss under its approved policy.
  - **¶85G:** "digitally recorded confirmation" is listed as a valid form of explicit consent.
  - **Same 30-day rule elsewhere:**
    - RRBs: ¶136Y of RBI/2026-27/119 (https://www.rbi.org.in/scripts/NotificationUser.aspx?Id=13489&Mode=0)
    - SFBs: ¶85Y of RBI/2026-27/116 (https://www.rbi.org.in/Scripts/NotificationUser.aspx?Id=13486&Mode=0)
  - The slide will quote these sentences word for word, with screenshots of the RBI pages.
- **Scale of complaints.** In FY25, life insurers logged 26,667 "unfair business practice" grievances, up from 23,335. That is 22.14% of all 1,20,429 grievances: https://www.freepressjournal.in/business/regulator-irdai-flags-rising-mis-selling-complaints-urges-root-cause-analysis-by-insurers
- **The human story (slide 2).** An 88-year-old was sold a deferred annuity at a Canara Bank branch. The product's entry age was 30–80.
  - The insurer's own verification call told him the annuity would be paid to him. In fact his daughter was the annuitant.
  - IRDAI fined the insurer ₹1 crore. It also ordered a 3-year audit of policies sold to buyers over 75: https://caalley.com/news-updates/indian-news/1-crore-penalty-on-canara-hsbc-life-insurance-company-over-mis-selling
- **What it costs today.** ₹50–100 per manual verification call, according to vendor AuthBridge: https://cxotoday.com/press-release/authbridge-launches-automated-pivc-solution-to-reduce-pivc-tat-by-80/ . We are asking ops contacts to check this against in-house contact-centre costs.

**Why not reuse the insurer's call (PIVC or welcome call)?**

| | Insurer PIVC / welcome call | Bank ¶85Y callback (Pushti) |
|---|---|---|
| Who owes the duty | Insurer (IRDAI) | **The bank** (RBI ¶85Y), which also carries the ¶85Z refund |
| When | Before or at issuance | Within 30 days after the sale |
| Who runs it | Insurer or its vendor | A bank department independent of sales |
| Products covered | That insurer's policies only | Every third-party product: insurance, mutual funds, others |
| Method | Scripted yes/no consent | Open question, then teach-back graded against a verified fact sheet |
| Proven weak spot | Canara case: the verification call itself gave wrong facts | Corrections are read only from a human-verified fact sheet |

**Dedupe:** Pushti can ingest the PIVC outcome. When PIVC was clean and the customer is under 60, it skips the call or shortens it to 60 seconds. That means fewer calls and less call fatigue for the customer.

## Why voice is essential
- The regulation names "call-backs". The customers are older Hindi speakers who use phones, not forms.
- Understanding can only be checked through a spoken teach-back, where the customer explains the product in their own words. A form or an SMS link only records a tick.
- The voice has to be live: the customer interrupts, switches between Hindi and English, and asks questions back. That is why we use native speech-to-speech on Gemini Live.

## Solution & how it works
1. **The analyst starts a campaign in GE (Hinglish).** Example: "Pichhle hafte Lucknow zone ki ULIP sales ka callback chalao, 60+ sab, baaki 10%" ("Run the callback for last week's ULIP sales in Lucknow zone: everyone 60+, 10% of the rest").
2. **The Planner picks the sample in code.**
   - `query_sales` reads BigQuery.
   - `draw_sample` runs a seeded, logged, risk-weighted random draw. The strata are set by bank policy.
   - The seed and the sample hash go into the audit pack.
   - The analyst confirms the list.
3. **A pre-notice goes out.** Each customer gets an SMS (DLT template) or a WhatsApp message. It names the bank and the product, gives a 4-digit callback reference, and includes a DPDP notice.
4. **A2A handoff.** The Planner sends `message/send` to the Voice agent's `run_callback_campaign` skill. The agent dials each customer on PSTN through Exotel AgentStream, or uses a web call.
5. **The call. The bank proves who it is first; the customer is never asked for numbers.**
   - **Opening:** "Namaste Ramesh ji, main [Bank] ki taraf se AI sahayak hoon, aapki 14 Nov ki ULIP policy ke baare mein" ("Namaste Ramesh ji, I am an AI assistant calling from [Bank] about your ULIP policy from 14 Nov"). It asks for recording consent, which is the ¶85G consent artefact.
   - **Identity:** the customer types the SMS reference on the keypad. **The DTMF digits arrive as Exotel stream events, are checked in code, and never reach the model.** On a web call, an on-page keypad does the same job.
   - **Opt-out:** at any point the customer can say "main bank ko khud call karunga" ("I'll call the bank myself"). The agent gives only the number printed on their passbook.
   - **Open question:** "Aapko kya bataya gaya tha?" ("What were you told?")
   - **Corrections:** read only through `get_fact(id)` from a fact sheet that a person has verified and versioned.
   - **Teach-back on three facts:** whether returns are guaranteed, the lock-in period, and the charges.
6. **Where the LLM stops and the rules start.**
   - **During the call:** Live calls `record_belief(slot, value, verbatim_quote)`. The slots are `belief_guaranteed`, `liquidity_need_months`, `understood_lockin` and `understood_charges`.
   - **After the call:** a Gemini Flash pass re-extracts the same slots from the transcript.
   - **Rules fire only when both passes agree.** Any disagreement goes to `HUMAN_REVIEW`.
   - **The rules themselves, in deterministic code:**
     - `check_indicators` checks BELIEF_GUARANTEED_ON_NONGUARANTEED, LIQ_NEED_LT_LOCKIN and AGE_OUT_OF_BAND. The age check runs on the sales record, not on speech.
     - `free_look_status` counts the free-look days left.
     - A calling-hours guard limits calls to 09:00–19:00.
7. **Outcome codes, in code:**

   | Outcome | What happens next |
   |---|---|
   | `CONFIRMED` | Summary sent to the customer |
   | `CONFUSED` | One re-explanation, then the KFD summary is sent |
   | `CONFUSED_LOW_CONFIDENCE` | Human review, with no refund flag. This keeps noisy or senior confusion from being read as mis-selling |
   | `DISPUTE` | The agent speaks the free-look days left and runs `book_callback`; a child A2A task opens |
   | `UNREACHED_PROXY` | The wrong person answered, or a family member wants to speak for the customer. A family member may assist only after the customer gives verbal consent, and the call is flagged. If the customer's identity cannot be verified, a human call-back is scheduled |
   | `REFUSED` | Logged and closed |

8. **Hand-off to a person.** This happens when the customer asks for one ("insaan se baat karao", "let me talk to a person"), after two failed re-explanations, or after an identity failure.
   - Always: `book_callback` creates a slot that an officer can see.
   - Conditional (see scope): a live transfer through Exotel. The Voicebot applet returns control to the call flow, and a Connect applet rings the officer.
9. **The officer decides in GE.** The officer types "Aaj ke flagged cases dikhao" ("Show today's flagged cases"). `list_flags` reads Firestore. The officer reviews the quotes and approves a refund review with `approve_case`.
   - **The rule is enforced in code and confirmed in the UI.** The tool needs ADK tool confirmation plus a one-time case token that only the officer can see. Without both, it rejects the call. The model can never approve a refund.
10. **The audit pack and the report.**
    - Every case produces an audit pack containing: sample seed and hash, recording-consent timestamp, verbatim quotes, fact-sheet version hash, the rule ID that fired, the free-look clock, and the officer's decision trail.
    - The Planner drafts the half-yearly ¶85Y report from BigQuery aggregates.
    - The Planner also produces an **RM-pattern early-warning signal**: how often "guaranteed" or "FD jaisa" ("like an FD") comes up per RM and per branch. This goes to the sales-conduct team.

## 2-minute demo script
- **0:00 Hook.** "From 1 January, every bank must call back its customers. Watch one do it." The analyst types the GE prompt, and a seeded sample of 12 appears with its seed hash.
- **0:12 The phone rings.** A teammate plays 67-year-old Ramesh ji, with a TV clip playing in the background. The agent names the bank and the product first. Ramesh ji keys in the SMS reference, and "verified via keypad" shows on screen.
- **0:30 Hinglish and an interruption.** He cuts in mid-sentence: "Beta FD jaisa bola tha, 8% guaranteed... aur agle saal shaadi ke liye paisa chahiye" ("Son, they said it's like an FD, 8% guaranteed... and I need the money next year for a wedding"). Playback stops, and the latency chip shows the barge-in. The `record_belief` calls appear in the side panel.
- **0:45 A grounded answer.** A fact card shows the KFD clause and its version hash. The agent says: "ULIP hai, return guaranteed nahi, 5 saal lock-in" ("It's a ULIP, returns aren't guaranteed, 5-year lock-in"). Then it asks for the teach-back.
- **1:00 A real backend action, spoken aloud.** LIQ_NEED_LT_LOCKIN fires. The agent says: "Aapke paas 9 din hain policy wapas karne ke. Aaj 5 baje officer call karenge" ("You have 9 days to return the policy. An officer will call you at 5 today"). `book_callback` runs and the summary notification arrives on the phone.
- **1:12 Hand-off.** Ramesh ji says "Insaan se baat karao" ("Let me talk to a person"). The officer's phone or console rings. If the Exotel transfer is not cleared, the callback slot appears on the officer's screen instead.
- **1:25 The officer in GE.** The officer types "Aaj ke flagged cases dikhao". Ramesh ji's case appears. The officer asks "Is RM ki aur sales mein 'guaranteed' kitni baar aaya?" ("How many times did 'guaranteed' come up in this RM's other sales?"). BigQuery answers: 3 of 7. The officer approves the refund review with the confirmation step and the case token. The child A2A task completes.
- **1:45 Proof.** The screen shows the audit pack PDF, measured model and mouth-to-ear latency, ₹ per completed call from the billing export, and the 40-call eval table.

## Gemini Enterprise & agent design
**Agent A: Callback Planner.** An ADK agent on Agent Runtime, registered in the GE app as a custom agent: https://docs.cloud.google.com/gemini/enterprise/docs/register-and-manage-an-adk-agent
- **Tools:** `query_sales` (BigQuery), `draw_sample` (seeded code), `start_campaign` (A2A client), `list_flags` (Firestore), `approve_case` (confirmation plus token), `rm_pattern` (BigQuery), `draft_report`.
- **GE chats are always started by staff.** Agent A never pushes into an open chat. New flags land in Firestore, and staff pull them with `list_flags`.

**Agent B: Callback Voice Agent.** Built on ADK `run_live` with Gemini Live native audio, running on Cloud Run in **us-central1, next to the Live endpoint**.
- **Two entry points:**
  - An Exotel Voicebot bidirectional WebSocket bridge, based on the open-source github.com/exotel/Agent-Stream. Exotel sends 8 kHz 16-bit PCM; the bridge resamples in-process to 16 kHz in and from 24 kHz out.
  - A web-call fallback.
- **Agent Card:** skill `run_callback_campaign`.

**A2A task model.** The slide will show the Agent Card JSON and a sample task and artifact payload.
- The **campaign task** goes `submitted → working → completed` and streams **one artifact per call**: outcome code, quotes and rule IDs, with no phone numbers.
- Each `DISPUTE` or `HUMAN_REVIEW` case opens a **child task**, which shares the campaign's `contextId`. Its states are `working → input-required → completed`, and it completes when the officer decides.
- **Push notifications go to a small Cloud Run webhook, not to the Agent Runtime agent.** The webhook writes Firestore, and `list_flags` reads it.

**Why the A2A boundary is real:**
- **Long-running:** a campaign takes hours.
- **Different runtimes:** B holds bidirectional streaming sockets on Cloud Run; A runs on Agent Runtime.
- **Different data:** phone numbers, DTMF and audio exist only in B. A sees only outcome codes and quotes.
- **Swappable:** a bank can replace B with its telephony vendor's agent that speaks the same Agent Card.

**What stays deterministic:** sampling, DTMF identity, indicator rules (fired only when both extractions agree), the free-look clock, the task state machine, the calling-hours guard, outcome codes and refund approval. The LLM converses, extracts slots (cross-checked) and summarises.

**Noise and barge-in:**
- `realtimeInputConfig.automaticActivityDetection` is set with `startOfSpeechSensitivity: LOW` and a higher `silenceDurationMs`.
- The bridge runs RNNoise suppression.
- Live has no diarization, so speech from a second voice is caught by the cross-check and goes to `HUMAN_REVIEW`.
- A "TV in background" persona reports a measured false-barge-in rate.

## Channel readiness
- **In the demo:** a web call (always) and PSTN through Exotel, if KYC clears by 1 Dec. If it doesn't, we show a pre-recorded PSTN clip.
- **Production:** the bank's TRAI-mandated 1600-series number for BFSI service calls: https://www.business-standard.com/industry/news/trai-directs-bfsi-use-1600-number-series-2026-125111900941_1.html
- **Summary messages:**
  - SMS needs TRAI DLT registration of the entity, header and template. We will submit these by 25 Nov.
  - The demo shows the summary through the WhatsApp Business sandbox or an in-app notification. The slide gives the DLT status honestly.
- **Residency mode:**

  | Mode | Who is called | Where data goes | PII handling |
  |---|---|---|---|
  | Pilot | Synthetic or consented test customers only | US Live endpoint, under the Vertex AI zero-data-retention setup: session resumption off, project-level caching off, abuse-logging exception requested (https://cloud.google.com/vertex-ai/generative-ai/docs/vertex-ai-zero-data-retention) | Transcripts and audio stored only in asia-south1 |
  | Production | Real bank customers | Live hears only de-identified product conversation. Path: in-region Live when it is available, or a cascaded Chirp + Gemini option in asia-south1 | Identity runs over DTMF, so no policy number or birth year is ever spoken to the model. Names are templated by the bridge |

- **DPDP:** the notice and purpose go in the pre-call SMS. Recording consent is captured as an artefact. Data is kept for one half-yearly report cycle plus the complaint window, then deleted.

## Evidence/eval plan
**Field evidence (target before 3 Dec; reported only as it actually happens):**
- At least 3 interviews: 1 to 2 bank ops or compliance staff, 1 branch staff member, and 1 senior customer or a family member. Quotes will be attributed by role, bank type and city.
- An email of interest from an RRB, a cooperative bank or a corporate agent, for Jan 2027 readiness.
- 5 pilot calls on the working stack, reporting one real p50 latency figure.
- Evidence log, updated before submission: interviews done **[ ]**, LOI **[ ]**, pilot calls **[ ]**.

**Prototype evals (40 scripted calls: 8 personas × 5):**
- Personas: senior Hinglish speaker, TV in background, frequent interrupter, wrong person answering, family proxy, refusal, scam-wary customer, clean confirm.
- Planted false beliefs, checked against a ground-truth table.

| Metric | Target |
|---|---|
| Slot extraction precision and recall, per slot | ≥ 90% / ≥ 85% |
| Indicator recall | ≥ 90% |
| False DISPUTE rate | ≤ 5% |
| Live vs Flash extraction agreement | Reported as a measured figure |
| Grader agreement with 2 human raters | ≥ 90% |
| False barge-in rate (TV persona) | ≤ 10% |
| Spoken figures that match the fact sheet (checked on output transcript) | 100% |
| Model latency, end of speech to first audio (Live server events) | p50 < 700 ms |
| Mouth-to-ear latency, recorded at the handset | p50 < 1.3 s, with a breakdown of where the time goes |
| ₹ per completed call | From the billing export |

## Novelty vs prior art
- **Generic AI welcome calls already exist.**
  - Edesy, from ₹4/min: https://edesy.in/blog/customer-onboarding-welcome-calls-ai-voice-2026
  - Caller.Digital's post-call audit: https://caller.digital/blog/mis-selling-controls-voice-sales-calls-india-2026
  - AuthBridge automates insurer PIVC calls.
  - Saakshi (lablab) is a desk-side witness: https://lablab.ai/submissions/yq8ij2120upfm8wq4mztpj2x
- **What Pushti adds is a closed loop that none of these show.** Each link produces an artefact a compliance head must hand to RBI or act on:
  1. A teach-back graded against a version-hashed, human-verified fact sheet.
  2. Two independent extractions that must agree before a rule fires.
  3. An audit pack for every case.
  4. An RM and branch pattern signal back to the sales-conduct team (shown as a heat map, which is the insights bonus).
  5. The auto-drafted ¶85Y half-yearly report.

| | Generic welcome bot | Insurer PIVC | Pushti |
|---|---|---|---|
| Owner fits ¶85Y (bank, independent of sales) | No | No | Yes |
| Auditable random sample | No | No | Yes |
| Teach-back graded against verified facts | No | No | Yes |
| Rule ID tied to ¶85Z refund trigger | No | No | Yes |
| RM-pattern early warning | No | No | Yes |
| Half-yearly report | No | No | Yes |

## Buyer, pricing & unit economics
- **Buyer:** the head of compliance or operations at commercial banks, RRBs and SFBs, which are all covered from 1 Jan 2027.
- **Price (to be checked in interviews):** a platform fee of ₹2 lakh per bank per year, plus ₹30 per audit-ready case. A case is a completed call with its audit pack.
- **Worked example: a mid-size RRB.** All inputs are assumptions to be checked.
  - 3,000 third-party sales a month, 35% of them to buyers aged 60+.
  - Sample: 1,050 (all 60+) plus 195 (10% of the rest) = about 1,250 cases a month, or 15,000 a year.
  - Revenue: about ₹6.5 lakh a year.
  - Manual cost of the same volume: ₹7.5–15 lakh at ₹50–100 a call.
  - One avoided IRDAI-style penalty, like Canara's ₹1 crore, or one avoided round of remediation audits, is worth about 15 years of fees.
- **Modelled cost per completed call.** These figures will be replaced by the billing export on 5 Dec.
  - Live audio for a 4-minute call: about $0.056, from input audio at $0.005/min and output audio at $0.018/min (https://aistudio.google.com/docs/pricing).
  - Re-billed context: about $0.02. We keep the prompt and fact sheet small and show how tokens per turn grow.
  - With 1.5× headroom, that is about ₹10.
  - Flash grader: about ₹0.5. Telephony: about ₹3–4.
  - Unanswered attempts, assuming a 40% pickup rate: about ₹1.5 per completed call.
  - **Total: about ₹15–18, so the usage margin is about 40–50%.**
- **Sensitivity:** if telephony costs ₹6 per call, the usage margin is still about 35% before the platform fee.

## 2-week scope
**Demo-critical (frozen 4 Dec):**
- GE Planner, or the same agent in the ADK web UI if the GE seat is not active by 28 Nov.
- A2A campaign task plus child tasks, and the Cloud Run webhook writing Firestore.
- Web-call voice agent with barge-in.
- Four call tools: `record_belief`, `get_fact` (a Firestore lookup), `book_callback` and the DTMF/keypad identity check.
- `approve_case` with confirmation plus token.
- Seeded BigQuery, the audit pack PDF, the eval harness and the latency/cost overlay.

**Conditional:** the Exotel PSTN leg (only if KYC clears by 1 Dec), live warm transfer, and DLT SMS.

**Day-2 / stretch:** Vertex AI Search over the KFDs and RBI text, the ¶85Y report draft, the PIVC dedupe, and a third A2A agent for insurer free-look cancellation.

| Date | Milestone |
|---|---|
| 23 Nov | Apply for the GE trial, Exotel KYC and DLT |
| 26 Nov | Voice loop on web: barge-in, `get_fact`, `record_belief` |
| 28 Nov | GE registration and confirmation tested; decision point for the ADK UI fallback |
| 29 Nov | A2A campaign and child tasks, webhook, Firestore |
| 1 Dec | Exotel go/no-go |
| 2 Dec | Planner end to end, audit pack |
| 3 Dec | Idea brief updated with the real evidence log |
| 4 Dec | Demo frozen |
| 5 Dec | 40-call eval and billing export |
| 6 Dec | Video submitted |

## Risks & mitigations
- **GE seat delay:** the decision point is 28 Nov. Fallback: demo A in the ADK web UI, with B still behind A2A.
- **GE confirmation UI not shown for a custom agent:** the case token still enforces the rule in code, so it is "enforced in code, confirmed in UI".
- **Exotel KYC or DLT lag:** lead with the web call and a pre-recorded PSTN clip. Show the summary in the WhatsApp sandbox or in-app.
- **Residency and DPDP:** see the residency-mode table. Pilot calls use only synthetic or consented customers. In production, the model never hears identifiers.
- **Wrong spoken figures:** corrections come only from `get_fact`, and the output transcript is checked against the fact sheet.
- **LLM mis-extraction:** the two extractions must agree, and disagreements go to a person. Per-slot precision and recall are published.
- **False DISPUTE flags on seniors:** the `CONFUSED_LOW_CONFIDENCE` route has no refund flag, and the false-positive rate is reported.
- **TV or second-voice barge-in:** low VAD sensitivity, RNNoise, and a measured TV persona.
- **Scam fear:** the bank identifies itself first. The pre-notice SMS carries the reference. The agent never asks for numbers. Calls come from the 1600 number in production. The customer can always call back on the passbook number.
- **Legal over-claim:** Pushti only flags. The bank's officer decides whether mis-selling is established.
- **Avoiding high-risk use:** no health, safety or financial transaction is executed automatically. Refunds stay a human decision.

## ConsentIQ Callback (refined idea) – deck ratings, 3 blind Opus judges

| Version | Impact | Gemini Ent. | Execution | Innovation | Weighted /90 | % of judged max | Shortlist |
|---|---|---|---|---|---|---|---|
| v9 | 7.83 | 8.0 | 7.33 | 7.17 | 68.3 | 75.9% | yes, yes, yes |
| v10 | 7.67 | 8.33 | 7.0 | 7.5 | 68.7 | 76.3% | yes, yes, yes |
| v11 | 7.67 | 8.0 | 6.83 | 7.33 | 67.1 | 74.5% | yes, yes, yes |