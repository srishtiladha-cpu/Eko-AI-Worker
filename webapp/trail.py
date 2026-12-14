"""How and why the worker decided, in plain words (added 14 Dec 2026, after reviewer feedback).

Everything here READS the worker's own state and SQLite memory; nothing changes what the worker does,
so the saved results stay as they were. Used by both web apps and by scenarios/group_view.py.

  decision_trail(w, eid)  the chain for one person: what the worker saw in the data -> its hypothesis
                          about why (COM-B component and the evidence) -> the help it chose and why that
                          help targets that barrier -> what it expected -> what happened when it checked
                          at weeks 2, 4 and 6, and why the plan changed or stayed.
  actions(w, eid)         every action about the person, each labelled with WHO acted: done by the worker
                          on its own, done after a person's OK, passed to a person, waiting for an OK
                          (only suggested so far), or not done.
  memory_view(w, eid)     what the worker stored about the person and what it recalled into its prompts,
                          with phone, account and money figures hidden.
  group_row(w, eid)       one line for the whole-group table.
"""
import json
import re
import statistics

from worker import config as C
from worker.privacy import redact

# ---------------------------------------------------------------- COM-B in plain words
COMB = {
    "C-Ph": ("Capability", "physical", "time, energy or physical skill"),
    "C-Ps": ("Capability", "psychological", "knowing how; confidence with the steps"),
    "O-Ph": ("Opportunity", "physical", "money, tools, distance, network, hours in the day"),
    "O-So": ("Opportunity", "social", "family, customers, community"),
    "M-Re": ("Motivation", "reflective", "beliefs about whether it is worth it"),
    "M-Au": ("Motivation", "automatic", "fear, habit, gut feeling"),
}
# Which kinds of intervention can change each COM-B component: the Behaviour Change Wheel's linkage
# (Michie, van Stralen and West, 2011, simplified). Used to check, and to say, why a fix fits a barrier.
CHANGES = {
    "C-Ph": ["training", "enablement"],
    "C-Ps": ["education", "training", "enablement"],
    "O-Ph": ["environmental restructuring", "enablement", "training"],
    "O-So": ["modelling", "enablement", "environmental restructuring"],
    "M-Re": ["education", "persuasion", "modelling"],
    "M-Au": ["persuasion", "modelling", "environmental restructuring", "enablement", "training"],
}
FUNCTION_WORDS = {
    "environmental restructuring": "changing her surroundings or routine so the behaviour is easier",
    "enablement": "removing a practical obstacle",
    "training": "building the skill step by step",
    "education": "giving her information she can check",
    "persuasion": "speaking to the feeling directly",
    "modelling": "showing someone like her who did it",
}
OWNER_WORDS = {"hers": "something she can change with support",
               "mixed": "partly outside her control",
               "structural": "outside her control"}
SOURCE_WORDS = {"entrepreneur_interview": "her own words in the check-in", "field_agent_note": "a field agent's note",
                "transaction_log": "transaction records", "service_usage_log": "service records",
                "customer_feedback": "customer feedback", "self_report": "her own report", "design": "the worker's rules",
                "worker_inference": "the worker's inference"}
TARGET = {"LOSING_REPEAT": f"+{C.GOAL['target_repeat_lift_pp']:g} points of repeat customers against the holdout by week 8",
          "STAGNANT_SALES": f"+{C.GOAL['target_sales_lift_pct']:g}% weekly sales against the holdout by week 8",
          "DISENGAGED": f"using the service again (at least {C.GOAL['readoption_min_uses_weeks_5_8']} uses in weeks 5 to 8)"}
NO_NUDGE = {"structural_referral", "reasoned_exit"}

