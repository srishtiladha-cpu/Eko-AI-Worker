# Design: from understanding entrepreneurs to interventions an AI Worker can execute

Version 2, 7 Dec 2026. Covers brief items 1 to 3 (understanding the entrepreneur, goal and strategy,
behavioural interventions). Everything marked **ASSUMPTION** is a hypothesis to test in the field,
not a finding. All people and data are synthetic.

Short forms: **COM-B** = Capability, Opportunity, Motivation, Behaviour (Michie et al. 2011). Its six
codes: **C-Ph** physical capability, **C-Ps** psychological capability, **O-Ph** physical opportunity,
**O-So** social opportunity, **M-Re** reflective motivation, **M-Au** automatic motivation. **BCW** =
Behaviour Change Wheel, which links each COM-B gap to intervention functions. **EAST** = Easy,
Attractive, Social, Timely (Behavioural Insights Team). **IVR** = interactive voice response (a phone
call with recorded questions). **DiD** = difference-in-differences. **SHG** = self-help group.

## 1. Who the worker serves

30 synthetic micro-entrepreneurs (15 women, 15 men) from `data/personas.csv`, across 15 states and 15
languages: vegetable and fish sellers, tailors, dairy collection points, kirana shops, repair shops,
online-form centres, SHG-run canteens and more. 10 have a feature phone, 4 share a smartphone
with a family member or use an old one at the shop, and 1 has no phone of their own. Literacy and network
quality vary, and care work limits many people's hours.

How the worker reaches each person:

| Device | Check-in channel | Fallback |
|---|---|---|
| Smartphone | WhatsApp voice note | SMS, then an Eko field agent |
| Feature phone | IVR call | SMS, then an Eko field agent |
| No phone of their own | Eko field agent, in person | (none) |

SMS reaches people with low literacy poorly: the simulator assumes 30% reach at low literacy, 60% at
basic and 90% at medium or high (**ASSUMPTION**).

## 2. Understanding the entrepreneur

**Rule: numbers decide WHAT is happening, people's words decide WHY.** The worker never infers a
reason from numbers alone. When it cannot tell why, it asks.

| Source | Tells us | Trust |
|---|---|---|
| Transaction log | Sales, customers, repeat customers | 0.95 |
| Service-usage log | Whether they still use an Eko service | 0.90 |
| Check-in answer | Why they think it is happening | 0.80 |
| Self-report at weeks 4 and 8 | Whether they went back to a service (not visible in logs) | 0.75 |
| Field-agent note | An observer's view, may be old | 0.65 |
| Customer feedback | One customer's view | 0.60 |

Trust halves every 60 days, so a 6-month-old note loses to this month's logs.

### Three check-in paths, picked from the numbers

| Path | Rule (12 baseline weeks) | Opening question |
|---|---|---|
| 1. Losing repeat customers | repeat-rate slope below -0.8 points a week | "Some of your regular customers have been coming less often. What do you think has changed?" |
| 2. Flat sales | weeks 9-12 sales between 5% below and 3% above weeks 1-4, not on path 1 | "Your sales have stayed about the same for a while. What do you think is holding them back?" |
| 3. Stopped using a service | used it in weeks 1-6, not at all in weeks 9-12 | "You used to use this service and recently stopped. What happened?" |

The worker starts the check-in itself and first says what it noticed in the records, so the person
knows why they are being called. All 30 people were put on the right path.

### Reasons (barriers), each with a fixed COM-B code

Who can change a reason decides the response: **theirs** (help them), **partly** (help with the part
they control and pass the rest to Eko), **outside** (pass to Eko, no nudge).

