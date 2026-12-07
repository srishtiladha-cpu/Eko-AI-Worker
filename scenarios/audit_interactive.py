"""Audit the interactive mode: play every playable persona with many typed answers, check each step."""
import json, os, re, shutil, sys, tempfile, time, multiprocessing as mp
PROTO = sys.argv[1] if len(sys.argv) > 1 else os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROTO)
os.environ["EKO_FAST_DB"] = "1"
from worker import config as C
from worker.agent import Worker, NO_NUDGE
from worker.humans import default_policy
from worker.privacy import find_pii

# Plain answers written fresh for this audit (not copied from the training or test phrasings).
NATURAL = {
    "care_time": "My mother-in-law is sick and I look after her and the kids, so I open the stall late",
    "fear_contact": "I feel shy to call or text customers, I just wait for them to come",
    "fear_digital_payments": "Someone in my lane lost money on a phone payment so I only take notes",
    "no_remote_ordering": "People ask if they can order from home but I have no way to take orders",
    "no_records": "I keep everything in my head, I never write what sold or who owes me",
    "fear_trying_new": "If I change anything my old customers may stop coming",
    "doubts_new_practice": "Those modern ideas are for educated people, not for someone like me",
    "app_confidence": "My daughter used to do the phone things, now she is married and I cannot",
    "lost_trust": "I went to apply, they never called back, so what is the use",
    "paperwork_travel": "Too many documents and the office is two buses away",
    "account_not_own": "My husband keeps the passbook and decides everything about money",
    "working_capital": "I have no cash in hand to fill the shelves",
    "single_buyer": "Only one middleman buys my milk and he decides the rate",
    "platform_competition": "Online shops deliver to homes and are cheaper",
    "supply_delays": "My wholesaler sends goods late so customers go elsewhere",
    "shrinking_demand": "Hardly anyone needs this work anymore",
    "network_failure": "There is no signal here so payments fail",
    "channel_unprofitable": "The app took a big cut so I stopped, I earn more directly",
}
EXTRA = {
    "vague": "I don't know, things are just slow",
    "pii": "Call me on 9876543210, the account number is 123456789012, my husband handles the bank",
    "multi": "I have no money to buy stock and I am scared of phone payments",
    "hindi": "ghar ka kaam bahut hai, dukaan der se kholti hoon",
}

def play(args):
    eid, label, text, intended, confirm = args
    run = f"audit_{eid}_{label}"
    out = os.path.join(tempfile.gettempdir(), "eko_audit_out")
    shutil.rmtree(os.path.join(out, run), ignore_errors=True)
    opts = {"live": [eid]}
    w = Worker(run, os.path.join(PROTO, "data"), out, options=opts); w.run()
    asked_clarify, confirm_shown, approvals = False, None, 0
    for _ in range(25):
        if w.state["status"] == "DONE":
            break
        for h in w.m.handoffs(status="open"):
            if h["entity"] == eid and h["to_whom"] == "entrepreneur":
                k = h["kind"]; ctx = json.loads(h["context"])
                if k == "live_checkin":
                    r = {"transcript": text}
                elif k == "live_confirm":
                    confirm_shown = [u["barrier"] for u in ctx["understood"]]
                    r = {"correct": confirm if intended else True}
                elif k == "clarify":
                    asked_clarify = True
                    pick = [n for n, b in ctx["option_ids"].items() if b == intended]
                    r = {"choices": pick or ["1"]}
                elif k == "approval":
                    approvals += 1; r = {"decision": "approve"}
                else:
                    r = {"ack": True}
                w.m.answer_handoff(h["id"], r)
            else:
                w.m.answer_handoff(h["id"], default_policy(h))
        w = Worker(run, os.path.join(PROTO, "data"), out, options=opts); w.run()
    st = w.state
    plan = st.get("plan", {}).get(eid, {})
    items = [v for v in st["items"].values() if v["eid"] == eid]
    final = [r["obj"] for r in w.m.related(eid, "HAS_BARRIER") if r["weight"] >= 0.4]
    outbox = []
    ob = os.path.join(out, run, "outbox.jsonl")
    if os.path.exists(ob):
        outbox = [json.loads(l) for l in open(ob) if eid in l]
    facts = [dict(r) for r in w.m.db.execute("SELECT * FROM facts WHERE entity=?", (eid,))]
    # Personal numbers anywhere in memory: facts, handoff answers and the episode log.
    stored = [json.dumps(f) for f in facts] + [json.dumps(dict(r)) for r in w.m.db.execute(
        "SELECT response FROM handoffs WHERE entity=?", (eid,))] + [json.dumps(dict(r)) for r in w.m.db.execute(
        "SELECT detail FROM episodes WHERE entity=?", (eid,))]
    pii_stored = any(find_pii(x) for x in stored)
    # The full typed answer must not be kept in the handoff record (a short redacted quote in facts is allowed).
    raw_kept = any(text[:40] in json.dumps(dict(r), ensure_ascii=False) for r in w.m.db.execute(
        "SELECT response FROM handoffs WHERE entity=?", (eid,)))
    open_h = [h["id"] for h in w.m.handoffs(status="open")]
    return {"eid": eid, "label": label, "text": text, "intended": intended, "status": st["status"],
            "path": st["segments"][eid]["primary"], "heard": st.get("live", {}).get(eid, {}).get("heard"),
            "confirm_shown": confirm_shown, "asked_clarify": asked_clarify, "final_barriers": final,
            "plan_active": plan.get("active"), "note": plan.get("note"), "items": [(i["iv"], i["status"]) for i in items],
            "approvals": approvals, "outbox": outbox, "pii_stored": pii_stored, "raw_answer_kept": raw_kept, "open_handoffs": open_h,
            "sex": st["profiles"][eid].get("gender", "")}

if __name__ == "__main__":
    w = Worker("audit_probe", os.path.join(PROTO, "data"), os.path.join(tempfile.gettempdir(), "eko_audit_out"), options={"live": ["P01"]}); w.run()
    st = w.state
    playable = [e for e in sorted(st["profiles"]) if e not in st["holdout"]
                and st["profiles"][e]["consent_to_tips"] == "yes" and st["segments"][e]["primary"] in C.PATHS]
    jobs = []
    for e in playable:
        path = st["segments"][e]["primary"]
        for b in C.CLARIFY_OPTIONS[path]:
            jobs.append((e, b, NATURAL[b], b, True))
        for lab, t in EXTRA.items():
            jobs.append((e, lab, t, {"multi": "working_capital", "hindi": "care_time", "pii": "account_not_own"}.get(lab), True))
        jobs.append((e, "wrongread", "I have no money and fear phone payments", C.CLARIFY_OPTIONS[path][0], False))
    t0 = time.time()
    with mp.Pool(4) as pool:
        res = pool.map(play, jobs)
    json.dump(res, open(os.path.join(PROTO, "outputs", "audit_interactive.json"), "w"), indent=1)
    print(len(res), "games in", round(time.time() - t0), "s")
    fresh = [r for r in res if r["label"] in NATURAL]
    print(f"fresh answers understood: {sum(r['intended'] in (r['heard'] or []) for r in fresh)}/{len(fresh)}; "
          f"with an extra, wrong reason: {sum(bool(set(r['heard'] or []) - {r['intended']}) for r in fresh)}; "
          f"games finished: {sum(r['status'] == 'DONE' for r in res)}/{len(res)}; "
          f"personal numbers stored: {sum(r['pii_stored'] for r in res)}; full answers kept in handoffs: {sum(r['raw_answer_kept'] for r in res)}")