# ---------------------------------------------------------------- who acted: one legend for both apps
MODES = {
    "worker":   {"label": "Done by the worker", "icon": "✓",
                 "means": "The worker did this on its own: it was low-risk and allowed without asking."},
    "approved": {"label": "Done after an OK", "icon": "✓",
                 "means": "The worker only suggested it; it went ahead after the person or the Eko team said yes."},
    "handed":   {"label": "Passed to a person", "icon": "→",
                 "means": "The worker did not act itself: it referred the case to someone at Eko."},
    "waiting":  {"label": "Suggested · waiting for OK", "icon": "‖",
                 "means": "Only a suggestion so far. Nothing happens until someone says yes."},
    "stopped":  {"label": "Not done", "icon": "✕",
                 "means": "Declined, blocked by the rules, stopped, or it could not be delivered."},
}
CHANNEL_WORDS = {"ivr": "IVR phone call", "whatsapp_voice": "WhatsApp voice note", "sms": "SMS",
                 "field_agent": "Eko field agent", "field_agent_queue": "Eko field agent", "internal": "",
                 "interactive": "this typed conversation"}
STATUS_WORDS = {"done": "done", "awaiting_entrepreneur": "waiting for her OK", "awaiting_eko_team": "waiting for the Eko team's OK",
                "retired": "stopped at a review", "declined": "she said no", "blocked": "blocked by the rules",
                "failed": "could not be delivered", "not_executed_timeout": "no answer in time, not sent",
                "planned": "planned", "on_hold": "on hold until the Eko team confirms a fact"}


def comb_words(code):
    c, kind, what = COMB.get(code, ("", "", ""))
    return f"{c} ({kind})" if c else code


def short(iv):
    spec = C.INTERVENTIONS.get(iv)
    return spec["label"].split(",")[0].split(":")[0].split(" (")[0] if spec else iv


def label(iv):
    return C.INTERVENTIONS[iv]["label"] if iv in C.INTERVENTIONS else iv


def hide_numbers(text):
    """Redact identifiers (phone, account, Aadhaar-like, UPI) and hide money figures."""
    t = redact(str(text or ""))
    t = re.sub(r"(?:Rs\.?|INR|₹)\s?[\d,]+(?:\.\d+)?", "Rs [amount hidden]", t, flags=re.I)
    t = re.sub(r"\b\d{1,3}(?:,\d{2,3})+\b|\b\d{4,}(?:\.\d+)?\b", "[number hidden]", t)
    return t


def _functions(iv):
    f = C.INTERVENTIONS[iv]["function"]
    return [k for k in FUNCTION_WORDS if k in f]


def _evidence(w, eid, b):
    row = w.m.db.execute("SELECT evidence, source FROM facts WHERE entity=? AND key=? AND status='active' "
                         "ORDER BY trust DESC LIMIT 1", (eid, f"barrier:{b}")).fetchone()
    if not row:
        return "", ""
    ev = row["evidence"] or ""
    for pre in ("claude: ", "gemini: ", "keypad: ", "model: ", "claude-cli: "):
        if ev.lower().startswith(pre):
            ev = ev[len(pre):]
    src = SOURCE_WORDS.get(row["source"], row["source"].replace("_", " "))
    low = ev.lower()
    if low.startswith("keypad answer"):
        return "She picked this reason from the keypad list.", "her keypad answer"
    if low.startswith("chose option"):
        return hide_numbers(ev[:1].upper() + ev[1:]), "her choice at the week-4 call"
    if low.startswith("progress check-in: "):
        ev, src = ev[len("progress check-in: "):], "her answer at a progress check-in"
        ev = ev[:1].upper() + ev[1:]
    return hide_numbers(ev), src


