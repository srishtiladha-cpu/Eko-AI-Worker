"""Checks for the 14 Dec 2026 fixes to context use and the week-4 follow-up (Gemini mode).

  python scenarios/test_context_and_followup.py     # no network, no key: Gemini is a FAKE client here

What a real `python play.py P01 --gemini` game showed, and what is checked here
  1. Week-4 replies   Sunita said "bad", then asked twice for options. Gemini's reasoning each time said it
                      would offer alternatives, but the reply she heard was only "Namaste." / "Namaste Sunita ji."
                      The fake Gemini below answers the same way (and with an empty reply). Checked: no
                      greeting-only or empty reply is ever shown, the model is asked again with the reason,
                      and when she asks for options the worker lists 2 or 3 numbered options that fit a home
                      tailor; her number changes the plan, and the result says so.
  2. Diagnosis        the check-in ended after one vague "yes" with no reason. Checked: it may not end with no
                      reason before 3 questions (an open question is asked instead); the prompt carries all her
                      numbers (repeat rate, sales, service use) and her goal; the model's hypotheses make the
                      keypad list short and tailored.
  3. Re-planning      the week-4 swap must target a reason she gave: a picked option records its reason as hers
                      ("chose option 1: ..."), so the rules' check still holds; "none of these" leads to a field
                      agent, and the result says that instead.
"""
import builtins, contextlib, io, json, os, runpy, sys, types
os.environ["EKO_FAST_DB"] = "1"
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
for k in ("GEMINI_API_KEY", "GOOGLE_API_KEY", "EKO_LLM", "EKO_BRAIN", "ANTHROPIC_API_KEY"):
    os.environ.pop(k, None)
from worker import llm as L                                        # noqa: E402

ok = 0


def check(cond, what):
    global ok
    assert cond, what
    ok += 1
    print("  ok ", what)


# ------------------------------------------------------------------------------------------------ unit checks
print("Reply guard")
check(L.reply_problem("", []) != "", "an empty reply is refused")
check(L.reply_problem("Namaste.", [], "Sunita") != "", "'Namaste.' alone is refused")
check(L.reply_problem("Namaste Sunita ji.", [], "Sunita") != "", "'Namaste Sunita ji.' alone is refused")
check(L.reply_problem("What got in the way when you tried it?", [], "Sunita") == "", "a real question is allowed")
check(L.reply_problem("How is it going?", [("assistant", "How is it going?")]) != "", "the same line twice is refused")
check(L.parse_pick("2", 3) == [2] and L.parse_pick("the first one", 3) == [1] and L.parse_pick("0", 3) == [0]
      and L.parse_pick("can you give me options", 3) == [], "option numbers are read (2, 'the first one', 0)")
check(L.ASKS_FOR_OPTIONS.search("can you give me options i can pick from")
      and L.ASKS_FOR_OPTIONS.search("offer options to me") and not L.ASKS_FOR_OPTIONS.search("bad"),
      "a request for options is recognised")
for name, sch in (("check-in", L._turn_schema(lead_props={"hypotheses": {"type": "array"}})),
                  ("week-4", L._turn_schema({"working": {"type": "boolean"}}, ("working",)))):
    check(list(sch["properties"])[0] == "reasoning" and list(sch["properties"]).index("say") > 0,
          f"{name} schema: 'reasoning' comes before 'say' (Gemini writes keys in this order)")


# ------------------------------------------------------------------------------------------------ fake Gemini
def answer(obj):
    return types.SimpleNamespace(text=json.dumps(obj),
                                 candidates=[types.SimpleNamespace(finish_reason=types.SimpleNamespace(name="STOP"))],
                                 usage_metadata=types.SimpleNamespace(prompt_token_count=900, candidates_token_count=90,
                                                                      thoughts_token_count=0))


