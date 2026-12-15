# Concept note: the Eko Growth Worker

15 Dec 2026, by Srishti. A one-page summary of the idea; the details are in `01_design.md` (design),
`02_architecture.md` (architecture) and `03_evaluation_report.md` (results).

## The problem

Micro-entrepreneurs who sell through Eko (vegetable sellers, home tailors, kirana shops, SHG canteens) often lose
regular customers, see sales stay flat, or stop using a service that would help them. The numbers show *that* this
is happening, but not *why*: the reason may be care work that limits opening hours, shyness about following up
with customers, a shared phone, a late supplier or a new competitor. Generic nudges miss most of these reasons, and
a field team cannot sit with every entrepreneur every week.

## The idea

An AI worker that owns one business goal for a group of entrepreneurs and works toward it on its own, while
involving people where it should. It treats each person as a researcher would: **numbers decide what is happening,
the person's own words decide why.**

1. **Notice.** From each person's records it picks one of three paths: losing repeat customers, flat sales, or
   stopped using a service. A random holdout group gets no help, so the effect can be measured.
2. **Ask.** It checks in by voice (WhatsApp voice note, an IVR call for feature phones, or an Eko field agent for
   people without a phone of their own) and asks why. A live language model (Google Gemini) runs the conversation.
3. **Diagnose.** It codes each reason with **COM-B** (is it Capability, Opportunity or Motivation?), and asks one
   simple multiple-choice question when it is not sure instead of guessing.
4. **Act.** It chooses help that targets that reason, designed with **EAST** (Easy, Attractive, Social, Timely) and
   checked against the person's situation: no market-day message for a home tailor, no WhatsApp for a keypad phone.
   It carries out low-risk steps itself; anything that reaches customers needs the entrepreneur's OK; credit,
   prices and Eko-funded rewards are never its decision.
5. **Review and adapt.** At weeks 2, 4 and 6 it compares each person with where they should be. If someone is
   behind twice, it asks how it is going, offers options that fit them, and changes the plan, recording why.
6. **Measure.** After 8 weeks it compares the helped group with the holdout, per path and overall, and reports
   misses as honestly as successes.

## Where people come in

The entrepreneur approves anything that reaches their customers, can say no (and the no is final), and can correct
what the worker understood. An Eko team member is asked when sources disagree, when someone has no phone or has
not consented, when a topic is sensitive (such as who controls the money), when a reason is outside the person's
control, and after two no's. The worker waits only for that one person or action and carries on with the rest.

## Why it can be trusted

A permission guard that says no by default; a memory that records every action so a crash or restart never repeats
one; personal numbers removed before anything is stored or sent to a model; and rules that check everything the
language model proposes. The live model makes the conversation understand people; the rules keep it safe and keep
the measured results reproducible.

## What the prototype shows so far

On 30 synthetic entrepreneurs (no real people or data), in one simulated run: every person was put on the right
path, the reason was read correctly for 80%, 92% of the help targeted a real reason, and there were no duplicate,
forbidden or unapproved actions. Sales rose 4.6% against the holdout (target 5%), repeat-customer rate 3.0 points
(target 5) and re-adoption reached 25% (target 35%); across 200 simulated worlds the sales target is met 78% of
the time. The biggest lever was simply asking one clear question when unsure. All effect sizes are assumptions, so
these results show the worker's logic, safety and measurement, not that the help works on real people.

## What would come next

A small field pilot with 5 to 10 consenting entrepreneurs to test the questions, the help and the wording in their
own languages; measuring the live model's accuracy and cost; bundling approvals into one weekly voice note so
people are not asked too often; and a larger holdout so results can reach statistical significance.