# ---------------------------------------------------------------- 1. what the worker saw
def signals(w, eid):
    s = w.state
    b, seg = s["baseline"][eid], s["segments"][eid]["primary"]
    out = []
    if seg == "LOSING_REPEAT":
        rr = b["repeat_rate_series"]
        out.append(f"Share of customers who come back fell from about {statistics.mean(rr[:4]):.0f}% to "
                   f"{statistics.mean(rr[-4:]):.0f}% over 12 weeks ({b['slope_pp']:+.1f} points a week).")
    elif seg == "STAGNANT_SALES":
        out.append(f"Sales changed by {b['sales_growth']:+.1%} between the first and last 4 of 12 weeks: flat.")
    elif seg == "DISENGAGED":
        svc = s["profiles"][eid].get("dropped_service") or "an Eko service"
        out.append(f"Used {svc} {b['svc_early']} times early on, and not at all in the last 4 weeks.")
    rule = C.PATHS.get(seg, {}).get("rule")
    path = C.PATHS.get(seg, {}).get("name", "no path: the numbers fit none of the three")
    for e in w.m.episodes(kind="conflict_resolved"):
        if e["entity"] != eid:
            continue
        d = json.loads(e["detail"])
        srcs = sorted(d.get("sources", []), key=lambda x: -x[2])
        if len(srcs) > 1:
            keep, other = srcs[0], srcs[-1]
            out.append(f"Sources disagreed on '{d['key'].replace('_', ' ')}': {SOURCE_WORDS.get(other[0], other[0])} said "
                       f"{json.loads(other[1])}, {SOURCE_WORDS.get(keep[0], keep[0])} said {json.loads(keep[1])}. "
                       f"It kept the more trusted one (trust {keep[2]:.2f} against {other[2]:.2f}).")
    if any(i["eid"] == eid and i["insight"] == "perception_gap" for i in s.get("insights", [])):
        out.append("She believes customers are coming back more, but the records say fewer: the worker will show "
                   "her own numbers gently before suggesting anything.")
    return {"path": path, "rule": rule, "seen": out}


# ---------------------------------------------------------------- 2. why: the hypothesis
def hypotheses(w, eid):
    rows = []
    for r in sorted(w.m.related(eid, "HAS_BARRIER"), key=lambda r: -r["weight"]):
        b = r["obj"]
        if b not in C.BARRIERS:
            continue
        spec = C.BARRIERS[b]
        ev, src = _evidence(w, eid, b)
        c, kind, what = COMB[spec["comb"]]
        rows.append({"id": b, "label": spec["label"], "component": f"{c} ({kind})", "component_means": what,
                     "confidence": round(r["weight"], 2), "used": r["weight"] >= 0.4, "owner": spec["owner"],
                     "owner_words": OWNER_WORDS[spec["owner"]],
                     "evidence": "" if b in C.SENSITIVE_BARRIERS else ev,
                     "sensitive": b in C.SENSITIVE_BARRIERS, "source": src})
    return rows


# ---------------------------------------------------------------- 3. what it chose, and why that targets the barrier
def _link(iv, reasons):
    """The explicit hypothesis -> suggestion link for one fix."""
    spec = C.INTERVENTIONS[iv]
    hit = [r for r in reasons if r["used"] and r["id"] in spec["targets"]]
    if iv in NO_NUDGE:
        r = hit[0] if hit else None
        because = (f"'{r['label']}' is {r['owner_words']}" if r else "the reason is outside her control")
        return {"barrier": r["label"] if r else "", "component": r["component"] if r else "",
                "so": spec["label"], "why": f"Because {because}, nudging her would not help: "
                f"{spec['mechanism'][0].lower() + spec['mechanism'][1:]}", "fits_comb": None, "how": ""}
    if not hit:
        return {"barrier": "", "component": "", "so": spec["label"], "fits_comb": None, "how": "",
                "why": "The worker had no reason on file it was sure of, so this is the path's default help. "
                       "It is a guess, and the week-2 and week-4 reviews check it."}
    r = hit[0]
    code = C.BARRIERS[r["id"]]["comb"]
    fns = _functions(iv)
    ok = [f for f in fns if f in CHANGES[code]]
    how = "; ".join(FUNCTION_WORDS[f] for f in fns) or spec["function"]
    if ok:
        fit = (f"In COM-B terms this is a barrier of {r['component']}: {COMB[code][2]}. "
               f"{' and '.join(ok).capitalize()} is one of the ways to change that kind of barrier.")
    else:
        fit = (f"Note: {spec['function']} is not a usual way to change a barrier of {r['component']}; "
               "the worker chose it because it is the fix on file for this reason.")
    return {"barrier": r["label"], "component": r["component"], "so": spec["label"], "how": how,
            "fits_comb": bool(ok), "why": f"{fit} How it should work: {spec['mechanism']}"}


