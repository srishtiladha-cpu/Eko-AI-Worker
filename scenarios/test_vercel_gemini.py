"""Checks for the Vercel version's Gemini mode and the week-4 options, offline and with Gemini (14 Dec 2026).

  python scenarios/test_vercel_gemini.py     # no network, no key: Gemini is a FAKE web server here

  1. Offline (no GEMINI_API_KEY): the page says Gemini is off; at week 4 "not helping" shows 2-3 numbered
     options plus 0; a number changes the plan and the result says she chose it; 0 asks for a field agent.
  2. Gemini mode, through the standard-library client (worker/gemini_rest.py): the check-in and week-4 calls
     are model-led conversations; asking for options lists them; her number changes the plan.
  3. The tape: every model answer goes back to the browser, and replaying the same clicks with that tape
     calls Gemini zero times and rebuilds exactly the same page. A broken tape restarts the game.
"""
import io
import json
import os
import sys

os.environ["EKO_FAST_DB"] = "1"
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
for k in ("GEMINI_API_KEY", "GOOGLE_API_KEY", "EKO_LLM", "ANTHROPIC_API_KEY", "GEMINI_MODEL", "EKO_GEMINI_MODEL"):
    os.environ.pop(k, None)

from webapp import replay as R            # noqa: E402
from worker import gemini_rest            # noqa: E402

ok = 0


def check(cond, what):
    global ok
    assert cond, what
    ok += 1
    print("  ok ", what)


def drive(eid, mode, week4, pick=None, tape=None):
    """Play a whole game through the Vercel API function play(); returns (last view, answers, live calls per click)."""
    answers, tape, lines, calls = [], tape or [], list(week4), []
    for _ in range(40):
        before = FAKE.calls
        v = R.play(eid, answers, mode=mode, tape=tape)
        calls.append(FAKE.calls - before)
        tape = v.get("tape", tape)
        if v["finished"]:
            return v, answers, calls, tape
        q = v["question"]
        k = q["kind"]
        if k == "live_checkin":
            a = {"kind": k, "text": "I have no time because of housework and childcare"}
        elif k == "live_confirm":
            a = {"kind": k, "correct": True}
        elif k == "clarify":
            a = {"kind": k, "choices": [sorted(q["options"])[0]]}
        elif k == "approval":
            a = {"kind": k, "choice": "approve"}
        elif k == "live_midpoint":
            a = {"kind": k, "text": "I could not use it", "working": pick is None, **({"pick": pick} if pick else {})}
            if pick is not None:
                a["working"] = False
            v["_menu"] = q.get("menu")
            drive.menu = q.get("menu")
        elif k == "chat":
            if q["finish"]:
                a = {"kind": "chat_continue"}
            elif q["title"].startswith("Week-4"):
                a = {"kind": "chat", "text": lines.pop(0) if lines else "1"}
            else:
                a = {"kind": "chat", "text": "My regulars stopped coming because I have no time, my children need care"}
        answers.append(a)
    raise AssertionError("the game did not finish")


