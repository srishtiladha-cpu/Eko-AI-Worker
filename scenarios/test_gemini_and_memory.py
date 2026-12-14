"""Checks for the 14 Dec 2026 additions: the Gemini back end, the plan critic, and the conversation memory.

  python scenarios/test_gemini_and_memory.py      # no network, no key: Gemini is a FAKE client here

What is checked
  Gemini       request shape (system prompt, JSON schema, JSON mime type), answer parsing, token counts;
               rate limits (429) are retried with Google's retryDelay or backoff; a used-up daily quota is not;
               no key -> the offline stand-in answers and says why.
  Critic       a whole interactive game for the home tailor (P01) with a fake Gemini that first words the help
               for a market stall: the rules' check rejects it, the plan is rewritten, and the message the
               tailor gets fits someone who works from home.
  Memory       every answer is stored (redacted) in the SQLite memory; the summary goes into later prompts
               (the plan prompt contains what she said at the check-in); the week-4 re-planning prompt in the
               tailor demo contains her earlier answers.
  Messages     in the normal batch run, no message to someone who works from home talks about a market.
"""
import json, os, shutil, sys, tempfile, types
os.environ.setdefault("EKO_FAST_DB", "1")
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT); sys.path.insert(0, HERE)
for k in ("GEMINI_API_KEY", "GOOGLE_API_KEY", "EKO_LLM", "EKO_BRAIN"):
    os.environ.pop(k, None)
from worker import config as C                                    # noqa: E402
from worker import llm_tasks as T                                 # noqa: E402
from worker.agent import Worker                                   # noqa: E402
from worker.humans import default_policy                          # noqa: E402
from worker.llm import GeminiBrain, choose_provider               # noqa: E402
from worker.personalize import message_problems, profile_tags     # noqa: E402

DATA = os.path.join(ROOT, "data")
ok = 0


def check(cond, what):
    global ok
    assert cond, what
    ok += 1
    print("  ok ", what)


def answer(obj, tokens=(900, 120)):
    return types.SimpleNamespace(
        text=json.dumps(obj), candidates=[types.SimpleNamespace(finish_reason=types.SimpleNamespace(name="STOP"))],
        usage_metadata=types.SimpleNamespace(prompt_token_count=tokens[0], candidates_token_count=tokens[1],
                                             thoughts_token_count=0))


class RateLimited(Exception):
    def __init__(self, details, code=429):
        super().__init__(f"{code} RESOURCE_EXHAUSTED")
        self.code, self.details = code, details


class FakeModels:
    """Stands in for genai.Client().models. script(config, contents) -> dict, or an exception to raise."""

    def __init__(self, script):
        self.script, self.calls = script, []

    def generate_content(self, model, contents, config):
        self.calls.append({"model": model, "contents": contents, "config": config})
        out = self.script(config, contents)
        if isinstance(out, Exception):
            raise out
        return answer(out)


def fake_client(script):
    return types.SimpleNamespace(models=FakeModels(script))


# ------------------------------------------------------------------------------------------------ Gemini
print("Gemini back end (fake client, no network)")
cl = fake_client(lambda cfg, c: {"barriers": [{"id": "care_time", "confidence": 0.8, "evidence": "cooking"}],
                                 "reasoning": "care work"})
g = T.GeminiJSON("gemini-3.5-flash-lite", client=cl, sleep=lambda s: None)
out = g.run("classify_barriers", {"text": "By the time I finish cooking, call me on 9876543210, half the day is gone"})
call = cl.models.calls[0]
check(call["config"].response_mime_type == "application/json" and call["config"].response_json_schema["type"] == "object",
      "asks for JSON that matches the task's schema")
check("CATALOGUE" in call["config"].system_instruction and "OUTPUT" in call["config"].system_instruction,
      "system prompt carries the role, task, catalogue and output rule")
check("9876543210" not in call["contents"], "phone number redacted before it is sent")
check(out["barriers"][0]["id"] == "care_time" and g.usage["calls"] == 1 and g.usage["input_tokens"] == 900,
      "answer parsed and tokens counted")

waits = []
tries = iter([RateLimited({"error": {"details": [{"@type": "type.googleapis.com/google.rpc.RetryInfo",
                                                  "retryDelay": "7s"}]}}),
              RateLimited("503 UNAVAILABLE", code=503),
              {"barriers": [], "reasoning": "none"}])
g2 = T.GeminiJSON(client=fake_client(lambda cfg, c: next(tries)), sleep=waits.append)
g2.run("classify_barriers", {"text": "fine"})
check(len(waits) == 2 and 7 <= waits[0] < 8.01, "429 retried after Google's own retryDelay (7 s), then a 503 retried")
check(waits[1] <= 5.01, "the 503 is retried with a short backoff")

