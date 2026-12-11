"""Simulated humans for the automated scenarios.

In a live demo you answer handoffs yourself with:  python cli.py respond <RUN> <HANDOFF_ID> '<json>'
Here, a deterministic 'policy' answers them so scenarios are reproducible.
"""
import csv, json, os, zlib

from . import config as C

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


# What a simulated person says at a progress check-in when the plan does not touch their real reason
# (added 11 Dec 2026). Plain first-person wording, written to be different from the training snippets.
SAYINGS = {
    "care_time": "Honestly the trouble is my day: after cooking and looking after my mother-in-law there is hardly any time left.",
    "fear_contact": "I feel awkward ringing customers who stopped coming, so I don't contact them.",
    "fear_digital_payments": "I still don't trust phone payments, I worry the money will go and never reach me.",
    "no_remote_ordering": "My regulars cannot reach me to order unless they walk over, I have no home delivery.",
    "no_records": "I keep it all in my head, I don't know who still owes me.",
    "fear_trying_new": "I am worried my regulars will go away if I bring something different.",
    "doubts_new_practice": "Honestly these modern methods are not for people like me.",
    "app_confidence": "My son set it up and moved away, I don't know which button to press.",
    "lost_trust": "We applied before and nobody ever got back to us, so why try again?",
    "paperwork_travel": "It needs more documents and a whole day on the bus to the office.",
    "account_not_own": "It is all under my husband, he keeps the passbook.",
    "working_capital": "I have no cash to restock, so the shelves stay half empty.",
    "single_buyer": "The trader decides the rate and there is nobody else to sell to.",
    "platform_competition": "The delivery apps came and people buy there for less.",
    "supply_delays": "My supplier sends things late and customers don't wait.",
    "shrinking_demand": "Hardly anyone asks for this work any more.",
    "network_failure": "The network is so weak that payments keep failing.",
    "channel_unprofitable": "After their commission nothing was left for me.",
}
# Set by a scenario: {eid: {intervention: what the person says when asked about it}}. See scenarios/replan_demo.py.
SCENARIO_FRICTIONS = {}


def default_policy(h):
    eid, kind, who = h["entity"], h["kind"], h["to_whom"]
    roll = zlib.crc32(h["id"].encode()) % 10
    if kind == "clarify":
        ids = json.loads(h["context"])["option_ids"]
        picks = [k for k, b in ids.items() if b in _truth(eid)]
        return {"choices": picks[:2] or ["1"], "channel": "keypad (simulated)"}
    if kind == "progress_checkin":
        active = json.loads(h["context"]).get("active", [])
        for iv in active:
            if iv in SCENARIO_FRICTIONS.get(eid, {}):
                return {"transcript": SCENARIO_FRICTIONS[eid][iv]}
        truth = _truth(eid)
        if not any(set(C.INTERVENTIONS[iv]["targets"]) & set(truth) for iv in active if iv in C.INTERVENTIONS):
            return {"transcript": SAYINGS.get(truth[0], "I am not sure what is wrong.")}
        return {"transcript": "I am doing it. A few customers came back, it is slow but it is starting."}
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