# ------------------------------------------------------------------------------------------------ fake Gemini
class FakeGemini:
    """A stand-in for generativelanguage.googleapis.com: answers each prompt the way the real model might."""
    calls = 0

    def __call__(self, req, timeout=None):
        FakeGemini.calls += 1
        assert req.get_header("X-goog-api-key") == "fake-key-for-tests"
        body = json.loads(req.data)
        sysmsg = body["systemInstruction"]["parts"][0]["text"]
        user = body["contents"][0]["parts"][0]["text"]
        schema = body["generationConfig"]["responseJsonSchema"]
        conv = user.split("<conversation>")[-1]
        n = conv.count("Assistant:")
        out = self.answer(sysmsg, schema, n)
        resp = {"candidates": [{"content": {"parts": [{"text": json.dumps(out)}]}, "finishReason": "STOP"}],
                "usageMetadata": {"promptTokenCount": 900, "candidatesTokenCount": 90}}
        return io.BytesIO(json.dumps(resp).encode())

    def answer(self, sysmsg, schema, n):
        if "TASK: a check-in call" in sysmsg:
            if n == 0:
                return {"reasoning": "open", "hypotheses": ["care_time"], "summary": "", "barriers": [], "action": "ask",
                        "say": "Namaste, fewer regulars come back lately. What do you think is happening?"}
            return {"reasoning": "she said care", "hypotheses": ["care_time"], "action": "finish",
                    "say": "Thank you for telling me. I will find help that fits around your home work.",
                    "summary": "Care work leaves little time.", "barriers": [
                        {"id": "care_time", "confidence": 0.8, "evidence": "my children need care"}]}
        if "TASK: choose the help" in sysmsg:
            allowed = schema["properties"]["choices"]["items"]["properties"]["intervention"]["enum"]
            return {"reasoning": "her reason", "choices": [{"intervention": allowed[0],
                    "why_for_this_person": "fits her care hours",
                    "message_to_entrepreneur": "The Eko team will help with this. Nothing is sent to customers "
                                               "without your OK."}]}
        if "strict reviewer" in sysmsg:
            ids = schema["properties"]["verdicts"]["items"]["properties"]["intervention"]["enum"]
            return {"verdicts": [{"intervention": i, "fits": True, "problem": ""} for i in ids]}
        if "TASK: the week-4 follow-up" in sysmsg:
            base = {"summary": "", "barriers": [], "working": True, "swap_to": "none", "message_to_entrepreneur": ""}
            if n == 0:
                return {**base, "reasoning": "week 4", "action": "ask",
                        "say": "Your repeat customers moved a little. How is the help going?"}
            return {**base, "reasoning": "she says bad", "working": False, "action": "ask",
                    "say": "What got in the way when you tried it?"}
        if "BEHIND on their goal" in sysmsg:
            return {"cause": "unclear", "unusable": [], "constraint": "none", "new_reasons": [], "explanation": "unclear"}
        if "Read the person's reply" in sysmsg or "may go ahead" in sysmsg:
            return {"intent": "approve", "reason": "", "concern": "none", "prefer": "none", "new_wording": "",
                    "explanation": "yes"}
        props = schema.get("properties", {})
        return {k: ([] if v.get("type") == "array" else "" if v.get("type") == "string" else
                    False if v.get("type") == "boolean" else 0) for k, v in props.items()}


FAKE = FakeGemini()

# ------------------------------------------------------------------------------------------------ 1. offline
print("Offline, no key")
v0 = R.play("P09", [], mode="gemini")
check(v0["mode"] == "offline" and "GEMINI_API_KEY" in v0["note"], "asking for Gemini with no key: offline, and the page says why")
check("tape" not in v0, "no tape in offline mode")
v, ans, _, _ = drive("P09", "offline", [], pick="2")
menu = drive.menu
check(menu and "\n1. " in menu and "\n2. " in menu and "0. None of these" in menu, "week 4 offers numbered options and 0")
text = " ".join(e["text"] for e in v["events"])
check("We will switch to this" in text, "her number is answered: 'We will switch to this'")
check(any("chose it from the options offered" in ln for ln in v["result"]["lines"]), "the result says she chose the new help")
v, _, _, _ = drive("P09", "offline", [], pick="0")
text = " ".join(e["text"] for e in v["events"])
check("field agent" in text, "0 = none of these: a field agent is asked to visit")

# ------------------------------------------------------------------------------------------------ 2. Gemini mode
print("Gemini mode (fake server)")
os.environ["GEMINI_API_KEY"] = "fake-key-for-tests"
gemini_rest.urllib.request.urlopen = FAKE
v0 = R.play("P09", [], mode="gemini")
check(v0["mode"] == "gemini" and v0["question"]["kind"] == "chat" and v0["model"] == "gemini-3.5-flash-lite",
      "with a key: Gemini (gemini-3.5-flash-lite) leads the check-in")