daily = T.GeminiJSON(client=fake_client(lambda cfg, c: RateLimited(
    "quotaId: GenerateRequestsPerDayPerProjectPerModel-FreeTier")), sleep=waits.append)
n = len(waits)
try:
    daily.run("classify_barriers", {"text": "x"}); raised = ""
except RuntimeError as e:
    raised = str(e)
check("daily limit" in raised and len(waits) == n, "a used-up daily quota is not retried, and says so")

forever = T.GeminiJSON(client=fake_client(lambda cfg, c: RateLimited("per minute")), sleep=lambda s: None)
try:
    forever.run("classify_barriers", {"text": "x"}); gave_up = False
except Exception:
    gave_up = True
check(gave_up and len(forever.client.models.calls) == 6, "gives up after 6 tries (5 waits)")

m = T.make_llm("gemini")
check(m.provider == "mock" and "Gemini is not available" in m.unavailable, "no key: the offline stand-in, saying why")
wf = T.WithFallback(daily, T.make_llm("mock"))
r = wf.run("classify_barriers", {"text": "I look after my mother-in-law all morning"})
check(wf.answered_by == "mock" and wf.gave_up and "barriers" in r, "Gemini out of quota mid-game: the stand-in answers")
os.environ["GEMINI_API_KEY"] = "test-key-not-real"
check(choose_provider() == "gemini" and choose_provider("claude") == "claude", "GEMINI_API_KEY alone selects Gemini")
os.environ.pop("GEMINI_API_KEY")

# ------------------------------------------------------------------------------------------------ critic
print("Personalised plan with a critic (home tailor P01, fake Gemini)")
tailor = {"business_type": "Tailoring (home-based)", "device": "Shared smartphone (husband's), 4G"}
check(message_problems("See you at the Tuesday market with new stock!", profile_tags(tailor)) != "",
      "rules' message check: a market for a home tailor is rejected")
check(message_problems("Show one new blouse design to three regular customers when they next come for a fitting.",
                       profile_tags(tailor)) == "", "...and a home-based wording passes")

seen = {"plan_prompts": [], "critic": 0}


def script(cfg, contents):
    sysmsg = cfg.system_instruction
    if "TASK: a check-in call" in sysmsg:
        if "Entrepreneur:" not in contents:
            return {"action": "ask", "say": "Namaste Sunita. Fewer customers come back lately. What has changed?",
                    "reasoning": "open question", "summary": "", "barriers": []}
        return {"action": "finish", "say": "So looking after the family leaves you few hours to stitch. Thank you.",
                "reasoning": "reason is clear", "summary": "Care work limits stitching hours.",
                "barriers": [{"id": "care_time", "confidence": 0.9,
                              "evidence": "I cook and look after my mother-in-law, I only stitch in the afternoon"}]}
    if "TASK: choose the help" in sysmsg:
        seen["plan_prompts"].append(contents)
        allowed = cfg.response_json_schema["properties"]["choices"]["items"]["properties"]["intervention"]["enum"]
        if "<rejected_before>" not in contents:      # first draft: worded for a market stall
            msg = "Sunita, tell your customers you will be at the Tuesday market with new stock. A draft you can change."
        else:
            msg = ("Sunita, you stitch in the afternoons. Take blouse orders ahead from your regular customers, "
                   "with a ready-by date that fits those hours. Here is a draft you can change.")
        return {"reasoning": "fits her afternoons", "choices": [
            {"intervention": allowed[0], "why_for_this_person": "Her hours are short.", "message_to_entrepreneur": msg}]}
    if "strict reviewer" in sysmsg:
        seen["critic"] += 1
        props = cfg.response_json_schema["properties"]["verdicts"]["items"]["properties"]["intervention"]["enum"]
        return {"verdicts": [{"intervention": i, "fits": True, "problem": ""} for i in props]}
    if "TASK: the week-4 follow-up" in sysmsg:
        return {"action": "finish", "say": "Thank you, we carry on.", "reasoning": "working", "summary": "Going ok.",
                "barriers": [], "working": True, "swap_to": "none", "message_to_entrepreneur": ""}
    raise AssertionError("unexpected prompt: " + sysmsg[:80])


