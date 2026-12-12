"""Checks for the 12 Dec 2026 fixes: the worker understands replies, a "no" is respected and leads to a
different suggestion, and Claude can be used with no API key (through Claude Code's `claude -p`).

  python scenarios/test_replies.py        # no network, no key, a few seconds

The Claude Code checks use a FAKE `claude` program (a stand-in function), so they test how the worker
calls Claude Code and reads its answer, not what real Claude would say.
"""
import json, os, shutil, subprocess, sys, tempfile
os.environ.setdefault("EKO_FAST_DB", "1")
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
from webapp.game import Game                                       # noqa: E402
from worker import config as C                                     # noqa: E402
from worker.agent import Worker                                    # noqa: E402
from worker.humans import default_policy                           # noqa: E402
from worker.llm import ClaudeBrain                                 # noqa: E402
from worker.llm_tasks import ClaudeCLI, WithFallback, make_llm, validate_reply  # noqa: E402
from worker.mock_llm import MockLLM, understand_reply              # noqa: E402

DATA = os.path.join(ROOT, "data")
ok = 0


def check(cond, what):
    global ok
    assert cond, what
    ok += 1
    print("  ok ", what)


def play(eid, replies, reader=None, checkin="I am scared to call or message customers, I feel awkward reminding "
                                           "them. Also cooking and the kids take my mornings", decline_button=None):
    """Play one game to the end. replies: what you type at each 'may I go ahead?' (default 'yes')."""
    g = Game(eid, reader=reader)
    asked = []
    for _ in range(25):
        h = g.current()
        if h is None:
            break
        k = h["kind"]
        if k == "live_checkin":
            g.answer({"transcript": checkin, "channel": "typed"}, checkin)
        elif k == "live_confirm":
            g.answer({"correct": True}, "Yes")
        elif k == "clarify":
            g.answer({"choices": ["1"]}, "1")
        elif k == "approval":
            asked.append(h["id"])
            if decline_button and len(asked) == 1:
                g.answer({"decision": "decline", "reason": decline_button}, "Decline")
            else:
                g.reply_to_approval(replies.pop(0) if replies else "yes")
        elif k == "live_midpoint":
            g.answer({"transcript": "it is ok", "working": True}, "ok")
        else:
            g.answer({"ack": True})
    return g, asked


def outbox(g):
    """What the worker 'sent' about the person playing (the file also holds the 29 simulated people)."""
    p = os.path.join(g.dir, "play", "outbox.jsonl")
    rows = [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()] if os.path.exists(p) else []
    return [r for r in rows if r.get("entity") == g.eid]


print("Reading replies (offline stand-in)")
for text in ["This doesn't seem strong enough", "no", "nahi chahiye", "not now", "I don't want this",
             "My customers will get annoyed by messages", "I don't have whatsapp"]:
    check(understand_reply({"reply": text})["intent"] == "decline", f"'{text}' is read as no")
for text in ["yes", "ok go ahead", "haan theek hai", "sounds good", "no problem, send it"]:
    check(understand_reply({"reply": text})["intent"] == "approve", f"'{text}' is read as yes")
r = understand_reply({"reply": "Send this instead: 'Namaste, order by missed call'"})
check(r["intent"] == "change_wording" and r["new_wording"].startswith("Namaste"), "own wording is picked up")
check(understand_reply({"reply": "hmm"})["intent"] == "unclear", "'hmm' is unclear, not yes")
check(understand_reply({"reply": "Will customers have to pay?"})["intent"] == "question", "a question is not a yes")
check(understand_reply({"reply": "This doesn't seem strong enough"})["concern"] == "not_strong_enough",
      "the reason 'not strong enough' is understood")

print("The rules check every reading")
check(validate_reply({"intent": "send everything"})["intent"] == "unclear", "an unknown intent becomes unclear")
check(validate_reply({"intent": "change_wording", "new_wording": ""})["intent"] == "unclear",
      "own wording with no words becomes unclear")
check(validate_reply({"intent": "decline", "prefer": "approve_credit"}, ["order_planner"])["prefer"] is None,
      "a preferred fix that the rules do not allow is dropped")

print("The bug from the screenshot: Imran declines 'order by WhatsApp or missed call'")
g, asked = play("P18", ["This doesn't seem strong enough"],
                checkin="Customers want to order from home, they cannot reach me when I am out, and parts come "
                        "late from the wholesaler")
