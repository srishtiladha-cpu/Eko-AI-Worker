"""Quick checks for the 11 Dec 2026 additions (personalisation, language-model layer, re-planning).

  python scenarios/test_new_features.py        # no network, no key, a few seconds
"""
import json, os, shutil, sys, tempfile, types
os.environ.setdefault("EKO_FAST_DB", "1")
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT); sys.path.insert(0, HERE)
from worker import config as C                                   # noqa: E402
from worker.agent import Worker                                  # noqa: E402
from worker.classifiers import FallbackClassifier, ModelClassifier, RulesClassifier  # noqa: E402
from worker.humans import default_policy                         # noqa: E402
from worker.llm_tasks import make_llm, validate_barriers, validate_diagnosis  # noqa: E402
from worker.mock_llm import diagnose, read_reasons               # noqa: E402
from worker.personalize import fits, profile_tags                # noqa: E402

DATA = os.path.join(ROOT, "data")
ok = 0


def check(cond, what):
    global ok
    assert cond, what
    ok += 1
    print("  ok ", what)


print("Personalisation")
tailor = {"business_type": "Tailoring (home-based)", "device": "Shared smartphone (husband's), 4G"}
stall = {"business_type": "Bangle and cosmetics stall (weekly market)", "device": "Feature phone"}
check(not fits("market_day_alert", profile_tags(tailor))[0], "no market-day alert for a home tailor")
check(fits("market_day_alert", profile_tags(stall))[0], "market-day alert still offered to a market stall")
check(fits("preorder_whatsapp", profile_tags(tailor))[0], "WhatsApp pre-orders offered to a home tailor")
check(not fits("preorder_whatsapp", profile_tags(stall))[0], "no WhatsApp pre-orders for a keypad-phone stall")
check(not fits("preorder_whatsapp", profile_tags(tailor), ["no_phone_daytime"])[0], "phone fixes dropped once she says no phone")
check(fits("order_book_day", profile_tags(tailor), ["no_phone_daytime"])[0], "paper order book fits without a phone")

print("Language-model layer (offline stand-in)")
check({r["id"] for r in read_reasons("I am not shy at all and I have plenty of time these days.")} == set(),
      "negation: 'not shy' is not read as fear of contacting customers")
check("care_time" in {r["id"] for r in read_reasons("By the time I finish cooking and the little ones' school, half the day is gone")},
      "paraphrase of care work is read")
check(RulesClassifier().predict("By the time I finish cooking and the little ones' school, half the day is gone") == {},
      "...which the keyword rules miss")
v = validate_barriers([{"id": "made_up", "confidence": 3}, {"id": "care_time", "confidence": 7}])
check(list(v) == ["care_time"] and v["care_time"]["confidence"] == 0.95, "unknown ids dropped, confidence clamped")
d = diagnose({"answer": "The phone is with my husband all day so I could not send it",
              "active": [{"id": "preorder_whatsapp", "needs_phone": True}, {"id": "record_card", "needs_phone": False}],
              "reasons_on_file": ["care_time"]})
check(d["cause"] == "could_not_use" and d["unusable"] == ["preorder_whatsapp"] and d["constraint"] == "no_phone_daytime",
      "diagnosis: phone problem -> only the phone fix is unusable")
check(validate_diagnosis({"cause": "x", "unusable": ["approve_credit"]}, {"record_card"})["unusable"] == [],
      "diagnosis cannot name a fix that is not on the plan")


class Broken:
    provider, model = "broken", "x"

    def run(self, *a):
        raise RuntimeError("network down")


fb = FallbackClassifier(ModelClassifier(llm=Broken()), RulesClassifier())
check(fb.predict("I don't write down my sales") == {"no_records": 0.75}, "model failure falls back to keyword rules")


class FakeClaude:
    """A fake Anthropic client: checks the request shape used for Claude Haiku."""
    def __init__(self):
        self.messages = self

    def create(self, **kw):
        assert kw["model"] == "claude-haiku-5-5" and kw["output_config"]["format"]["type"] == "json_schema"
        out = {"barriers": [{"id": "care_time", "confidence": 0.9, "evidence": "half the day"}], "reasoning": "x"}
        return types.SimpleNamespace(content=[types.SimpleNamespace(type="text", text=json.dumps(out))],
                                     usage=types.SimpleNamespace(input_tokens=900, output_tokens=40), stop_reason="end_turn")


class FakeOpenAI:
    def __init__(self):
        self.chat = types.SimpleNamespace(completions=self)

    def create(self, **kw):
        assert kw["model"] == "gpt-4.1-mini" and kw["response_format"]["json_schema"]["strict"] is True
        out = {"barriers": [{"id": "care_time", "confidence": 0.9, "evidence": "half the day"}], "reasoning": "x"}
        return types.SimpleNamespace(choices=[types.SimpleNamespace(message=types.SimpleNamespace(content=json.dumps(out)))],
                                     usage=types.SimpleNamespace(prompt_tokens=900, completion_tokens=40))


for prov, cl in (("claude", FakeClaude()), ("openai", FakeOpenAI())):
    llm = make_llm(prov, client=cl)
    check(ModelClassifier(llm=llm).predict("half the day goes in housework") == {"care_time": 0.9},
          f"{prov} back end: request shape and answer parsing (fake client, no network)")

print("Re-planning")
out = os.path.join(tempfile.gettempdir(), "eko_test_new")
shutil.rmtree(out, ignore_errors=True)
import replan_demo  # noqa: E402
import run_scenarios as rs  # noqa: E402
rs.OUT = out
os.makedirs(out, exist_ok=True)
w = replan_demo.run("t_demo", {})
rp = [r for r in w.state["measure"]["replans"] if r["eid"] == "P01"]
check(rp and rp[0]["week"] == 4 and rp[0]["after"] == ["order_book_day"], "tailor demo: plan changed at week 4 to the paper order book")
check("Week 4: behind on goal" in rp[0]["sentence"] and "because" in rp[0]["sentence"], "the change is logged in one plain sentence")
check(w.state["constraints"]["P01"] == ["no_phone_daytime"], "the constraint she told us is remembered")

# Interactive mode: a player who is behind at weeks 2 and 4 gets a plan change even without asking.
orig = Worker._on_track
Worker._on_track = lambda self, eid, wk: {**orig(self, eid, wk), "behind": True} if eid == "P09" else orig(self, eid, wk)
try:
    run = "t_live"
    shutil.rmtree(os.path.join(out, run), ignore_errors=True)
    opts = {"live": ["P09"]}
    lw = Worker(run, DATA, out, options=opts); lw.run()
    for _ in range(25):
        if lw.state["status"] == "DONE":
            break
        for h in lw.m.handoffs(status="open"):
            if h["entity"] == "P09" and h["to_whom"] == "entrepreneur":
                r = {"live_checkin": {"transcript": "I am scared of fraud on phone payments"},
                     "live_confirm": {"correct": True}, "approval": {"decision": "approve"},
                     "live_midpoint": {"transcript": "it is fine", "working": True}}.get(h["kind"], {"choices": ["1"]})
            else:
                r = default_policy(h)
            lw.m.answer_handoff(h["id"], r)
        lw = Worker(run, DATA, out, options=opts); lw.run()
    mp = lw.state["midpoint_done"]["P09"]
    check(mp["behind_twice"] and (mp["added"] or mp.get("escalated")),
          "live game: behind at weeks 2 and 4 -> the worker acts on its own (new fix, or a field agent if none fits)")
finally:
    Worker._on_track = orig
shutil.rmtree(out, ignore_errors=True)
print(f"\nall {ok} checks passed")
