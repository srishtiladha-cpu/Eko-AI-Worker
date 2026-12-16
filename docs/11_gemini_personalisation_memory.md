# Gemini, help that fits the person, and a worker that remembers (14 Dec 2026)

This note explains four changes from Srishti's review, in plain words: what was built, how to use it, and what has
and has not been tested. It builds on the 11 Dec and 12 Dec changes (`08_...` and `09_...`), which first added
personal fixes, a language-model layer and re-planning.

Words used here:

* **Prompt**: the instructions and information sent to a language model for one step.
* **Critic** (or reviewer): a second check that reads the help the model proposed and rejects anything that does
  not fit the person.
* **Memory**: the SQLite file each run keeps (`memory.sqlite`). It now also holds everything said with each person.
* **Offline stand-in**: the small built-in program that answers in the same format as a language model, with no key.
  It is not a language model.

## 1. Gemini as the language model (free key)

**What changed.** Google Gemini is now a back end next to Claude, for every model step: running the conversation,
reading reasons, reading a reply to "may I go ahead?", choosing a fix after a no, and diagnosing why a plan is behind.

**How to use it.**

1. Get a free key: sign in at [aistudio.google.com/apikey](https://aistudio.google.com/apikey) with a Google
   account and press "Create API key".
2. Install the library once: `pip install google-genai`.
3. Put the key in an environment variable called `GEMINI_API_KEY`:
   * macOS / Linux: `export GEMINI_API_KEY="your-key"`
   * Windows PowerShell: `$env:GEMINI_API_KEY="your-key"`
4. Run, for example:
   * `python play.py P01 --gemini`: Gemini runs the whole conversation and reads every answer.
   * `python play.py P01 --llm=gemini`: only the reading of your answers uses Gemini.
   * `python scenarios/compare_classifiers.py --llm gemini`: Gemini in the side-by-side comparison of readers.
   * `python scenarios/replan_demo.py --llm gemini`: the re-planning demo with Gemini reading the tailor's answers.
   * Web version (Streamlit): add `GEMINI_API_KEY = "your-key"` to `.streamlit/secrets.toml` (on your laptop) or to
     the app's secrets (Streamlit Cloud), or to the Vercel project's environment variables. The check-in then
     offers "Gemini runs the conversation" next to the Start button (16 Dec 2026: the same page on both sites).

**Model.** The default is `gemini-3.5-flash-lite`, a model on Google's current model list
([ai.google.dev/gemini-api/docs/models](https://ai.google.dev/gemini-api/docs/models), checked 14 Dec 2026) with a
free tier. Set `GEMINI_MODEL` (or `--model=` in `play.py`) to use another, for example `gemini-3.8-flash`. Google does
not print the free-tier limits per model in its docs; it says to look them up in AI Studio. Third-party pages
(December 2026) report about 15 requests a minute and 500 a day for Flash-Lite, and far fewer a day for Flash, which
is why Flash-Lite is the default. Check your own limits in AI Studio.

**Rate limits.** The free tier allows few requests a minute. When Gemini answers "too many requests" (HTTP 429),
the worker waits and tries again, up to 5 times: it uses the wait Google asks for when the answer gives one, and
otherwise waits 2, 4, 8, 16 then 32 seconds (plus a random second). Passing server errors (500, 503, 504) are
retried the same way. A used-up **daily** quota is not retried, because it only resets at midnight Pacific time:
the worker says so and the offline stand-in answers for the rest of the game, so the demo never stops. The
comparison script never switches to the stand-in: a failed call counts as "read nothing", so its numbers are
Gemini's own.

**Privacy.** Phone, account and Aadhaar-like numbers are removed before anything is sent, as before. Google's terms
for the free tier say it may use what is sent to improve its products, that people may read it, and ask users not to
send personal information. That is fine for this project's synthetic people. For real entrepreneurs, use a paid key
(or Claude).

**Claude still works** exactly as before (`--claude`, `--llm=claude-cli`, `ANTHROPIC_API_KEY`), and the free keyword
mode still needs nothing at all. If both keys are set, Claude is used unless `EKO_LLM=gemini` says otherwise.

## 2. Help that fits the person, checked twice

**The problem.** The 11 Dec change stopped the worker *choosing* a market-day fix for a home tailor. But when a
language model words the help, it can still write the wrong thing for the right fix ("see you at the Tuesday market"
to someone who stitches at home), and it only saw a short summary of the person.

**What changed** (`worker/llm.py`, `worker/personalize.py`, `worker/agent.py`).

* **Every prompt has the same shape.** The system prompt gives the ROLE, the TASK with its rules, and the OUTPUT (a
  JSON schema the back end enforces, so the model can only answer in that shape). The message gives the context in
  labelled sections: `<profile>` (business, where they work, whether they make each order, phone, what they told us
  they cannot do, their goal), `<memory>` (everything from earlier steps, see 3), `<conversation>` (this call so far),
  and the task's own input (for the plan: the reasons, the fixes the rules allow, and the fixes ruled out with why).
* **A critic checks the plan before anything is sent.** After the model proposes help:
  1. the rules check each fix and its wording against the profile (`message_problems`): no market or stall for
     someone who works from home or goes to customers, no WhatsApp or photos for a keypad phone, no "use your phone
     today" for someone who told us they have no phone in the day, no "regular customers" for someone who sells to
     one buyer;
  2. a second model call, a strict reviewer, checks each proposal against the profile and memory, and rejects help
     that is generic, assumes things the person does not have, ignores what they said, promises money, or is too long.
* **Rejected help is rewritten.** The model gets its rejected drafts back with the reason, and tries again (at most
  twice). Whatever still fails is dropped; if nothing is left, the rules' own plan and wording stand. Each try is
  logged (`plan_critic` in the memory, and `plan["critic"]`).

**Tested** with a fake Gemini (no network) that first words the tailor's help for a market: the rules reject it,
the plan is rewritten, and the message she gets is for someone who works from home
(`scenarios/test_gemini_and_memory.py`). In the normal batch run, none of the messages to people who work from home
mention a market or stall.

## 3. A worker that remembers what was said

**The problem.** Each step started almost from scratch: the plan prompt saw a one-line summary of the check-in, and
the week-4 review saw only the latest answer.

**What changed** (`worker/memory.py`, `worker/agent.py`).

* **Everything said is stored.** A new `conversation` table in the SQLite memory keeps, in order, the worker's
  questions and each person's answers: check-in conversations (every turn, when a model runs them), confirmations,
  keypad choices, yes or no to each suggestion and the reason for a no, week-4 answers and progress answers. Phone,
  account and Aadhaar-like numbers are removed before writing. If an answer touches who controls the money or the
  account, it is replaced by a note and not stored word for word (the existing rule for that sensitive topic).
* **The memory goes into every later prompt.** `memory_context()` turns it into a short summary: profile, what they
  told us they cannot do, reasons on file with their own words, fixes ruled out, help so far, what they said no to and
  why, each progress review, and the last 14 things said. It is sent as the `<memory>` section to the check-in, the
  plan and its critic, the week-4 call, the reading of a "may I go ahead?" reply, the choice after a no, and the
  diagnosis of a plan that is behind.
* **Privacy change to note.** Earlier docs said raw answers are not stored. They now are, redacted as above, because
  the worker cannot personalise later steps without them. Each run's memory file stays on the machine that ran it.

## 4. The week-4 review changes the plan, and shows why

The re-planning from 11 Dec stays as it was: reviews at weeks 2, 4 and 6; behind twice in a row, the worker asks how
it is going, diagnoses why, and changes the plan within the rules. What is new is that the diagnosis now sees the
whole memory, and the demo shows it.

`python scenarios/replan_demo.py` (saved in `outputs/replan_demo.md`): Sunita, a home tailor, is behind at weeks 2 and
4. Asked, she says "The phone is my husband's and he takes it to work all day". The demo shows the plan before
(voice-set order list, WhatsApp pre-orders), the plan after (a paper order book with one fixed fitting day), the one-line
reason, and the exact memory summary the diagnosis prompt received: her first reason, the fix ruled out for her, the
plan she agreed to, both reviews and her answer. Weeks 5 to 8 against the holdout: +6.4 points with the change,
+1.9 without (simulated; the effect sizes are assumptions in `worker/config.py`).

## What was and was not tested

* `python scenarios/test_gemini_and_memory.py`: 25 checks, all passing. Gemini is a **fake client** in these checks:
  request shape, answer parsing, retries after a 429 (with Google's own wait) and a 503, no retry on a daily limit,
  giving up after 6 tries, falling back to the stand-in, the critic loop, the stored conversation and the memory in
  prompts.
* One real request was sent to Google's Gemini API with a made-up key: the API answered "API key not valid", and the
  worker switched to the stand-in and said why. So the connection and the error handling work.
* **Not tested: a real Gemini answer.** No Gemini key was available here, so no claim is made about how well Gemini
  reads these notes, words the help or follows the critic. Run `python scenarios/compare_classifiers.py --llm gemini`
  with your key to get real numbers (about 100 calls, roughly 7 minutes on the free tier).
* `bash run_all.sh` was rerun: the batch results (scenarios, 200 worlds, ablation, interactive audit) are unchanged,
  because the batch runs use the offline stand-in and the rules' plan; only `replan_demo.md` gained the memory section.
* The existing checks still pass: `test_new_features.py` (19), `test_replies.py` (47), and the Claude-mode test with a
  fake Claude.
