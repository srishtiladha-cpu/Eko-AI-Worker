# Learning note: connecting the worker to a live language model with an API key

Version 3, 15 Dec 2026. Events, dates and numbers come from the project history (the repository, its pull requests
and the project chat).

## The concept, and why it was new to me

Almost all of this project was new to me. I come from psychology and economics, with a background in consumer
research. I had used AI at college level and with connectors, but I had never developed a prototype like this, an
autonomous AI worker. On the first day I had to ask how to test the prototype at all and how to install Python.

The one concept I chose for this note is **using an API key to connect the worker to a large language model (LLM),
so that it reasons live instead of following a fixed, rule-based (deterministic) script.**

* A **deterministic** program gives the same output for the same input, every time. The first versions of the
  worker were like this: keyword rules and a small naive Bayes classifier decided what an entrepreneur meant.
* A **language model** is reached over the internet. An **API key** is a long secret string that identifies you
  to the provider (Anthropic, OpenAI, Google), so your program may call the model and you are billed, or rate
  limited, for that use. The key must be kept out of the code and out of chat: it goes in an **environment
  variable** on a laptop, or in the hosting site's secret settings.

## What I read or watched

* YouTube tutorials on these topics.
* Conversations with people who are involved in this kind of work.
* The project's own plain-language notes, which I asked Claude to write as I went:
  `docs/09_replies_and_claude_without_key.md`, `docs/10_run_on_your_laptop.md` and
  `docs/11_gemini_personalisation_memory.md`.

## What I attempted

1. **The rule-based worker (30 Nov to 7 Dec).** Reproducible and free, which is good for testing. But when I
   played an entrepreneur myself, it often did not understand me. I typed "My customers dropped, so I don't need a
   loan now" and got a fixed menu of reasons. I wrote at the time that it "seems like it understands nothing" and
   that it should be "a dynamic agent, not just following a basic predetermined script". The audit later measured
   it: the keyword reader understood 31% of fresh typed answers (43 of 138).
2. **Claude with an API key (7 Dec).** I asked what an API key is and what it is needed for. Anthropic's API needs
   prepaid credit, and I wanted a free route, so the Claude mode was built but not run against the real API.
3. **An offline stand-in (11 Dec).** After feedback that said "definitely try an LLM", I chose an offline mock for the demo first. It answers in the same format as a model but is a
   hand-written program, not a model.
4. **Claude without a key (12 Dec).** I asked for Claude in the back end without an API key. It was built to use
   Claude Code signed in on my computer. The catch: it only works on a computer where Claude Code is installed and
   signed in, so it could not run on the public Streamlit and Vercel sites that reviewers would use.
5. **Gemini with a free API key (14 Dec).** I first asked about an OpenAI key, which also needs billing, then chose
   Google Gemini because AI Studio gives a free key. I created the key, learned where to type
   `$env:GEMINI_API_KEY="..."` in PowerShell, installed `google-genai`, and ran `python play.py P01 --gemini`.
   Then I added the key to the Streamlit app's Secrets and the Vercel project's Environment Variables so the live
   sites could use it, without the key ever being in the code or the chat.

## What failed

* **My first run did not start:** "can't open file play.py". The ZIP had unzipped into a folder inside a folder
  of the same name, so I was one folder too high.
* **The first real Gemini run worked, but badly in places.** Gemini made 12 calls, greeted Sunita by name and
  used her falling repeat rate. But at the week-4 call I answered "bad" and asked for options twice, and all I got
  back was "Namaste.". The likely cause: the answer format asked the model for what to *say* before its
  *reasoning*, so it chose its words before thinking, and nothing checked the reply before showing it.
* **It did not use what it knew.** The prompt carried only one of her numbers, her goal was missing because of a
  wrong key in the code, and after one vague "yes" the call ended in the same 9-reason menu everyone got.
* **On the live site, Gemini was not actually running.** I typed "I don't know. Can you help me identify
  problems" and got the scripted menu. The Streamlit app still started on the offline stand-in, and the Vercel app
  had no Gemini code yet. Having a key set was not enough: the app also had to be told to use it.
* Smaller problems: the worker's reasoning showed internal codes such as `no_remote_ordering`; Streamlit showed
  an import error after an update until the app was rebooted; the Vercel page reported 0 tokens used.

## What changed (and what I now understand)

1. **A live model needs rules around it.** The model now proposes and the rules decide: it must answer in a fixed
   JSON format, only fixes on the allowed list can be chosen, and every reply is checked. An empty or
   greeting-only reply is sent back with the reason (up to 3 tries), and then the rules ask a real question or
   show numbered options instead.
2. **The model is only as good as the context it is given.** Every prompt now has a role, the task, the output
   format, and labelled sections for her profile, the memory of earlier steps and this conversation. The order of
   fields matters too: reasoning now comes before the reply.
3. **Keep both approaches, for different jobs.** The batch evaluation still runs deterministically, so its numbers
   can be reproduced exactly. The live conversation runs on Gemini. If the key is missing or the free daily quota
   is used up, the offline stand-in takes over and the page says so.
4. **Keys are secrets and data has a cost.** Keys live in environment variables or the host's secret settings.
   Google's free tier may use what is sent to improve its products, which is acceptable for synthetic people but
   not for real entrepreneurs (use a paid key there).
5. **Testing with a fake model is not the same as testing with the real one.** Many checks passed against a fake
   Gemini, yet my first real run exposed the "Namaste." problem. After the fixes, a full game on the Vercel site
   with real Gemini reached week 4, offered 3 numbered options, and changed the plan when one was picked.
6. **Still not done:** Gemini's accuracy at reading reasons has not been measured. `python
   scenarios/compare_classifiers.py --llm gemini` (about 100 calls) would give that number.

The hardest part of the whole project was tailoring and contextualising the help to each person. The prototype
kept giving the same deterministic answers; working with a live language model, with rules around it, is what got
past that.