def _mode(w, it):
    st, tool = it["status"], it["tool"]
    tier = w.tools.tier(tool)
    if st == "done":
        if tool == "create_handoff":
            return "handed"
        if tier in ("ENTREPRENEUR_APPROVAL", "EKO_APPROVAL") or it.get("ask_first"):
            return "approved"
        return "worker"
    if st in ("awaiting_entrepreneur", "awaiting_eko_team", "planned", "on_hold"):
        return "waiting"
    return "stopped"


def _who_ok(w, it):
    tier = w.tools.tier(it["tool"])
    return "the Eko team" if tier == "EKO_APPROVAL" else "her" if (tier == "ENTREPRENEUR_APPROVAL" or it.get("ask_first")) else ""


def actions(w, eid, you=False):
    """Every action about this person, labelled with who acted (see MODES)."""
    her = "you" if you else "her"
    out = []
    ch = w.state.get("checkins", {}).get(eid, {})
    if ch.get("status") == "done":
        how = CHANNEL_WORDS.get(ch.get("channel"), str(ch.get("channel", "")).replace("_", " ")) or "phone"
        out.append({"what": "Check-in call: asked why things changed", "mode": "worker", "detail": f"by {how}"})
    elif ch.get("status") == "no_consent":
        out.append({"what": "No contact: she has not opted in to messages", "mode": "handed",
                    "detail": "the worker asked a field agent whether she would like support"})
    if w.state.get("awaiting_clarify", {}).get(eid) or eid in w.state.get("clarified", []):
        out.append({"what": "One keypad question: which reason is closest?", "mode": "worker",
                    "detail": "it was not sure enough of the reason to choose help"})
    for it in w.state.get("items", {}).values():
        if it["eid"] != eid:
            continue
        mode = _mode(w, it)
        iv = it["iv"]
        if iv.startswith("PROPOSED"):
            what = f"Proposed by an unchecked planner: {it['tool'].replace('_', ' ')}"
        else:
            what = label(iv)
        bits = [STATUS_WORDS.get(it["status"], it["status"].replace("_", " ")).replace("her OK", f"{her} OK" if not you else "your OK").replace("she said", "you said" if you else "she said")]
        who = _who_ok(w, it)
        if mode == "approved" and who:
            bits.append(f"after {who if who != 'her' else her} said yes")
        if it["tool"] == "draft_customer_messages" and mode in ("approved", "waiting"):
            bits.append(f"the worker writes the draft; {her} send{'s' if not you else ''} it from {'your' if you else 'her'} own phone")
        how = CHANNEL_WORDS.get(it.get("channel"), str(it.get("channel") or "").replace("_", " "))
        if how and mode in ("worker", "approved"):
            bits.append("by " + how)
        if it.get("replaces"):
            bits.append(f"instead of '{short(it['replaces'])}', which {her} said no to")
        if it["phase"].startswith("adapt"):
            bits.append(f"added at the week-{it['start_week'] - 1} review")
        if it.get("retired_week"):
            bits[0] = f"stopped at the week-{it['retired_week']} review"
        out.append({"what": what, "mode": mode, "detail": "; ".join(bits), "iv": iv})
    for h in w.m.handoffs():
        if h["entity"] != eid or h["to_whom"] != "eko_team" or h["kind"] in ("approval", "field_checkin", "referral"):
            continue
        kind = {"stalled": "Plan not working and nothing else fits: asked for a field visit",
                "declined_no_alternative": "Said no and nothing else fits: asked a field agent to talk with " + her,
                "sensitive_followup": "A sensitive topic came up: asked for a private, in-person follow-up",
                "conflict": "Records disagree: asked the team to confirm before acting",
                "security_review": "Blocked a forbidden action and reported it",
                "delivery_failure": "Could not deliver a message: asked for an in-person visit",
                "guardrail": "Numbers fell after the help: asked for a review",
                "consent": None}.get(h["kind"], h["kind"].replace("_", " "))
        if kind:
            out.append({"what": kind, "mode": "handed",
                        "detail": "answered" if h["status"] == "answered" else "waiting for the Eko team"})
    return out