class FakeGemini:
    """Answers like gemini-3.5-flash-lite did in Srishti's game. mode['midpoint'] = 'greeting' (only "Namaste"),
    'empty' (an empty reply) or 'offer' (asks the worker to list the options)."""

    def __init__(self, **mode):
        self.mode, self.calls, self.prompts = mode, [], []

    def generate_content(self, model, contents, config):
        sysmsg, schema = config.system_instruction, config.response_json_schema
        self.calls.append(sysmsg[:60]); self.prompts.append((sysmsg, contents))
        conv = contents.split("<conversation>")[-1]
        n = conv.count("Assistant:")
        if "TASK: a check-in call" in sysmsg:
            hy = self.mode.get("hypotheses", [])
            if n == 0:
                out = {"action": "ask", "say": "Namaste Sunita ji, fewer customers come back lately. What do you "
                       "think is making them go elsewhere?"}
            elif n == 1:
                out = {"action": "ask", "say": "Do regular customers know all the stitching work you can do?"}
            else:       # the real run finished here, after one vague "yes", with no reason
                out = {"action": "finish", "say": "Thank you Sunita ji, we will figure out the right help for you."}
            return answer({"reasoning": "context", "hypotheses": hy, "summary": "", "barriers": [], **out})
        if "TASK: choose the help" in sysmsg:
            allowed = schema["properties"]["choices"]["items"]["properties"]["intervention"]["enum"]
            return answer({"reasoning": "her reason", "choices": [{"intervention": allowed[0],
                           "why_for_this_person": "the reason she chose",
                           "message_to_entrepreneur": "Sunita, the Eko team will call you about this. Nothing is "
                                                      "sent to customers without your OK."}]})
        if "strict reviewer" in sysmsg:
            ids = schema["properties"]["verdicts"]["items"]["properties"]["intervention"]["enum"]
            return answer({"verdicts": [{"intervention": i, "fits": True, "problem": ""} for i in ids]})
        if "TASK: the week-4 follow-up" in sysmsg:
            base = {"summary": "", "barriers": [], "working": n == 0, "swap_to": "none", "message_to_entrepreneur": "",
                    "reasoning": "She asked for options, so I will offer a suitable alternative from the catalogue."}
            if n == 0:
                return answer({**base, "action": "ask", "reasoning": "week-4 call",
                               "say": "Your repeat customers are up 3.4 points. How is the working-capital help going?"})
            m = self.mode.get("midpoint", "greeting")
            if m == "offer":
                return answer({**base, "action": "offer_options", "say": ""})
            return answer({**base, "action": "ask", "say": "" if m == "empty" else
                           ("Namaste." if n == 1 else "Namaste Sunita ji.")})
        if "BEHIND on their goal" in sysmsg:
            return answer({"cause": "unclear", "unusable": [], "constraint": "none", "new_reasons": [],
                           "explanation": "unclear"})
        if "may go ahead" in sysmsg or "Read the person's reply" in sysmsg:
            return answer({"intent": "approve", "reason": "", "concern": "none", "prefer": "none", "new_wording": "",
                           "explanation": "yes"})
        if "said NO" in sysmsg:
            raise RuntimeError("not scripted")
        return answer({"barriers": [], "reasoning": "none"})


def play(inputs, **mode):
    """Run `python play.py P01 --gemini` with the fake Gemini; returns (printed text, fake)."""
    from google import genai
    fake = FakeGemini(**mode)
    real_client, real_input = genai.Client, builtins.input
    genai.Client = lambda api_key=None: types.SimpleNamespace(models=fake)
    feed = iter(inputs)
    asked = [0]

    def fake_input(prompt=""):
        asked[0] += 1
        if asked[0] > len(inputs) + 60:          # the game keeps asking: stop it rather than loop forever
            raise EOFError
        if "Your answer, in your own words" in prompt:      # "may I send this?": she says yes
            print(prompt + "yes")
            return "yes"
        a = next(feed, "")
        print(prompt + a)
        return a
    builtins.input = fake_input
    os.environ["GEMINI_API_KEY"] = "fake-key-for-tests"
    argv, sys.argv = sys.argv, ["play.py", "P01", "--gemini"]
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            try:
                runpy.run_path(os.path.join(ROOT, "play.py"), run_name="__main__")
            except SystemExit:
                print("[the game stopped: it kept asking for more answers]")
    finally:
        genai.Client, builtins.input, sys.argv = real_client, real_input, argv
        os.environ.pop("GEMINI_API_KEY", None)
    return buf.getvalue(), fake


def flat(text):
    return " ".join(text.split())


try:
    import google.genai  # noqa: F401
except ImportError:
    print("\n(google-genai is not installed: the whole-game checks below need it. pip install google-genai)")
    print(f"\n{ok} checks passed")
    sys.exit(0)

# Srishti's answers, with Enter presses for the 'press Enter to continue' pauses.
GAP = [""] * 12
CHECKIN = ["", "i am not sure, can you help me understand?", "yes", "they just stopped coming, i don't know why"]
WEEK4 = ["bad", "can you give me options i can pick from"]


def shown(text):
    return [ln for ln in text.splitlines() if ln.startswith("Assistant:")]


print("\nWeek-4 follow-up, Gemini replying only 'Namaste' (bug 1 as seen)")
out, fake = play(CHECKIN + GAP + ["7"] + GAP + WEEK4 + ["1"] + GAP * 3, midpoint="greeting")
week4 = out.split("WEEK-4 FOLLOW-UP", 1)[1]
check(not any(L.reply_problem(ln.split(":", 1)[1], [], "Sunita") for ln in shown(week4)),
      "no greeting-only or empty reply is shown at the week-4 call")