w = g._worker()
items = [it for it in w.state["items"].values() if it["eid"] == "P18"]
check(any(it["iv"] == "whatsapp_ordering" and it["status"] == "declined" for it in items), "the fix is marked declined")
check(sum(1 for h in asked if "whatsapp_ordering" in h) == 1,
      "it is NOT proposed again later (before the fix it came back at week 4)")
check(not any(r["tool"] == "draft_customer_messages" and r["args"].get("intervention") == "whatsapp_ordering"
              for r in outbox(g)), "nothing about it was sent")
check(w.state["declines"]["P18"][0]["reason"] == "This doesn't seem strong enough", "the reason is kept")
check(any(h["kind"] == "declined_no_alternative" for h in w.m.handoffs() if h["entity"] == "P18"),
      "nothing else fits him, so a person from Eko is asked instead of the worker carrying on")
check("will not do it" in (w.state["plan"]["P18"].get("note") or ""), "the plan says plainly it will not do it")
shutil.rmtree(g.dir, ignore_errors=True)

print("A 'no' leads to a different suggestion, which is asked for, not just done")
g, asked = play("P09", ["This doesn't seem strong enough", "hmm", "no, too much effort", "yes"])
w = g._worker()
d = w.state["declines"]["P09"]
check(len(d) == 2 and d[0]["replaced_by"] and d[0]["replaced_by"] != d[0]["iv"], "first no -> a different fix")
first_new = [it for it in w.state["items"].values() if it["iv"] == d[0]["replaced_by"] and it.get("replaces")]
check(first_new and first_new[0].get("ask_first") and any(d[0]["replaced_by"] in h for h in asked), "the replacement waits for their OK even though the rules allow it")
check(asked.count(asked[1]) == 2, "an unclear reply ('hmm') sends nothing and the same question is asked again")
check(d[1]["concern"] == "too_much_effort" and d[1]["replaced_by"] not in (d[0]["iv"], d[1]["iv"]),
      "second no ('too much effort') -> yet another fix, never one already declined")
declined = {x["iv"] for x in d}
check(not any(r["args"].get("intervention") in declined for r in outbox(g)), "nothing declined was ever sent")
check(any(it["iv"] == d[1]["replaced_by"] and it["status"] == "done" for it in w.state["items"].values()),
      "the one they said yes to went ahead")
shutil.rmtree(g.dir, ignore_errors=True)

g, asked = play("P09", [], decline_button="I don't think it will help")
d = g._worker().state["declines"]["P09"]
check(d[0].get("replaced_by") and d[0]["concern"] == "not_strong_enough",
      "the Decline button with a typed reason works the same way (reason read, new fix chosen)")
shutil.rmtree(g.dir, ignore_errors=True)

print("Batch runs keep the earlier behaviour (the saved results stay reproducible)")
out = tempfile.mkdtemp()
w = Worker("batch", DATA, out, options={})
for _ in range(25):
    if w.run() == "DONE" or w.state["status"] == "DONE":
        break
    from worker.humans import answer_all
    answer_all(w.m)
    w = Worker("batch", DATA, out, options={})
check(not any(d.get("replaced_by") for v in w.state.get("declines", {}).values() for d in v),
      "simulated people: a no is recorded and never re-offered, but no replacement is added")
shutil.rmtree(out, ignore_errors=True)

print("Claude with no API key, through Claude Code (fake `claude` program)")
calls = []


def fake_claude(answer, is_error=False, rc=0, raw=None):
    def run(cmd, input=None, capture_output=None, text=None, timeout=None, cwd=None, env=None):
        calls.append({"cmd": cmd, "input": input, "env": env, "cwd": cwd})
        body = raw if raw is not None else json.dumps(
            {"type": "result", "is_error": is_error, "result": "Not logged in" if is_error else "",
             "structured_output": answer, "usage": {"input_tokens": 120, "output_tokens": 30}})
        return subprocess.CompletedProcess(cmd, rc, body, "")
    return run


os.environ["ANTHROPIC_API_KEY"] = "sk-test-should-not-be-passed"
cli = ClaudeCLI(binary="/usr/bin/claude-fake", runner=fake_claude(
    {"intent": "decline", "reason": "not strong enough", "concern": "not_strong_enough", "prefer": "none",
     "new_wording": "", "explanation": "polite no"}))
out = cli.run("understand_reply", {"request": "x", "reply": "This doesn't seem strong enough", "alternatives": []})
c = calls[-1]
check(out["intent"] == "decline", "the answer is read from Claude Code's structured_output field")
check(c["cmd"][:2] == ["/usr/bin/claude-fake", "-p"] and "--json-schema" in c["cmd"], "runs `claude -p` with a JSON schema")
check(c["cmd"][c["cmd"].index("--tools") + 1] == "", "Claude gets no tools: it can only answer")
check("ANTHROPIC_API_KEY" not in c["env"], "no API key is passed: the computer's Claude Code login is used")
check("This doesn't seem strong enough" in c["input"], "the reply is sent on standard input")
check(cli.usage["calls"] == 1 and cli.usage["input_tokens"] == 120, "usage is counted")
del os.environ["ANTHROPIC_API_KEY"]

