"""Simulated humans for the automated scenarios.

In a live demo you answer handoffs yourself with:  python cli.py respond <RUN> <HANDOFF_ID> '<json>'
Here, a deterministic 'policy' answers them so scenarios are reproducible.
"""
import csv, json, os, zlib

_GT, _ANS = None, None
DATA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")


def _truth(eid):
    """The simulated entrepreneur knows her own situation (the hidden ground truth)."""
    global _GT
    if _GT is None:
        _GT = {r["entrepreneur_id"]: r["gt_barriers"].split("|") for r in csv.DictReader(open(os.path.join(DATA, "entrepreneurs.csv")))}
    return _GT[eid]


def _answers(eid):
    """What she says in an in-person check-in (same simulated answers as the voice check-in)."""
    global _ANS
    if _ANS is None:
        _ANS = {}
        for l in open(os.path.join(DATA, "interviews.jsonl")):
            if l.strip():
                n = json.loads(l); _ANS[n["entrepreneur_id"]] = n["text"]
    return _ANS.get(eid, "")


def default_policy(h):
    eid, kind, who = h["entity"], h["kind"], h["to_whom"]
    roll = zlib.crc32(h["id"].encode()) % 10
    if kind == "clarify":
        ids = json.loads(h["context"])["option_ids"]
        picks = [k for k, b in ids.items() if b in _truth(eid)]
        return {"choices": picks[:2] or ["1"], "channel": "keypad (simulated)"}
    if kind == "field_checkin":
        return {"transcript": _answers(eid), "by": "Eko field agent (simulated)"}
    if kind == "approval" and who == "entrepreneur":
        if roll == 0:
            return {"decision": "decline", "reason": "My customers don't like getting messages on Sunday"}
        if roll == 1:
            return {"decision": "approve", "edited_text": "Namaste! New stock has arrived, I have kept some aside for you."}
        return {"decision": "approve"}
    if kind == "approval" and who == "eko_team":
        return {"decision": "approve", "by": "Eko community manager (simulated)"}
    if kind == "conflict":
        return {"value": "active", "note": "Field visit: moved the shop into the home, still trading."}
    return {"ack": True, "by": "Eko team (simulated)"}


def answer_all(memory, policy=default_policy, only_kinds=None):
    answered = []
    for h in memory.handoffs(status="open"):
        if only_kinds and h["kind"] not in only_kinds:
            continue
        memory.answer_handoff(h["id"], policy(h))
        answered.append(h["id"])
    return answered