def decisions(w, eid):
    s = w.state
    reasons = hypotheses(w, eid)
    plan = s.get("plan", {}).get(eid)
    if eid in s.get("holdout", []):
        return {"kind": "holdout", "text": "In the holdout group, picked at random: no help for 8 weeks, so the worker can "
                "measure what the help changed. She gets the help that worked best after week 8.", "chosen": [],
                "ruled_out": []}
    if not plan:
        return {"kind": "none", "text": "No plan: " + ({"no_consent": "she has not opted in to messages.",
                "no_path": "her numbers fit none of the three paths.", "unreachable": "she could not be reached."}
                .get(s.get("checkins", {}).get(eid, {}).get("status"), "not planned yet.")), "chosen": [], "ruled_out": []}
    first = [it for it in s["items"].values() if it["eid"] == eid and it["phase"] == "initial" and it["iv"] in C.INTERVENTIONS]
    chosen = []
    for it in first:
        d = _link(it["iv"], reasons)
        mine = plan.get("why_for_them", {}).get(it["iv"])
        if mine:
            d["for_her"] = hide_numbers(mine)
        d["expected"] = ("No change in her numbers is expected from this; it stops the worker from pushing her."
                         if it["iv"] in NO_NUDGE else
                         f"Her path's target: {TARGET.get(s['segments'][eid]['primary'], '')}. The worker does not "
                         "promise a number for one person; it checks at weeks 2, 4 and 6.")
        d["iv"] = it["iv"]
        d["mode"] = _mode(w, it)
        chosen.append(d)
    ruled = [{"what": short(iv), "why": why} for iv, why in s.get("not_suited", {}).get(eid, {}).items()
             if iv in C.INTERVENTIONS]
    note = plan.get("note", "")
    text = ""
    if note == "asked entrepreneur to clarify":
        text = "Not sure enough of the reason, so it asked one keypad question before choosing."
    elif "outside their control" in note:
        text = "The main reason is outside her control, so the worker does not nudge her about it."
    elif plan.get("planned_by"):
        text = f"Chosen by {plan['planned_by']}."
    return {"kind": "plan", "text": text, "chosen": chosen, "ruled_out": ruled}