check(sum("TASK: the week-4 follow-up" in s and "<retry>" in c and "only a greeting" in c for s, c in fake.prompts)
      == L.MAX_REPLY_ATTEMPTS - 1,
      "a greeting-only reply is sent back to the model with the reason before the rules step in")
menu = [ln.strip() for ln in week4.splitlines() if ln.strip()[:2] in ("1.", "2.", "3.", "4.")]
check(2 <= len(set(menu)) <= 3, f"she is shown 2 or 3 numbered options ({len(set(menu))})")
check(any("order book" in m for m in menu) and not any("market" in m.lower() for m in menu),
      "the options fit a home tailor (an order book; nothing about a market stall)")
check("chose it from the options offered" in flat(out) and "asked an Eko field agent" not in flat(out),
      "her pick changes the plan, and the result says why")

print("\nA retry that works is used")
replies = iter([{"say": "Namaste."}, {"say": "What got in the way when you tried the order book?"}])
from worker.llm import GeminiBrain                                  # noqa: E402


class Once:
    def generate_content(self, model, contents, config):
        r = next(replies)
        return answer({"reasoning": "r", "action": "ask", "summary": "", "barriers": [], "working": True,
                       "swap_to": "none", "message_to_entrepreneur": "", **r})


b = GeminiBrain(client=types.SimpleNamespace(models=Once()), sleep=lambda s: None)
o = b.midpoint_turn({"name": "Sunita", "progress": "+1 point", "plan": ["x"], "reasons": [], "alternatives": {},
                     "options": []}, [("assistant", "How is it going?"), ("entrepreneur", "bad")])
check(o["say"].startswith("What got in the way") and b.reply_retries == 1,
      "a greeting-only reply is asked for again once, and the second, real reply is used")

print("\nWeek-4 follow-up, an EMPTY reply from Gemini")
out, fake = play(CHECKIN + GAP + ["7"] + GAP + ["bad", "what else can i do", "2"] + GAP * 3, midpoint="empty")
week4 = out.split("WEEK-4 FOLLOW-UP", 1)[1]
check(all(ln.split(":", 1)[1].strip() for ln in shown(week4)), "an empty reply is never shown")
check("chose it from the options offered" in flat(out), "she can still pick an option and the plan changes")

print("\nWeek-4 follow-up, Gemini asks the worker to list the options; she picks none")
out, fake = play(CHECKIN + GAP + ["7"] + GAP + ["it is not working", "0"] + GAP * 3, midpoint="offer")
check("0. None of these" in out and "asked an Eko field agent" in flat(out),
      "'none of these' leads to a field-agent visit, and the result says so")

print("\nWeek-4 follow-up: the drafts ARE helping, she still asks for options and picks one (15 Dec wording bug)")
out, fake = play(CHECKIN + GAP + ["7"] + GAP + ["the drafts are helping", "what else can i do", "2"] + GAP * 3,
                 midpoint="empty")
check("you said it was not working" not in flat(out) and "you asked for other options and chose it" in flat(out),
      "the result says she asked for other options, not that she said it was not working")

print("\nCheck-in: context and diagnosis (bug 2)")
out, fake = play(CHECKIN + GAP + ["1"]
                 + GAP + ["fine, it is going ok"] + GAP * 3, hypotheses=["care_time", "no_remote_ordering"])
chk = out.split("CHECK-IN", 1)[1].split("=" * 20)[0]
after_yes = chk.split(">> You: yes", 1)[1]
next_q = after_yes.split("\n>>")[0]
check("(rules)" in next_q and "Assistant:" in next_q and "Thank you" not in next_q,
      "after one vague 'yes' the check-in does not end: an open question about the top hypothesis follows")
first = next(c for s, c in fake.prompts if "TASK: a check-in call" in s)
check("<records>" in first and "Sales over the 12 weeks" in first and "Use of" in first,
      "the check-in prompt has all her numbers (repeat rate, sales, service use)")
check("Their goal: +5.0 points more customers coming back within 8 weeks" in first, "her goal reaches the prompt")
keypad = out.split("it may be one of these", 1)[1].split(">> Press", 1)[0]
items = [ln.strip() for ln in keypad.splitlines() if ln.strip()[:2] in ("0.", "1.", "2.", "3.", "4.", "5.", "6.", "7.", "8.", "9.")]
check(2 < len(items) <= 6 and "Care and household" in items[0] and "order by phone" in items[1],
      f"the keypad list is short ({len(items) - 1} reasons + none) and starts with the model's hypotheses")

print(f"\nall {ok} checks passed")
