# Three improvements: personal fixes, a language-model reader, and a worker that changes its own plan (11 Dec 2026)

This note explains three changes in plain words, what was built, and what the numbers do and do not show.
Everything runs offline with no API key. All people and numbers are synthetic or simulated.

Words used here:

* **Fix** (or intervention): one piece of help the worker can give, such as "a ready message for your regulars".
* **Reason** (or barrier): why the person's numbers moved, such as "care work limits working hours".
* **Language model (LLM)**: a model such as Claude Haiku or GPT-4.1 mini that reads text for meaning.
* **Offline stand-in** (or mock): a small program that answers the same questions as a language model, in the
  same format, without calling one. It lets the demo run with no key and no cost. It is not a language model.
* **Holdout**: the 6 people who get no help, so their numbers show what would have happened anyway.

## 1. Fixes that make sense for the person

**The problem.** The worker chose a fix by the reason alone. "Care work limits hours" led to "tell regulars
which market days to expect you", with a draft saying "I will be at the Tuesday market". That suits a woman
with a market stall. It makes no sense for a tailor who works from home.

**What changed.**

* Every fix now says who it suits (`suits` in `worker/config.py`): where the person works (home, market stall,
  shop, or at the customer's place), whether they make each order to measure, whether they sell to one buyer,
  and whether they need to use a phone themselves.
* `worker/personalize.py` reads the person's profile from their records (business type, phone) and the
  planner skips any fix that does not fit, with a plain reason it logs ("this person works from home, and this
  fix is for people who sell at markets").
* New fixes for people who work from home and make each order: **take orders ahead on WhatsApp** with a
  ready-by date that fits their hours, and **a paper order book with one fixed order-and-fitting day**, set up
  by a field agent, for someone who cannot use a phone in the day.
* Messages change their wording by where the person works ("show one new design to three regular customers
  when they next come for an order" for a home business, instead of "on your next market day").

**Result.** The home tailor (P01) now gets "voice-set order list" and "WhatsApp pre-orders" instead of the
market-day alert. Across all 248 test games of the interactive mode, the market-day alert now goes only to the
4 people who sell at a stall or cart (before: 36 games, including a home tailor, kirana shops and a dairy point).
In 30 simulated worlds, the full worker raises repeat customers by 4.32 points against the holdout; without
the profile check, 4.01 (`outputs/ablation.json`). That difference comes from an assumption in the simulator
(a fix that does not suit the person works no better than a fix for the wrong reason), so it shows the
mechanism, not evidence from the field.

## 2. A language model to read reasons

**The problem.** The worker read people's answers with keyword lists and a tiny "naive Bayes" model (a
word-counting model that learns from 185 example sentences). Both fail when people say the same thing in other
words: "by the time I finish cooking and getting the little ones to school, half the day is gone" contains
none of the keywords for "care work limits hours".

**What changed.**

* `worker/llm_tasks.py` is one doorway to a language model, with three back ends: the **offline stand-in**
  (default), **Claude Haiku 5.5** (`claude`) and **gpt-4.1-mini** (`openai`). Each task has a fixed
  instruction and a fixed answer format (a JSON schema), so a real model can only answer in the expected shape.
* The model only proposes. The rules check every answer: only known reason ids, confidence between 0 and 1,
  evidence redacted (phone and account numbers removed) and cut short, and text is redacted before it is sent.
* If the model fails or reads nothing, the worker falls back to the keyword rules (`FallbackClassifier`).
* The worker now reads all text through this layer by default. `{"classifier": "rules"}` gives the old reading.

**The side-by-side comparison** (`python scenarios/compare_classifiers.py`, saved in
`outputs/classifier_comparison.md`). F1 is one score for "found the real reasons without false alarms"; 1.0 is
perfect.

| Text set | Keyword rules | Wider keyword rules (game) | Naive Bayes | Offline stand-in | Stand-in + keyword fallback |
|---|---|---|---|---|---|
| 40 re-worded sentences, keywords mostly fail | 0.05 | 0.64 | 0.34 | 0.99 | 0.98 |
| 30 check-in notes the worker reads | 0.42 | 0.64 | 0.32 | 0.72 | 0.73 |
| 30 problem descriptions from the persona sheet | 0.60 | 0.66 | 0.50 | 0.73 | 0.77 |

**How to read this honestly.**

* The stand-in is not Claude or GPT. It looks for "ideas" (care duties, fear, contacting customers, money for
  stock) that appear together in one sentence and skips negated ones ("I am not shy"). That is why it copes with
  re-wordings.
* The same author (Claude, writing this code) wrote the 40 re-worded sentences and the stand-in's ideas, so 0.99
  on that set is optimistic. The other two sets were written before this work and are a fairer test; there the
  stand-in is better than the keywords but far from perfect (it finds a true reason in 18 of 30 notes).
* **Real numbers need a real model.** With a key: `pip install anthropic` then
  `python scenarios/compare_classifiers.py --llm claude` (or `pip install openai` and `--llm openai`). This was
  not run here, so no claim is made about how well Claude or GPT reads these notes.
* In the batch runs the better reading changes little, because when the worker is unsure it already asks the
  person one keypad question. It matters when the worker cannot ask: without that question, the share of fixes
  that match a real reason rises from 0.24 (keywords only, 6 Dec) to 0.59 with the model layer (`V1` in the
  ablation). It also means fewer keypad questions: 11 instead of 19 in the normal run.

## 3. A worker that notices it is behind and changes its plan

**The problem.** The week-4 review in the batch runs changed nothing: removing it gave the same results.

**What changed** (`_progress_review` and `_replan` in `worker/agent.py`).

1. **Review every 2 weeks** (weeks 2, 4 and 6). For each person: their change against the holdout over the last
   2 weeks, compared with what should have happened by now (half the 8-week target by week 2, all of it by week
   4, because the simulated effects build up over about 3 weeks; this pace is an assumption). For people who
   stopped using a service: have they said they are using it again?
2. **Behind once: watch.** One bad fortnight can be chance.
3. **Behind twice in a row: ask and diagnose.** The worker asks the person "have you been able to use the help,
   what got in the way?". The language-model layer reads the answer and names the cause:
   *could not use it* (for example no phone in the day), *a different reason*, *needs more time*, or *unclear*.
4. **Act, within the rules.** Could not use it: stop that fix, remember the constraint ("no phone in the day"),
   choose the next fix that fits. Different reason: record the new reason, choose a fix for it (or pass it to the
   Eko team if it is outside their control). Needs time: keep the plan and look again. Unclear, or nothing else
   fits: ask the Eko team for a field agent visit rather than guess.
5. **Log one plain sentence**, for example:
   "Week 4: behind on goal at 2 reviews in a row (repeat customers -2.5 points against the holdout, where +5.0
   points was hoped for by now). Changed plan from 'Weekly voice-set order list...' and 'Take orders ahead on
   WhatsApp...' to 'A paper order book and one fixed order-and-fitting day a week' because they could not use the
   phone-based help: The phone is my husband's and he takes it to work all day..."

In the interactive game (`play.py` and the web version), the week-4 conversation now shows whether the person
was behind at week 2 and again at week 4. If so, the worker changes the plan even when the player does not ask,
and if the player says "my husband takes the phone all day" it stops the phone-based help and switches.

**The demo** (`python scenarios/replan_demo.py`, saved in `outputs/replan_demo.md`). A home tailor whose orders
stall: she shares her husband's phone, and in this scripted run he takes it to work, so she cannot use either
phone-based fix. Nothing tells the worker this in advance.

| Week | 2 | 4 | 6 |
|---|---|---|---|
| Her repeat customers vs holdout | +0.3 points | -2.5 points | +3.1 points |
| Hoped for by then | +2.5 | +5.0 | +5.0 |
| What the worker did | behind once: watch | behind twice: asked, diagnosed "could not use it, no phone in the day", switched to the paper order book | on track |

Weeks 5 to 8 against the holdout: **+6.4 points** with the change, **+1.9** in the same simulated world without
reviews. The target is +5.

**What the numbers show across many worlds** (`outputs/ablation.json`, 30 worlds each):

* In the normal simulated world, reviews change almost nothing (4.32 vs 4.33 points), because the keypad
  question at the start already corrects most wrong reasons. In the normal run the worker asked 17 progress
  questions, kept 15 plans after hearing it was starting to work, changed 1 and asked the Eko team about 1.
* In a harder world where people who share a phone or have a keypad phone cannot use phone-based help (an
  assumption, `V7`/`V8`), reviews recover part of the loss: repeat customers +2.93 points with reviews, +2.48
  without. Most of the loss remains, because for a market seller or a keypad-phone user the worker often has no
  phone-free fix on file and has to ask the Eko team.

## What is still missing

* A run against a real model (Claude Haiku or gpt-4.1-mini), to replace the stand-in's numbers with real ones.
* Phone-free fixes for market sellers and keypad-phone users, so a "no phone" diagnosis has more to switch to.
* The "behind" threshold makes the worker ask many people a progress question; in the field this should be tuned
  against how often people want to be called.
* The re-planning pace (half the target by week 2) and the effect of an unsuitable fix are assumptions.