bad = ClaudeCLI(binary="/usr/bin/claude-fake", runner=fake_claude(None, is_error=True, rc=1))
try:
    bad.run("understand_reply", {"reply": "yes", "alternatives": []}); raised = False
except RuntimeError as e:
    raised = "Not logged in" in str(e)
check(raised, "not signed in -> a clear error, not a made-up answer")
wf = WithFallback(bad, MockLLM())
check(wf.run("understand_reply", {"reply": "yes", "alternatives": []})["intent"] == "approve"
      and wf.fallbacks == 1 and "Not logged in" in wf.last_error,
      "with the fallback, the offline stand-in answers and the failure is written down")
check(make_llm("claude-cli", client=fake_claude(None, raw="garbage")).run(
      "understand_reply", {"reply": "no", "alternatives": []})["intent"] == "decline", "garbage output -> fallback")

saved = os.environ.get("PATH", "")
os.environ["PATH"] = "/nonexistent"
os.environ.pop("EKO_CLAUDE_BIN", None)
m = make_llm("claude-cli")
check(m.provider == "mock" and "not installed" in m.unavailable, "Claude Code not installed -> offline stand-in, and it says why")
os.environ["PATH"] = saved

print("A whole game with Claude (fake) reading the replies")


def fake_router(cmd, **kw):
    schema = json.loads(cmd[cmd.index("--json-schema") + 1])
    props = schema["properties"]
    if "intent" in props:
        ans = {"intent": "decline", "reason": "not strong enough", "concern": "not_strong_enough", "prefer": "none",
               "new_wording": "", "explanation": "polite no"} if not calls_seen["declined"] else \
              {"intent": "approve", "reason": "", "concern": "none", "prefer": "none", "new_wording": "", "explanation": "yes"}
        calls_seen["declined"] = calls_seen["declined"] or ans["intent"] == "decline"
    elif "choice" in props:
        ans = {"choice": props["choice"]["enum"][-1], "why_for_this_person": "different help",
               "message_to_entrepreneur": "Thank you for telling me. Here is another idea.", "reasoning": "fits"}
    elif "cause" in props:
        ans = {"cause": "needs_time", "unusable": [], "constraint": "none", "new_reasons": [], "explanation": "early"}
    else:
        ans = {"barriers": [{"id": "fear_contact", "confidence": 0.9, "evidence": "scared to call"},
                           {"id": "care_time", "confidence": 0.8, "evidence": "cooking and the kids"}], "reasoning": "x"}
    return subprocess.CompletedProcess(cmd, 0, json.dumps({"is_error": False, "structured_output": ans,
                                                           "usage": {}}), "")


calls_seen = {"declined": False}
reader = make_llm("claude-cli", client=lambda cmd, **kw: fake_router(cmd, **kw))
reader.primary.binary = "/usr/bin/claude-fake"
g, asked = play("P09", ["I don't know, this doesn't feel strong enough", "fine"], reader=reader)
w = g._worker()
d = w.state["declines"]["P09"]
check(d[0]["by"] == "claude-cli" and d[0].get("replaced_by"), "Claude's reading of the no is used, and a new fix chosen")
check(reader.fallbacks == 0 and reader.usage["calls"] >= 3, "every model step went to Claude (none fell back)")
check(w.state["plan"]["P09"].get("custom_text", {}).get(d[0]["replaced_by"]) ==
      "Thank you for telling me. Here is another idea.", "Claude's message for the new suggestion is used (after screening)")
shutil.rmtree(g.dir, ignore_errors=True)

brain = ClaudeBrain(cli=ClaudeCLI(binary="/usr/bin/claude-fake", runner=fake_claude(
    {"action": "ask", "say": "What happens when you think of calling them?", "reasoning": "follow up",
     "summary": "", "barriers": []})))
out = brain.checkin_turn({"name": "Mithu", "business": "stall", "location": "x", "language": "Bengali",
                          "path": "p", "why_calling": "w"}, [])
check(out["say"].startswith("What happens") and brain.cost_usd() == 0.0,
      "'Claude runs the whole conversation' also works keyless through Claude Code")

print(f"\nall {ok} checks passed")