brain = GeminiBrain(client=fake_client(script), sleep=lambda s: None)
out_dir = tempfile.mkdtemp(prefix="eko-gm-")
run, opts = "t_gemini_live", {"live": ["P01"], "llm": brain}
w = Worker(run, DATA, out_dir, options=opts); w.run()
for _ in range(25):
    if w.state["status"] == "DONE":
        break
    for h in w.m.handoffs(status="open"):
        if h["entity"] == "P01" and h["to_whom"] == "entrepreneur":
            if h["kind"] in ("live_checkin", "live_midpoint"):
                ctx = json.loads(h["context"])
                c = {"name": "Sunita", "business": "Tailoring", "location": "", "language": ctx.get("language", ""),
                     "path": ctx.get("path", ""), "why_calling": ctx.get("why_calling", ""), **ctx}
                turn = brain.checkin_turn if h["kind"] == "live_checkin" else brain.midpoint_turn
                hist = []
                o = turn(c, hist)
                hist += [("assistant", o["say"]), ("entrepreneur",
                         "I cook and look after my mother-in-law, I only stitch in the afternoon. My number is 9876543210")]
                o = turn(c, hist)
                r = {"transcript": hist[-1][1], "barriers": o.get("barriers", []), "summary": o.get("summary", ""),
                     "by": "gemini", "chat": hist + [("assistant", o["say"])], "working": o.get("working")}
            else:
                r = {"live_confirm": {"correct": True}, "approval": {"decision": "approve"}}.get(h["kind"], {"choices": ["1"]})
        else:
            r = default_policy(h)
        w.m.answer_handoff(h["id"], r)
    w = Worker(run, DATA, out_dir, options=opts); w.run()
plan = w.state["plan"]["P01"]
crit = plan.get("critic", [])
check(len(seen["plan_prompts"]) == 2 and crit and crit[0]["rejected"], "first draft rejected by the critic, plan rewritten once")
check("market" in json.dumps(crit[0]["rejected"]).lower(), "the rejection says why (a market, but she works from home)")
check(all("market" not in t.lower() for t in plan.get("custom_text", {}).values()) and plan.get("custom_text"),
      "the message she gets fits someone who works from home")
check(seen["critic"] >= 1, "the reviewer call ran on the rewritten plan")
check(plan.get("planned_by", "").startswith("gemini"), "plan marked as chosen by Gemini within the rules")

# ------------------------------------------------------------------------------------------------ memory
print("Conversation memory")
turns = w.m.turns("P01")
said = " ".join(t["text"] for t in turns)
check(any(t["speaker"] == "worker" for t in turns) and any(t["speaker"] == "entrepreneur" for t in turns),
      f"the whole conversation is stored ({len(turns)} turns: the worker's questions and her answers)")
check("mother-in-law" in said and "9876543210" not in said, "her words are kept, her phone number is not")
p0 = seen["plan_prompts"][0]
check("<memory>" in p0 and "mother-in-law" in p0 and "<profile>" in p0 and "works from home" in p0,
      "the plan prompt carries her profile and what she said at the check-in")
ctxt = w.memory_context("P01")
check("Reasons on file" in ctxt and "Help so far" in ctxt and "What was said" in ctxt,
      "memory summary: reasons, help so far, and what was said")
sens = Worker("t_sens", DATA, out_dir, options={"live": []})
sens.state.setdefault("profiles", {})
sens._remember("P02", "test", "entrepreneur", "My husband keeps the passbook and decides about the money")
stored = sens.m.turns("P02")
check(stored and "not stored" in stored[0]["text"], "a sensitive detail about money control is not stored word for word")

import run_scenarios as rs                                          # noqa: E402
import replan_demo                                                  # noqa: E402
rs.OUT = out_dir
d = replan_demo.run("t_demo_mem", {})
fed = [json.loads(e["detail"]) for e in d.m.episodes(kind="memory_fed_to_prompt") if e["entity"] == "P01"]
check(fed and "phone is my husband" in fed[0]["memory"] and "Reasons on file" in fed[0]["memory"],
      "week-4 re-planning prompt includes her earlier reasons and what she just said")

print("Messages in the normal batch run")
s1 = d.state
bad, n_home = [], 0
for line in open(os.path.join(out_dir, "t_demo_mem", "outbox.jsonl"), encoding="utf-8"):
    rec = json.loads(line)
    eid = rec.get("entity")
    if eid not in s1["profiles"] or rec.get("tool") == "run_checkin" or \
            (rec.get("args", {}).get("message") or {}).get("to") == "eko_team":
        continue
    tags = profile_tags(s1["profiles"][eid])
    if tags["workplace"] != "home":
        continue
    n_home += 1
    text = json.dumps(rec.get("args", {}), ensure_ascii=False)
    if message_problems(text, tags):
        bad.append((eid, message_problems(text, tags)))
check(n_home > 0 and not bad, f"none of the {n_home} messages to people who work from home mentions a market or stall"
      + (f" (found: {bad[:2]})" if bad else ""))
shutil.rmtree(out_dir, ignore_errors=True)
print(f"\nall {ok} checks passed")