# ---------------------------------------------------------------- 4. what it checked later
def reviews(w, eid):
    s = w.state
    ms = s.get("measure", {})
    out = []
    for wk in sorted(ms.get("reviews", {}), key=int):
        r = ms["reviews"][wk].get(eid)
        if not r:
            continue
        d = r.get("decision") or ""
        sentence = r.get("sentence", "")
        if sentence.startswith(f"Week {wk}: "):
            sentence = sentence[len(f"Week {wk}: "):]
        if not sentence:
            sentence = ("On track, so the plan was kept." if not r.get("behind") else
                        "Behind once. The worker waits for a second review before changing anything, because one "
                        "slow fortnight can be chance." if "watch" in d else "")
        sentence = sentence[:1].upper() + sentence[1:]
        out.append({"week": int(wk), "on_track": not r.get("behind"), "actual": r.get("actual", ""),
                    "expected": r.get("expected", ""), "metric": r.get("metric", ""),
                    "decision": d or ("on track: no change" if not r.get("behind") else "behind once: watch"),
                    "why": hide_numbers(sentence)})
    mp = s.get("midpoint_done", {}).get(eid)
    if mp:
        why = mp.get("sentence") or ("Kept the plan, based on what was said." if not mp.get("escalated") else
                                     "Not working and nothing else fits, so it asked an Eko field agent to visit.")
        out.append({"week": C.GOAL["review_week"], "on_track": mp.get("working") is not False and not mp.get("behind_twice"),
                    "actual": "", "expected": "", "metric": "the week-4 conversation", "conversation": True,
                    "decision": "changed the plan" if mp.get("added") else "asked a person" if mp.get("escalated") else "kept the plan",
                    "why": hide_numbers((why[len("Week 4: "):] if why.startswith("Week 4: ") else why)[:1].upper()
                                       + (why[len("Week 4: "):] if why.startswith("Week 4: ") else why)[1:])})
    for d in s.get("declines", {}).get(eid, []):
        if d.get("sentence"):
            out.append({"week": d.get("week", 0), "on_track": None, "metric": "a no", "decision":
                        "chose something else" if d.get("replaced_by") else "asked a person", "actual": "", "expected": "",
                        "why": hide_numbers(d["sentence"][0].upper() + d["sentence"][1:]) + "."})
    reasons = hypotheses(w, eid)
    for a in ms.get("adaptations", []):
        if a["eid"] != eid or a.get("added") not in C.INTERVENTIONS:
            continue
        r = next((x for x in out if x["week"] == a["week"] and x["decision"] == "changed the plan"), None)
        if r is not None:
            r["added"] = _link(a["added"], reasons)
            r["added"]["mode"] = next((_mode(w, it) for it in s.get("items", {}).values()
                                       if it["eid"] == eid and it["iv"] == a["added"]), "waiting")
    for d in s.get("declines", {}).get(eid, []):
        r = next((x for x in out if x["metric"] == "a no" and d.get("sentence") and x["why"].startswith(hide_numbers(d["sentence"][:1].upper()))), None)
        if r is not None and d.get("replaced_by") in C.INTERVENTIONS and "added" not in r:
            r["added"] = _link(d["replaced_by"], reasons)
    return sorted(out, key=lambda x: x["week"])


def outcome(w, eid):
    """Her own path's result after the help (weeks 5-8), as the worker measures it. None before week 8."""
    s = w.state
    if not s.get("results"):
        return None
    seg = s["segments"][eid]["primary"]
    post = range(C.GOAL["review_week"] + 1, C.GOAL["intervention_weeks"] + 1)
    if seg == "LOSING_REPEAT":
        v = w._repeat_vs_trend(eid, post)
        return {"value": f"{v:+.1f} points", "met": v >= C.GOAL["target_repeat_lift_pp"],
                "what": "repeat-customer rate vs her own trend"}
    if seg == "STAGNANT_SALES":
        v = w._sales_change_pct(eid, post)
        return {"value": f"{v:+.1f}%", "met": v >= C.GOAL["target_sales_lift_pct"], "what": "weekly sales vs her own start"}
    if seg == "DISENGAGED":
        back = w._readopted(eid)
        return {"value": "using it again" if back else "not using it", "met": back, "what": "the service, self-reported"}
    return None


def decision_trail(w, eid, you=False):
    return {"signals": signals(w, eid), "hypotheses": hypotheses(w, eid), "decision": decisions(w, eid),
            "actions": actions(w, eid, you=you), "reviews": reviews(w, eid), "outcome": outcome(w, eid)}


# ---------------------------------------------------------------- memory, inspectable
FACT_WORDS = {"repeat_trend": "repeat-customer trend", "service_active": "still using the service",
              "business_status": "business open", "reasoned_exit": "left the service for a good reason",
              "readopted_self_report": "says she is using the service again"}


