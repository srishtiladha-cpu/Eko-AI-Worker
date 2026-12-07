# Interactive mode: what was wrong, what changed, how it meets the brief (6 Dec 2026)

## 1. How it was checked

`scenarios/audit_interactive.py` plays every playable
persona (22) with 11 to 14 typed answers each: one fresh, plainly worded answer per reason on that
person's path (written for the audit, not taken from the training data), plus a vague answer, an
answer with a phone and account number in it, an answer with two reasons, a Hinglish answer and a
"you got it wrong" correction. 248 games in total. For each game it checks: did the run finish,
what was understood, what was finally coded, whether the plan targets the stated reason, whether a
fixable reason got no help, whether personal numbers were stored, and whether questions were left
open. Claude mode was tested end to end with a fake Claude (no network) that also returns bad
output on purpose (an unknown reason, a forbidden "approve credit" choice, a phone number in a quote).

## 2. Problems found and fixed

| # | Problem | Fix |
|---|---|---|
| 1 | "Weak network", "apps undercut me" and "supplier is late" were treated as fully outside the person's control, so they got no help at all | New "partly outside their control" group: the worker offers a real step (payment back-up plan, keeping regulars with what apps can't offer, warning regulars early and a second supplier) and passes the outside part to Eko. Those personas are now 0.5 movable in the simulation |
| 2 | Mithu (the default persona) was one of 6 people the simulator randomly makes "ignore the advice", so every game as Mithu showed no effect | In interactive mode the player decides for their own person; the random "ignores advice" draw no longer applies to them |
| 3 | The plan kept adding a "default" fix for a reason the person never gave (for example "message your customers" for someone short of cash) | Defaults are used only when no reason is known |
| 4 | The same "worker resumes / no nudge" block printed again and again | The plan prints only when it changes; the weeks are summarised once |
| 5 | The free keyword reader understood only 43 of 138 fresh answers (31%); the rest fell back to the multiple-choice question. It misses Hinglish and most everyday wording | Not fixable with keywords without cheating the evaluation. This is the main reason for Claude mode |
| 6 | With two reasons in one answer ("no money and scared of phone payments") it caught only one | Claude mode codes up to 3 reasons; keyword mode still catches one |
| 7 | After week 4, "stalled" questions to the Eko team were left open about the player, and the player never heard about them | Replaced for the player by a week-4 follow-up conversation (below); if they say it is not working and nothing else fits, a field visit is requested and the player is told |
| 8 | Some texts said "her" for men | Made neutral |
| 9 | Nothing the player said after the first answer could change the plan | Week-4 follow-up: the worker shows their own numbers, asks how it is going, and can swap in a fix that targets a new reason |

Still true and not fixed: the keyword mode is weak at reading free text (item 5), and message
templates in keyword mode are generic. The simulation's effect sizes are assumptions.

## 3. Is it a dynamic agent or a script?

**Keyword mode (free, offline).** The conversation is mostly a script: one fixed opening question,
keyword coding, then a fixed multiple-choice question if nothing was understood. What is
genuinely agentic is everything around it: it owns a goal, decides who to contact and how, plans
from evidence, uses permission-checked tools, stops to ask people, resumes, measures, re-plans at
week 4 and escalates when stuck.

**Claude mode (your own API key).** Claude decides what to ask next from your answers (up to 4
questions, then up to 3 at week 4), codes the reasons, chooses among the fixes the rules allow,
writes the message for you, and at week 4 decides with you whether to keep or change the help. Its
one-line reasoning is shown on screen. The rules stay in charge:

* only reasons from the catalogue are accepted, and their COM-B code comes from the catalogue;
* only fixes that target a reason you gave are accepted; anything else is logged and rejected;
* structural routing, consent, approvals before anything reaches customers, and forbidden tools are unchanged;
* your answers are redacted before they are sent; messages that mention loans, rewards, OTPs and
  similar are dropped and the standard template is used;
* any error (no key, no network, unexpected output) falls back to keyword mode.

**Limitation:** Claude mode has not been run against the real API, to avoid the cost of a key. The
plumbing and guard-rails were tested with a stand-in that returns scripted answers. If a key is added
later and the API rejects a request, the game says so and continues in keyword mode.

## 4. How it maps to the brief

| Brief item | Keyword mode | Claude mode adds |
|---|---|---|
| 1 Understanding the entrepreneur | Numbers pick the path; one question; keyword coding; menu fallback | Follow-up questions built on what they said; up to 3 reasons with quotes as evidence |
| 2 Goal and strategy | Owns the 3-path goal; plan per person; holdout | Choice and order of fixes reasoned per person |
| 3 Behavioural interventions | COM-B code -> intervention function -> fix (rule table) | Same table limits; message worded for the person |
| 4 Context and memory | Facts with source, trust and age; conflicts escalated; raw answers not stored | Same; only coded reasons, short redacted quotes and a one-line summary are kept |
| 5 Harness | Permission tiers, idempotent actions, checkpoints, crash recovery | Model output passes through the same guard; any failure falls back |
| 6 Inference and data | Rules vs naive Bayes vs hybrid measured | An LLM in the loop with structured output; cost printed per game |
| 7 Coordination and humans | Approvals, clarifying question, Eko hand-offs, week-4 follow-up | Week-4 decision made in conversation with the person |
| Demo video | Shows the full loop | Shows the agent adapting to what you type |

## 5. Update, 7 Dec 2026: wider reading of typed answers, and the activity panel

Found when Srishti played the web demo as Sabitri: "my customers dropped, so I don't need a loan now"
and "I forgot to call my regulars back, and I feel shy to message them" were both understood as
nothing, and the multiple-choice list had no option for either.

| Change | Before | After |
|---|---|---|
| Typed answers read with a wider phrase list (`LiveRulesClassifier`); batch runs keep the original rules | 30 interview notes never seen: at least one right reason for 9, F1 0.42 | 17 of 30, F1 0.64 |
| Same, on 67 short typed answers written for this test (English, short, Hinglish) | 15 of 67 right (22%) | 67 of 67. Optimistic: the same person wrote the answers and the word list |
| Same, on the older audit answers (`audit_interactive.py`, 204 games) | 65 of 204 understood (32%) | 204 of 204. Also optimistic: those answers were visible when the list was written |
| Multiple-choice list in the interactive mode: path options + common reasons, up to 9, and 0 = none of these | Right reason on the list for 20 to 32 of 67 answers, by path | 36 to 39 of 67, and "none of these" always lets the person go on |
| Saved batch results (`scenario_results`, `many_worlds`, `ablation`) | | Unchanged, byte for byte |

Limits: still keyword matching. It cannot follow negation ("I am not shy", "network is fine"),
misses unusual wording, and may add a second, wrong reason. Claude mode remains the real fix for
free text.

The web app now shows a **Worker activity** panel beside the conversation: the plan, every permission
check (allowed, held for approval, blocked, declined), approval requests and answers, the actions
carried out (written to the outbox, nothing really sent), and hand-offs to the Eko team (answered by
simulated people). Permission checks are logged only in the interactive mode (`trace` option), so the
batch runs are unchanged.