check(len(v0["tape"]) == 1 and "out" in v0["tape"][0], "its first turn is on the tape")
FakeGemini.calls = 0
v, ans, calls, tape = drive("P09", "gemini", ["bad", "can you give me some options", "2"])
chats = [a for a in ans if a["kind"].startswith("chat")]
check(len(chats) >= 5, f"the check-in and week 4 were conversations ({len(chats)} chat clicks)")
text = "\n".join(e["text"] for e in v["events"])
check("0. None of these" in text and "Say or press the number" in text, "asking for options lists them, numbered, with 0")
check("We will switch to this" in text, "her number 2 is taken: 'We will switch to this'")
check(any("chose it from the options offered" in ln for ln in v["result"]["lines"]), "the result says she chose the new help")
check(max(calls) <= 6, f"each click makes only its own new Gemini calls (most in one click: {max(calls)})")

# ------------------------------------------------------------------------------------------------ 3. the tape
print("Replay from the tape")
before = FakeGemini.calls
again = R.play("P09", ans, mode="gemini", tape=tape)
check(FakeGemini.calls == before, "replaying every click with the tape calls Gemini 0 times")
check(again["events"] == v["events"] and again["result"]["lines"] == v["result"]["lines"], "and rebuilds the same game")
bad = [dict(e) for e in tape]
bad[0] = {"out": "not a dict"}
try:
    R.play("P09", ans, mode="gemini", tape=bad)
    check(False, "a broken tape is refused")
except ValueError:
    check(True, "a broken tape is refused (the page starts over)")

# ------------------------------------------------------------------------------------------------ 4. "help me"
print("Asking for help: 'I don't know. Can you help me identify problems'")
os.environ.pop("GEMINI_API_KEY", None)
HELP = "I don't know. Can you help me identify problems"
v = R.play("P09", [{"kind": "live_checkin", "text": HELP}], mode="offline")
q = v["question"]
check(q["kind"] == "clarify" and q["say"].startswith("Of course, let us work it out together"),
      "offline: the keypad list answers her request for help, not 'I am not sure I understood why'")


class Stub:
    """Gemini answers to a help request: first a statement with no question, then a real open question."""
    model, usage = "stub", {"calls": 0, "input_tokens": 0, "output_tokens": 0}

    def __init__(self):
        self.users, self.system = [], ""

    def complete_json(self, system, user, schema):
        self.users.append(user)
        self.system = system
        say = ("Your regular customers come back less than before." if len(self.users) == 1 else
               "Of course, let us work it out together. Your regulars come back less often than a year ago. "
               "Think of one regular who stopped coming: what happened the last time they came?")
        return {"reasoning": "help her think", "hypotheses": ["care_time"], "action": "ask", "say": say,
                "barriers": [], "summary": ""}


from worker.llm import ClaudeBrain    # noqa: E402
stub = Stub()
b = ClaudeBrain(cli=stub)
ctx = {"name": "Mithu", "path": "Path 1", "why_calling": "Fewer regulars come back.", "records": "repeat rate 20%"}
out = b.checkin_turn(ctx, [("assistant", "Namaste Mithu. What do you think is happening?"), ("entrepreneur", HELP)])
check("HELP THEM THINK" in stub.system, "the prompt tells the model how to answer a request for help")
check(len(stub.users) == 2 and "asked you to help them" in stub.users[1],
      "Gemini mode: a reply with no question to a help request is sent back to the model with the reason")
check(out["say"].startswith("Of course") and out["say"].endswith("?"), "and the reply she hears helps her think, with an open question")

from worker.llm import plain_words    # noqa: E402
r = plain_words("Testing no_remote_ordering and `fear_contact` first.")
check("no_remote_ordering" not in r and "fear_contact" not in r and "_" not in r,
      f"the reasoning line shows plain words, not codes ({r})")

print(f"\n{ok} checks passed")