| Reason | COM-B | Type | Who can change it |
|---|---|---|---|
| Care and household work limit working hours | O-Ph | operational | theirs |
| Anxious about messaging customers; no follow-up habit | M-Au | behavioural | theirs |
| Fear of fraud or losing money keeps the business cash-only | M-Au | behavioural | theirs |
| No way for regulars to order by phone or get delivery | O-Ph | operational | theirs |
| No sales or credit records | C-Ps | operational | theirs |
| Afraid new items or prices will drive regulars away | M-Au | behavioural | theirs |
| Believes a new practice won't work for someone like them | M-Re | behavioural | theirs |
| Low confidence with apps; relied on someone else | C-Ps | behavioural | theirs |
| Lost trust after a rejection or no reply | M-Re | behavioural | theirs |
| Paperwork and travel don't fit around care work | O-Ph | operational | theirs |
| Account or business in a family member's name (**sensitive**) | O-So | behavioural | theirs |
| Not enough cash to restock or expand | O-Ph | economic | theirs, but credit is decided by a person |
| Apps or bigger players undercut on price | O-Ph | economic | partly |
| Unreliable supplier makes customers wait | O-Ph | operational | partly |
| Weak network makes digital payments fail | O-Ph | operational | partly |
| One buyer or trader sets the price | O-Ph | economic | outside |
| Demand for the core service is falling | O-Ph | economic | outside |
| The service cost more than it earned (a reasoned exit) | M-Re | economic | outside: respect it |

**ASSUMPTION:** the list, the COM-B codes and how common each reason is are hypotheses. The codes are
suggestions that still need Srishti's review. The answer phrasings in `data/generate.py` are invented.

### How answers are read

* **Keyword mode (free, offline):** keyword rules code the answer. If nothing is understood, the
  worker asks one multiple-choice question (keypad on a real call). Typed answers use a wider list of
  everyday phrasings, including Hinglish in Latin letters: on 30 interview notes it never saw, it finds
  at least one right reason for 17 people (F1 0.64). It cannot follow negation ("I am not shy"), and
  Hindi typed in Devanagari script goes to the multiple-choice question.
* **Claude mode (optional, own API key, interactive only):** Claude asks up to 4 questions that build
  on what the person said, then codes up to 3 reasons, each with a short quote as evidence. The worker
  accepts only reasons from the catalogue and always uses the catalogue's COM-B code.
  **Limitation:** Claude mode was built and tested offline with a stand-in that returns scripted answers, but **not run against the real API, to avoid the cost of an API key** (a stated limitation; adding a key later fills it).
* In both modes the worker reads back what it understood, with the COM-B code. If the person says it
  is wrong, the worker asks the multiple-choice question instead of guessing.

### Sensitive answers and privacy

If someone says the account or money is controlled by a family member, the worker keeps only the
code, never their words, does not probe, and asks a field agent to follow up in person and in private
if they want support. Phone, account, Aadhaar-like and UPI numbers are removed before anything is
stored or sent to a model. Raw answers are not stored; only coded reasons, a short redacted quote and
a one-line summary are kept.

## 3. Goal and strategy

**Goal G2.** Within 8 weeks, against a randomly chosen holdout of 6 (2 per path):

| Path | Metric | Target | Basis |
|---|---|---|---|
| 1 | Repeat-customer rate | +5 percentage points vs holdout | **Unsourced**: kept from version 1 and labelled as an assumption |
| 2 | Weekly sales | +5% vs holdout | Research-backed (see the Day 1 document) |
| 3 | Re-adoption of any dropped service: self-reported, at least 2 uses in weeks 5-8 | 35% of the treated group | Research-backed (see the Day 1 document). In the simulation it is reached on average only if about 80% or more of people with a fixable reason come back, so treat it as a stretch target |

Plus a **pooled test**: did more treated than holdout people meet their own path's target? (One-sided
Fisher exact test, 5% level.)

How progress is measured: **DiD**, by intention to treat (everyone assigned is counted, including
people who never answered). "Before" is the mean of baseline weeks 9-12; "after" is weeks 5-8, so the
help has time to work.

**Week-4 review:**
* Batch runs: anyone whose path metric is not moving gets a fix from their backup list that targets a
  reason they gave. If nothing fits, an Eko field agent is asked to check in.
* Interactive mode: the worker calls the player, shows their own numbers, asks how it is going, and can
  swap in a fix for a new reason they mention. If they say it is not working and nothing fits, it asks
  a field agent to visit.

**Guard-rails:** no Eko-funded rewards; no contact without consent; nothing reaches customers without
the entrepreneur's OK; no nudging after a reasoned exit; reasons outside the person's control go to
Eko; a human review if a treated person's metric falls more than 5 points (or 5%) below the holdout.

**Ethics of the holdout:** holdout entrepreneurs get the best-performing help after week 8. With 6
people the holdout is far too small for real statistical confidence, and the evaluation says so.

