"""Record a few sample conversations from the interactive version, for the website.

  python scenarios/sample_conversations.py

Each sample plays one synthetic entrepreneur through the same engine the website uses
(webapp/replay.py, keyword mode), with answers written in advance below. The page text the worker
shows, the answers, the plan, the activity panel and the simulated result are saved to
outputs/sample_conversations.json. Nothing here is a real person or a real conversation.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
os.environ.setdefault("EKO_FAST_DB", "1")
from webapp.replay import play  # noqa: E402

# (id, title, what it shows, answers by question kind). Lists are used in order.
SAMPLES = [
    {"eid": "P09", "title": "Mithu, vegetable vendor: the worker understands the first answer",
     "shows": "A clear typed answer is understood and read back with its COM-B code. Mithu says yes, approves "
              "the suggested help, and says at week 4 that it is working.",
     "script": {"live_checkin": ["I look after my mother-in-law and the children, so I reach the market late "
                                 "and my regulars have already bought from someone else"],
                "live_confirm": [True], "approval": ["approve"],
                "live_midpoint": [("I tell my regulars the days I will be there, and some wait for me now", True)]}},
    {"eid": "P02", "title": "Mangal, papad and pickle maker: a vague answer, so the worker asks a keypad question",
     "shows": "The first answer gives no clear reason, so instead of guessing the worker asks one multiple-choice "
              "question (on a real call, a keypad press).",
     "script": {"live_checkin": ["I don't know, things are just slow these days"],
                "clarify": [["2"]], "live_confirm": [True], "approval": ["approve"],
                "live_midpoint": [("I tried one new pickle at the market, a few people bought it", True)]}},
    {"eid": "P04", "title": "Phoolmati, general store: the person says the worker got it wrong",
     "shows": "The worker reads back a reason, the person says it is wrong, and the worker asks a short "
              "question instead of arguing. A money-related reason is treated as sensitive.",
     "script": {"live_checkin": ["I have no money and I fear phone payments"],
                "live_confirm": [False], "clarify": [["4"]], "approval": ["approve"],
                "live_midpoint": [("Not really, nothing has changed yet", False)]}},
]


def answer_for(q, script, used):
    kind = q["kind"]
    i = used.get(kind, 0)
    used[kind] = i + 1
    pick = script.get(kind, [])
    v = pick[min(i, len(pick) - 1)] if pick else None
    if kind == "live_checkin":
        return {"kind": kind, "text": v or "I am not sure"}
    if kind == "live_confirm":
        return {"kind": kind, "correct": True if v is None else bool(v)}
    if kind == "clarify":
        return {"kind": kind, "choices": v or ["1"]}
    if kind == "approval":
        return {"kind": kind, "choice": v or "approve", "text": ""}
    if kind == "live_midpoint":
        text, working = v or ("It is going fine", True)
        return {"kind": kind, "text": text, "working": working}
    raise ValueError(kind)


def record(sample):
    answers, used = [], {}
    for _ in range(40):
        out = play(sample["eid"], answers)
        if out["finished"]:
            break
        answers.append(answer_for(out["question"], sample["script"], used))
    else:
        raise RuntimeError(f"{sample['eid']} did not finish")
    r = out["result"]
    a = out["activity"]
    return {"eid": sample["eid"], "title": sample["title"], "shows": sample["shows"], "intro": out["intro"],
            "events": out["events"], "answers": answers,
            "result": {"lines": r.get("lines", []), "group": r.get("group", "")},
            "activity": {"plan": a["plan"], "plan_note": a["plan_note"],
                         "checks": [{k: c[k] for k in ("tool", "outcome", "reason")} for c in a["checks"]],
                         "eko": [{k: x[k] for k in ("kind", "question")} for x in a["eko"]]}}


def main():
    res = [record(s) for s in SAMPLES]
    path = os.path.join(ROOT, "outputs", "sample_conversations.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(res, f, indent=1, ensure_ascii=False)
    for s in res:
        print(s["eid"], len(s["events"]), "steps;", len(s["answers"]), "answers")
    print("written", path)


if __name__ == "__main__":
    main()
