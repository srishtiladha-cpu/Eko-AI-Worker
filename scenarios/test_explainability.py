"""End-to-end checks for the reviewer's points 1 to 5 (14 Dec 2026), on both web apps, offline and with Gemini.

    python scenarios/test_explainability.py     # no network, no key: Gemini is a FAKE web server here

  1. The decision trail: what the worker saw -> why (COM-B, evidence) -> what it chose -> what it checked later.
  2. The hypothesis -> suggestion link is explicit for every fix, and fits COM-B (Behaviour Change Wheel).
  3. All 30: one row per person; the group results match the saved scenario results exactly.
  4. Memory: inspectable, with phone numbers and money figures hidden.
  5. Who acted: a draft for customers is "Suggested, waiting for OK" until she says yes, then "Done after an OK";
     a tip the worker may send alone is "Done by the worker".
  Vercel: through webapp/replay.play (what /api/checkin returns) and api/group.
  Streamlit: through Streamlit's own test runner (AppTest), if Streamlit is installed.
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

from webapp import replay as R, trail      # noqa: E402
from webapp.game import Game               # noqa: E402
from worker import gemini_rest              # noqa: E402

ok = 0
PHONE, MONEY = "9876543210", "Rs 4,500"


def check(cond, what):
    global ok
    assert cond, what
    ok += 1
    print("  ok ", what)


class FakeGemini:
    """Stands in for generativelanguage.googleapis.com (same idea as test_vercel_gemini.py)."""
    calls = 0

    def __call__(self, req, timeout=None):
        FakeGemini.calls += 1
        body = json.loads(req.data)
        sysmsg = body["systemInstruction"]["parts"][0]["text"]
        conv = body["contents"][0]["parts"][0]["text"].split("<conversation>")[-1]
        out = self.answer(sysmsg, body["generationConfig"]["responseJsonSchema"], conv.count("Assistant:"))
        resp = {"candidates": [{"content": {"parts": [{"text": json.dumps(out)}]}, "finishReason": "STOP"}],
                "usageMetadata": {"promptTokenCount": 900, "candidatesTokenCount": 90}}
        return io.BytesIO(json.dumps(resp).encode())

    def answer(self, sysmsg, schema, n):
        if "TASK: a check-in call" in sysmsg:
            if n == 0:
                return {"reasoning": "open", "hypotheses": ["care_time"], "summary": "", "barriers": [],
                        "action": "ask", "say": "Namaste, fewer regulars come back lately. What do you think is happening?"}
            return {"reasoning": "care work", "hypotheses": ["care_time"], "action": "finish",
                    "say": "Thank you for telling me. I will find help that fits around your home work.",
                    "summary": "Care work leaves little time.", "barriers": [
                        {"id": "care_time", "confidence": 0.8, "evidence": "my mother-in-law needs care all day"}]}
        if "TASK: choose the help" in sysmsg:
            allowed = schema["properties"]["choices"]["items"]["properties"]["intervention"]["enum"]
            pick = next((x for x in ("preorder_whatsapp", "followup_drafts", "whatsapp_ordering") if x in allowed), allowed[0])
            return {"reasoning": "her reason", "choices": [{"intervention": pick,
                    "why_for_this_person": "it fits around her care hours",
                    "message_to_entrepreneur": "We will plan orders around your home work. Nothing is sent to "
                                               "customers without your OK."}]}
        if "strict reviewer" in sysmsg:
            ids = schema["properties"]["verdicts"]["items"]["properties"]["intervention"]["enum"]
            return {"verdicts": [{"intervention": i, "fits": True, "problem": ""} for i in ids]}
        if "TASK: the week-4 follow-up" in sysmsg:
            base = {"summary": "It is helping.", "barriers": [], "working": True, "swap_to": "none", "message_to_entrepreneur": ""}
            if n == 0:
                return {**base, "reasoning": "week 4", "action": "ask", "say": "How is the help going?"}
            return {**base, "reasoning": "fine", "action": "finish", "say": "Good, we will keep going."}
        if "Read the person's reply" in sysmsg or "may go ahead" in sysmsg:
            return {"intent": "approve", "reason": "", "concern": "none", "prefer": "none", "new_wording": "",
                    "explanation": "yes"}
        props = schema.get("properties", {})
        return {k: ([] if v.get("type") == "array" else "" if v.get("type") == "string" else
                    False if v.get("type") == "boolean" else 0) for k, v in props.items()}


def drive(eid, mode, say):
    """Play a whole game through the Vercel function; returns every view, in order."""
    answers, tape, views = [], [], []
    for _ in range(40):
        v = R.play(eid, answers, mode=mode, tape=tape)
        views.append(v)
        tape = v.get("tape", tape)
        if v["finished"]:
            return views
        q, k = v["question"], v["question"]["kind"]
        a = {"live_checkin": {"kind": k, "text": say}, "live_confirm": {"kind": k, "correct": True},
             "approval": {"kind": k, "choice": "approve"},
             "live_midpoint": {"kind": k, "text": "it is going fine", "working": True}}.get(k)
        if k == "clarify":
            a = {"kind": k, "choices": [sorted(q["options"])[0]]}
        if k == "chat":
            a = {"kind": "chat_continue"} if q["finish"] else {"kind": "chat", "text": say if "Week-4" not in q["title"] else "fine"}
        answers.append(a)
    raise AssertionError("the game did not finish")


def check_game(views, label, component, word):
    last = views[-1]["activity"]["html"]
    why = last["why"]
    for step in ("What it saw in the records", "Why it thinks this is happening",
                 "What it chose, and why that targets the barrier", "What happened", "What it checked later"):
        check(step in why, f"{label}, point 1: the trail has '{step}'")
    check(component in why and word in why.lower(), f"{label}, point 1: the barrier, its COM-B part ({component}) and the evidence")
    check(why.count('class="k-chain"') >= 1 and ">Barrier<" in why and ">So<" in why,
          f"{label}, point 2: each fix is shown as Barrier -> So")
    check("is one of the ways to change that kind of barrier" in why and "not a usual match" not in why,
          f"{label}, point 2: the fix fits the barrier's COM-B component")
    check(all(c not in why for c in ("O-Ph", "M-Au", "C-Ps", "fear_digital_payments")), f"{label}: no internal codes on the page")
    mem = last["memory"]
    check("Stored facts" in mem and "What was said" in mem, f"{label}, point 4: memory shows stored facts and what was said")
    check(PHONE not in mem and "4,500" not in mem and ("[PHONE]" in mem or "[number hidden]" in mem),
          f"{label}, point 4: her phone number and money figure are hidden in memory")
    modes = [v["activity"]["actions"] for v in views]
    asked = [v for v in views if v["question"] and v["question"]["kind"] == "approval"]
    final = modes[-1]
    check(any(a["mode"] == "worker" and "voice note" in a["what"].lower() for a in final) or
          any(a["mode"] == "worker" for a in final), f"{label}, point 5: things it did alone are 'Done by the worker'")
    check(any(a["mode"] == "approved" for a in final), f"{label}, point 5: things that needed an OK are 'Done after an OK'")
    check(asked and all(any(a["mode"] == "waiting" for a in v["activity"]["actions"]) for v in asked),
          f"{label}, point 5: while she is asked for her OK, that action shows as 'Suggested, waiting for OK'")
    check(all(a["mode"] in trail.MODES for a in final) and "Who acted" in last["legend"],
          f"{label}, point 5: one legend, every action labelled with it")


SAY = (f"I have no time: after cooking and caring for my mother-in-law the orders are late. Call me on {PHONE}, "
       f"I made {MONEY} last week.")

print("Vercel, offline")
check_game(drive("P01", "offline", SAY), "offline", "Opportunity (physical)", "no time")

print("Vercel, Gemini (fake server)")
os.environ["GEMINI_API_KEY"] = "fake-key-for-tests"
gemini_rest.urllib.request.urlopen = FakeGemini()
views = drive("P01", "gemini", SAY)
check(views[-1]["mode"] == "gemini" and FakeGemini.calls > 3, f"the game ran on Gemini ({FakeGemini.calls} calls)")
check_game(views, "Gemini", "Opportunity (physical)", "my mother-in-law needs care all day")
check("it fits around her care hours" in views[-1]["activity"]["html"]["why"], "Gemini: the trail shows its reason for this person")
os.environ.pop("GEMINI_API_KEY", None)

print("All 30")
g = json.load(open(os.path.join(ROOT, "outputs", "group_view.json"), encoding="utf-8"))
s1 = next(x for x in json.load(open(os.path.join(ROOT, "outputs", "scenario_results.json"))) if x["scenario"] == "S1_success")["results"]
check(len(g["rows"]) == 30 and len(g["people"]) == 30, "point 3: one row, trail and memory for each of the 30")
check(g["results"]["pooled"] == {"treated": s1["pooled_met_treated"], "holdout": s1["pooled_met_holdout"],
                                 "p": s1["pooled_fisher_p_one_sided"], "significant": s1["pooled_significant"]},
      "point 3: the group results are the saved scenario results, unchanged")
check(sum(r["holdout"] for r in g["rows"]) == 6 and all(not r["help"] for r in g["rows"] if r["holdout"]),
      "point 3: the 6 holdout people got no help")
fresh = json.loads(json.dumps(__import__("scenarios.group_view", fromlist=["build"]).build()))
check(fresh["rows"] == g["rows"], "point 3: outputs/group_view.json is up to date with the code")
links = [c for p in g["people"].values() for c in p["trail"]["decision"]["chosen"]]
check(links and all(c["fits_comb"] is not False for c in links), f"point 2: none of the {len(links)} fixes is a COM-B mismatch")
p19 = g["people"]["P19"]["trail"]
check(any(r.get("added") and r["decision"] == "changed the plan" for r in p19["reviews"]),
      "point 1: a re-plan shows why, and the barrier its new fix targets")
import importlib.util    # noqa: E402
spec = importlib.util.spec_from_file_location("api_group", os.path.join(ROOT, "api", "group.py"))
api = importlib.util.module_from_spec(spec)
spec.loader.exec_module(api)
check("k-tile" in __import__("webapp.render", fromlist=["x"]).group_tiles_html(api.group(), link=True), "Vercel /api/group renders the cards")

try:
    from streamlit.testing.v1 import AppTest
except ImportError:
    AppTest = None
if AppTest is None:
    print("(Streamlit is not installed: the Streamlit checks are skipped. pip install streamlit)")
else:
    print("Streamlit")
    # Since 16 Dec 2026 the Streamlit app shows the Vercel page (public/) and answers its /api/ requests
    # with webapp/routes.py. Here a request is put where the page's bridge puts it, and the answer checked.
    at = AppTest.from_file(os.path.join(ROOT, "streamlit_app.py"), default_timeout=120).run()
    check(not at.exception, "Streamlit: the app starts")

    def ask(path, body=None):
        ask.n = getattr(ask, "n", 0) + 1
        at.session_state["eko"] = {"id": f"t{ask.n}", "path": path, "body": body}
        at.run()
        r = at.session_state["eko_reply"]
        assert r["id"] == f"t{ask.n}", "the reply answers the request"
        return r["status"], r["data"]
    st_, d = ask("/api/group")
    check(st_ == 200 and "k-tile" in d["tiles"] and "helped entrepreneurs met their own target" in d["summary"],
          "Streamlit, All 30: the cards and the group result")
    st_, d = ask("/api/checkin", {"eid": "P09", "answers": [{"kind": "live_checkin", "text": SAY}]})
    check(st_ == 200 and "k-trail" in d["activity"]["html"]["why"] and "Who acted" in d["activity"]["html"]["legend"]
          and PHONE not in d["activity"]["html"]["memory"],
          "Streamlit, check-in: the trail, the who-acted legend and the memory (phone hidden)")

print(f"\n{ok} checks passed")