## 4. Behavioural interventions

Each reason maps to an intervention function the BCW allows for that COM-B gap; restriction and
coercion are ruled out. EAST shapes the message.

| Intervention | For | Function | EAST | Who approves | Why it should work |
|---|---|---|---|---|---|
| Weekly order list with delivery dates they can keep | care time | environmental restructuring | Easy, Timely | automatic | Planning around fixed care hours removes the missed-deadline cue that drives regulars away |
| Tell regulars which market days to expect them | care time | environmental restructuring | Timely | entrepreneur | Regulars find the seller on the days they can attend |
| Ready-to-send follow-up drafts, sent from their own phone | fear of contact | enablement | Easy | entrepreneur | Removes the effort and anxiety of writing; they stay in control |
| Reassuring voice note on stuck payments and safety | fear of payments or contact | persuasion | Attractive | automatic | Addresses the fear with concrete steps |
| Short audio from a similar entrepreneur nearby | fear, doubts, lost trust | modelling | Social | Eko team | Seeing someone like them succeed changes what feels possible |
| "Order by WhatsApp or missed call" set-up | no remote ordering, app competition | enablement | Easy | entrepreneur | A low-effort way for regulars to keep buying |
| Voice-guided record card, three lines a day | no records | training, enablement | Easy | automatic | A simple rule of thumb beats full accounting (Drexler, Fischer and Schoar) |
| Try one new item on one market day | fear of trying new | environmental restructuring | Easy, Timely | automatic | A small, reversible trial lowers the felt risk |
| Their own numbers plus a photo catalogue draft | doubts about a new practice | education | Attractive | entrepreneur | Their own figures are harder to dismiss than advice |
| 60-second voice walkthrough in their language | app confidence | training | Easy, Timely | automatic | Practice builds the skill they relied on others for |
| Field agent visit for forms, set-up or a first transaction | paperwork, account, app confidence | enablement | Easy | Eko team | A person on the ground removes what a message cannot |
| Eko team checks an application's status | lost trust | education, enablement | Easy | automatic | A clear answer replaces "these schemes are not for people like us" |
| Back-up plan when a payment fails | weak network | enablement, training | Easy | automatic | A failed payment stops being a lost sale or an argument |
| Keep regulars with what apps can't offer | app competition | enablement, persuasion | Attractive, Social | entrepreneur | Competes on relationship and convenience, not price |
| Warn regulars early; line up a second supplier | late supplier | environmental restructuring | Timely | automatic | A customer told in advance waits |
| Working-capital referral | cash | referral | (none) | automatic referral | **The worker never decides on credit**; a person does |
| Pass the outside part to Eko | outside or partly outside reasons | routing | (none) | automatic | Nudging about a market or network problem wastes attention and trust |
| Record a reasoned exit and stop | the service did not pay | none | (none) | automatic | Pushing them back would harm them to hit a metric |

How the plan is chosen:
* **Keyword mode:** the two best-ranked fixes that target the reasons the person gave. A default fix
  for the path is used only when no reason is known.
* **Claude mode:** Claude picks one or two from the same allowed list, orders them and words the
  message for that person. Anything outside the list is rejected and logged. A message that mentions
  loans, rewards, discounts, OTPs or similar is dropped and the standard template is used.

Design choices that come from behaviour, not technology:
* **The entrepreneur stays the sender.** The worker drafts customer messages; the entrepreneur approves
  and sends them. Customers trust them, not a bot.
* **Numbers before advice** for people whose own view differs from the logs: the message opens with
  their own numbers, not a contradiction.
* **One question, keypad answer** when unsure, so low literacy and little time do not exclude anyone.
* **Voice first.** Messages are written in plain English and tagged with the person's language.
  **ASSUMPTION:** in the field a native speaker would translate, record and test each script.

## 5. Field methods the prototype stands in for

1. Log analysis first (no burden on the entrepreneur) to pick the path.
2. A short voice check-in, with consent, in their language: open question first, then follow-ups.
3. Keypad or WhatsApp one-question polls for people who could not talk, so low literacy and no
   smartphone are not exclusions.
4. Field visits for people without a phone of their own and for sensitive topics.
5. A holdout to know whether the help worked, rather than trusting how it felt.