def memory_view(w, eid, max_turns=40):
    facts = []
    for r in w.m.db.execute("SELECT key, value, source, observed_on, trust, evidence, status FROM facts "
                            "WHERE entity=? ORDER BY id", (eid,)):
        k = r["key"]
        if k.startswith("comb:"):
            continue
        if k.startswith("barrier:"):
            b = k.split(":", 1)[1]
            name = "reason: " + C.BARRIERS.get(b, {}).get("label", b)
            val = f"confidence {float(json.loads(r['value'])):.2f}"
        elif k.startswith("constraint:"):
            name, val = "cannot: " + k.split(":", 1)[1].replace("_", " "), "yes"
        else:
            name = FACT_WORDS.get(k, k.replace("_", " "))
            v = json.loads(r["value"])
            val = ("yes" if v else "no") if isinstance(v, bool) else str(v)
        facts.append({"fact": name, "value": val, "source": SOURCE_WORDS.get(r["source"], r["source"].replace("_", " ")),
                      "trust": r["trust"], "evidence": hide_numbers(r["evidence"]),
                      "current": r["status"] == "active"})
    links = [{"link": {"IN_SEGMENT": "on path", "HAS_BARRIER": "has reason", "PEER_OF": "peer of"}.get(r["rel"], r["rel"].lower()),
              "to": C.PATHS.get(r["obj"], {}).get("name") or C.BARRIERS.get(r["obj"], {}).get("label") or r["obj"],
              "weight": round(r["weight"], 2)} for r in w.m.related(eid)]
    said = [{"step": t["step"].replace("_", " "), "who": t["speaker"].replace("_", " "), "text": hide_numbers(t["text"])}
            for t in w.m.turns(eid)[-max_turns:]]
    recalled = []
    for e in w.m.episodes(kind="memory_fed_to_prompt"):
        if e["entity"] == eid:
            d = json.loads(e["detail"])
            recalled.append({"for": str(d.get("task", "")).replace("_", " "), "week": d.get("week"),
                             "memory": hide_numbers(d.get("memory", ""))})
    return {"facts": facts, "links": links, "conversation": said, "recalled": recalled,
            "now": hide_numbers(w.memory_context(eid)),
            "note": "Read straight from the worker's SQLite memory. Phone, account and Aadhaar-like numbers are "
                    "removed before anything is stored; money figures are hidden here too. Sensitive topics "
                    "(who controls the money) are never stored in her words."}


# ---------------------------------------------------------------- the whole group
def group_row(w, eid):
    s = w.state
    p = s["profiles"][eid]
    seg = s["segments"][eid]["primary"]
    hold = eid in s.get("holdout", [])
    hyps = [h for h in hypotheses(w, eid) if h["used"]]
    acts = actions(w, eid)
    plan = s.get("plan", {}).get(eid) or {}
    first = [it["iv"] for it in s.get("items", {}).values() if it["eid"] == eid and it["iv"] in C.INTERVENTIONS]
    escal = any(h["entity"] == eid and h["to_whom"] == "eko_team" and h["kind"] in
                ("stalled", "declined_no_alternative", "sensitive_followup", "conflict", "delivery_failure", "guardrail")
                for h in w.m.handoffs())
    replanned = any(a["eid"] == eid for a in s.get("measure", {}).get("adaptations", []))
    if hold:
        status = "Holdout: no help until week 8"
    elif s.get("checkins", {}).get(eid, {}).get("status") == "no_consent":
        status = "Not contacted: no consent"
    elif plan.get("active") and all(iv in NO_NUDGE for iv in plan["active"]):
        status = "Reasoned exit: stopped nudging" if "reasoned_exit" in plan["active"] else "Routed to the Eko team"
    elif replanned:
        status = "Plan changed at a review"
    elif plan.get("active"):
        status = "Plan running"
    else:
        status = "No plan"
    counts = {m: sum(1 for a in acts if a["mode"] == m) for m in MODES}
    return {"id": eid, "name": p["display_name"].split(" (")[0], "business": p["business_type"],
            "path": seg, "path_name": C.PATHS.get(seg, {}).get("name", "No path"), "holdout": hold,
            "barrier": hyps[0]["label"] if hyps else "", "component": hyps[0]["component"] if hyps else "",
            "more_barriers": len(hyps) - 1 if hyps else 0,
            "help": [short(iv) for iv in dict.fromkeys(first)], "status": status, "escalated": escal,
            "replanned": replanned, "actions": counts, "outcome": outcome(w, eid)}
