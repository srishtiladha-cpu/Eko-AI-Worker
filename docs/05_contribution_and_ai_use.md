# Personal contribution and use of AI tools

Version 3, 15 Dec 2026. Section 1 is based only on Srishti's own answers (15 Dec). Sections 2 to 4 record what the
project history shows (the repository, its pull requests and the project chat). `[Square brackets]` mark the few
points still to confirm.

## 1. What I personally designed and delivered

* **The idea, the personas and the scenarios.** I defined what the worker should do and for whom: the goal around
  repeat customers and re-adopting services, the 30 micro-entrepreneur personas, and the scenarios it is tested
  on.
* **The behavioural framework.** I evaluated other ways of reasoning about behaviour before choosing. The options we
  discussed on 1 Dec were:
  * **COM-B** (Capability, Opportunity, Motivation): diagnoses *which* of the three is missing for a person;
  * **the Fogg model** (motivation, ability and a prompt at the same moment): simple, suited to reminders and
    nudges, but it does not capture opportunity gaps such as time, cash or phone access;
  * **EAST** (Easy, Attractive, Social, Timely): a checklist for *designing* a fix, but it does not diagnose;
  * **the Theory of Planned Behaviour** (attitude, social norms, perceived control): better suited to surveys.

  I chose **COM-B to diagnose and EAST to design**: COM-B gives one clear diagnosis per entrepreneur, EAST turns it
  into a message or action, and for rural women opportunity (time, cash, phone access) and social norms often
  matter most, which COM-B captures and Fogg does not. The worker later linked COM-B to intervention types with the
  Behaviour Change Wheel (Michie, van Stralen and West, 2011).
* **The design and look.** The design choices were mine: I gave the direction on aesthetics for both web apps
  (warm pastel tones, a Garamond-style serif instead of rounded fonts, one coherent palette, readable italics) and
  asked for design skills to be used.
* **Testing and direction.** I played the worker as different entrepreneurs, on my laptop and on the live sites,
  and reported what went wrong; section 3 lists what that changed.
* **The hardest part** was tailoring and contextualising: making the help fit each person. The prototype kept
  giving the same deterministic answers, and I had to work with a language model (first Claude, then Gemini with a
  free API key) to get past it.
* **My starting point.** Before this I had used AI at college level and with connectors, but I had never developed
  a prototype like this, an autonomous AI worker.
* **What I did not do myself.** `[Confirm: I did not write the Python code by hand; Claude wrote it from my
  directions, and I tested it and decided what to change.]`

## 2. How I used AI tools

I used two AI tools: **Claude** and **Gemini**.

* **Claude (Anthropic), through Claude Code in a Claude project.** A coordinator chat took my requests and started
  separate work threads (build, deploy, design, review). Claude wrote the code (worker, memory, tools and permission
  guard, simulator, scenarios, both web apps), ran the tests, opened pull requests on GitHub, and drafted these
  documents. I approved the merges.
* **Claude as a tutor.** I asked it to explain things I did not know in plain words: the assignment's frameworks
  (COM-B, EAST), what an API key is, how to unzip and run the project, how to use GitHub, Streamlit and Vercel, and
  what each results table means.
* **Google Gemini as the worker's model**, not as a development tool: with my free API key it runs the live
  conversation, reads reasons and replies, and words the help on both live sites.
* **Design skills.** On 14 Dec I asked Claude to use design skills for the web interface and pointed it to the
  open-source `Owl-Listener/designer-skills` repository.
* **How I checked AI output:** by playing the worker as an entrepreneur, on my laptop and on the live sites, and
  comparing what happened with what should have happened; and by asking whether the numbers on the results page
  were real.
* **Data:** no real personal, customer or financial data was given to any AI tool. All 30 entrepreneurs are
  synthetic.

## 3. Problems I found in AI-generated work, and what changed

All from the project history; edit the wording to your own.

| Date | What I noticed | What changed |
|---|---|---|
| 6 Dec | "You are flagging everything as no nudge" | Reasons partly outside a person's control now get a step they can take plus a note to Eko |
| 6 Dec | The interactive worker followed a predetermined script instead of acting like a dynamic agent | Interactive mode reads typed answers, reads back what it understood, and has a model-led mode |
| 7 Dec | "Where are the approvals? permissions? executions?" | A Worker activity panel shows each permission check, approval and simulated action |
| 7 Dec | "Are you just making up the numbers?" on the results page | The results page was rebuilt from the saved outputs, with plain-language explainers |
| 12 Dec | Playing Imran, I declined a suggestion and it carried on with a pre-built script | Replies are read in your own words; a no is final, its reason is used, and a field agent is asked after two no's |
| 14 Dec | Real Gemini run: "Namaste." as the whole week-4 reply, and a generic 9-reason menu | Replies are checked and retried; numbered options; the check-in uses all her numbers and her goal |
| 14 Dec | On the live site, "I don't know, can you help me?" got the scripted menu | Gemini on by default on both sites, and a real answer to "help me" |
| 14 Dec | The reasoning line showed internal codes such as `no_remote_ordering` | Plain-language labels |

Problems Claude found and fixed in its own work during the build (also recorded in earlier versions of these notes):
a message template that promised "double commission" and a refund (both unauthorised), keyword rules that had
leaked phrasings from the test set, a privacy scan that raised false alarms, and a week-4 review that did nothing
in batch runs.

## 4. Feedback from others

`[On 11 Dec and 14 Dec you pasted suggestions (more personal fixes, try an LLM, show re-planning; explain decisions,
sharper behavioural reasoning, show all 30, inspectable memory, who acts vs suggests, better UI). Say who gave them,
for example an Eko reviewer or a mentor, so it is clear which ideas were yours and which you responded to.]`
