# Replies are understood, a "no" is respected, and Claude with no API key (12 Dec 2026)

## What went wrong

Playing Imran (P18), you were asked to approve "Set up 'order by WhatsApp or missed call' and a message telling
regulars". You declined and wrote "This doesn't seem strong enough". Three things then happened, all in the code:

1. The web page only had Approve / Decline buttons. Your reason was saved, but **nothing ever read it**.
2. A decline only stopped that one message. The worker **carried on with the rest of its plan** and chose
   nothing else to replace it.
3. At the week-4 follow-up the worker looked for "something else to try", and the declined fix was still on
   its list, so **the same idea came back** and you were asked to approve it again.

## What the worker does now

* **You can answer in your own words.** "Answer in my own words" is the first option on the approval question
  (Streamlit, the Vercel page and `play.py`). A language model reads what you meant: yes, no (and why), yes with
  your own wording for the message, a question, or unclear. The rules then check that reading: anything doubtful
  becomes "unclear", never "yes", and the worker asks again with nothing sent.
* **A no is final for the run.** The declined fix is never offered again, at week 4 or later.
* **The reason is used.** The model reads why you said no (not strong enough, too much effort, customers won't
  like it, cannot use the phone, already doing it). The rules list the fixes still allowed for the reasons you gave
  earlier (and that suit you, and that you have not said no to). The model picks the one that best answers your
  reason and writes a short message. The new suggestion is **asked**, not just done, even if the rules would allow
  the worker to send it on its own.
* **It stops guessing.** After two no's, or when nothing else on file fits, the worker asks an Eko field agent to
  talk with you. For Imran nothing else fits (his reasons were late stock and no way to order by phone), so that is
  what now happens: "you said no ... so the worker will not do it. Nothing else on file fits, so it asked an Eko
  field agent to talk with you."
* The Decline button with a typed reason works the same way.
* The 29 simulated people in the batch runs keep the earlier behaviour (a no is recorded and never re-offered, but
  no replacement is added), so the saved results in `outputs/` stay exactly reproducible. `run_all.sh` was run
  after the change and only the timing figures moved. Option `replan_on_decline=True` turns it on for them too.

## Claude in the backend, with no API key

`claude-cli` is a new choice for the language model. It runs Claude Code's non-interactive mode
(`claude -p --output-format json --json-schema ...`) as a small helper program and uses the login you made once by
running `claude` in a terminal. So there is **no API key**; use counts against your Claude plan's limits.

How to turn it on, on your own computer:

1. Install Claude Code and run `claude` once to sign in.
2. Then any of: pick "Claude, through Claude Code signed in on this computer" on the Streamlit page (it is the
   default when Claude Code is found); `python play.py P18 --llm=claude-cli`; or set `EKO_LLM=claude-cli`.
   Add `--claude` (or the "Let Claude run the whole conversation" switch) for Claude to run the whole
   conversation the same keyless way. `EKO_CLAUDE_MODEL` chooses the model (default `haiku`, the fastest).

What Claude does there: reads the reasons in your answers, reads your replies to "may I go ahead?", chooses a
different fix after a no and words its message, and diagnoses why a plan is not working. Only for the person
playing: the 29 simulated people stay on the offline stand-in, because each Claude call takes a few seconds.

Safety: Claude gets **no tools** (`--tools ""`), so it can only answer, never read files or run commands. It runs
in an empty temporary folder, with no saved session, and `ANTHROPIC_API_KEY` is removed from its environment so
your login is used. Answers are redacted before they are sent, and the rules check everything it returns.

Limits, honestly:

* It only works where Claude Code is installed and signed in. On Streamlit Cloud or Vercel it is not, so those
  sites keep the offline stand-in. Signing Claude Code in on a shared server would put every visitor's use on
  your personal plan, so that is not recommended.
* Each call starts a helper program, so expect a few seconds per answer.
* If Claude cannot answer (not installed, not signed in, offline, too slow), the offline stand-in answers and the
  page says "Claude could not answer just now (...), so the offline stand-in read your answer instead."

## What was tested, and what was not

* `python scenarios/test_replies.py`: 47 checks, all pass. They cover reading replies, the rules' checks, the
  Imran case from the screenshot (declined, never asked again, nothing sent, a person asked), a two-no game with
  an unclear reply in between, the Decline button, the batch runs, and the Claude Code plumbing.
* The Claude Code checks use a **fake `claude` program**, so they test how the worker calls Claude Code and reads
  its answer, not what real Claude would say.
* The real `claude` command was called from the worker in the build environment: Claude Code is installed there
  but **not signed in**, so it answered "Authentication error", and the worker fell back to the offline stand-in
  as designed. **No answer from real Claude has been seen yet.** The first run on a signed-in laptop is the real test.
* The existing checks still pass (`scenarios/test_new_features.py`, 19 checks) and `run_all.sh` reproduces the
  saved results.
* The offline stand-in's reading of replies uses hand-written patterns, written by the same person (Claude) who
  wrote the test sentences, so it will miss some real replies. That is the reason to use real Claude.
