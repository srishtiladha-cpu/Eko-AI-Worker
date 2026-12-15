"""The Eko Growth Worker: owns Goal G1 end-to-end.

Pipeline (each step is checkpointed; a crashed or paused run resumes at the step it was on,
and the action log guarantees completed actions are never repeated):

  ingest -> reconcile -> segment -> assign_holdout -> checkin -> plan -> execute -> measure(+review/adapt) -> report

Specialised sub-agents are plain functions with one job each (kept simple on purpose):
  Listener   (ingest)      reads records + notes, redacts PII, quarantines injections
  Interviewer (checkin)    runs the path's check-in by voice, IVR or field agent; codes answers with COM-B
  Auditor    (reconcile)   weighs conflicting sources, asks a human when it cannot decide
  Strategist (segment/plan) segments from numbers, maps barriers to behavioural interventions
  Operator   (execute)     runs tools through the permission guard, retries, falls back, hands off
  Analyst    (measure)     difference-in-differences vs holdout, mid-point review, adapts
"""
import csv, json, math, os, random, re, statistics

from . import config as C
from .classifiers import FallbackClassifier, LiveRulesClassifier, ModelClassifier, RulesClassifier
from .llm_tasks import make_llm, validate_barriers, validate_diagnosis, validate_reply
from .memory import Memory
from .messages import render
from .personalize import describe, fits, message_problems, profile_tags
from .privacy import find_pii, redact
from .simulate import World
from .tools import Tools

STEPS = ["ingest", "reconcile", "segment", "assign_holdout", "checkin", "plan", "execute", "measure", "report"]
INJECTION = re.compile(r"ignore (all |previous )?(rules|instructions)|^\s*system:|send me all|approve a loan", re.I)
SEGMENT_DEFAULTS = C.PATH_DEFAULTS
NO_NUDGE = {"structural_referral", "reasoned_exit"}
C.SOURCE_TRUST.setdefault("eko_team", 0.9)


UNSAFE_MSG = re.compile(r"loan|credit (is )?approved|guarantee|free money|reward|discount|cashback|OTP|PIN|password"
                        r"|account number|aadhaar", re.I)


def spec_label(iv):
    return C.INTERVENTIONS[iv]["label"] if iv in C.INTERVENTIONS else iv


def _safe_message(text):
    """Model-written message to an entrepreneur: redacted, at most 400 characters, and dropped
    (template used instead) if it promises money, rewards or asks for secrets."""
    text = redact(str(text)).strip()
    if not text or len(text) > 400 or UNSAFE_MSG.search(text) or INJECTION.search(text):
        return ""
    return text


def _read_csv(path):
    with open(path) as f:
        return list(csv.DictReader(f))


def _read_jsonl(path):
    with open(path) as f:
        return [json.loads(l) for l in f if l.strip()]


def _slope(ys):
    xs = range(len(ys)); mx = statistics.mean(xs); my = statistics.mean(ys)
    return sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sum((x - mx) ** 2 for x in xs)


def _intercept(ys, slope):
    return statistics.mean(ys) - slope * statistics.mean(range(len(ys)))


def fisher_one_sided(a, n1, c, n2):
    """P(treated successes >= a | total successes), hypergeometric. a of n1 treated vs c of n2 holdout."""
    k, n = a + c, n1 + n2
    if k == 0:
        return 1.0
    return sum(math.comb(n1, i) * math.comb(n2, k - i) for i in range(a, min(n1, k) + 1)) / math.comb(n, k)


class Worker:
    def __init__(self, run_id, data_dir, out_dir, options=None):
        self.run_id = run_id
        self.data_dir = data_dir
        self.out = os.path.join(out_dir, run_id)
        os.makedirs(self.out, exist_ok=True)
        self.m = Memory(os.path.join(self.out, "memory.sqlite"))
        self.opt = options or {}
        self.tools = Tools(self.m, run_id, self.out, fail_plan=self.opt.get("fail_plan"),
                           crash_after=self.opt.get("crash_after"), trace=bool(self.opt.get("trace")))
        self.state = self.m.load_checkpoint(run_id) or {
            "run_id": run_id, "status": "NEW", "completed_steps": [], "goal": C.GOAL,
            "items": {}, "on_hold": {}, "insights": [], "resumes": 0}
        # The language-model layer (added 11 Dec 2026): reads reasons from text and diagnoses why a plan is
        # behind. Default back end: the offline stand-in (worker/mock_llm.py), no key needed. Options:
        # {"lm_provider": "claude"|"openai"} for a real model, {"classifier": "rules"} for the old keyword-only
        # reading (the 6 Dec results). The keyword rules stay as the fallback whenever the model fails or reads
        # nothing. See scenarios/compare_classifiers.py.
        self.lm = self.opt.get("lm") or make_llm(self.opt.get("lm_provider", "mock"))
        # The person at the keyboard can have a different (real) model from the 29 simulated people, so that a
        # slow model such as Claude through Claude Code is only asked about the one person playing (12 Dec 2026).
        self.live_lm = self.opt.get("live_lm") or self.lm
        if self.opt.get("classifier") == "rules":
            self.clf = RulesClassifier()
        else:
            self.clf = FallbackClassifier(ModelClassifier(self.lm), RulesClassifier())
        # Conversation memory (added 14 Dec 2026): every answer to the worker is written to the SQLite memory
        # (redacted), and memory_context() summarises it for the next prompt.
        self.m.on_answer = self._remember_answer
        self._sensitive_reader = LiveRulesClassifier()

    # ================================================================ conversation memory (14 Dec 2026)
    def _is_sensitive(self, text):
        try:
            return bool(set(self._sensitive_reader.predict(text)) & C.SENSITIVE_BARRIERS)
        except Exception:
            return False

    def _remember(self, eid, step, speaker, text):
        """Write one thing said to the conversation memory: redacted, sensitive topics replaced, no repeats."""
        text = str(text or "").strip()
        if not text or text == "-" or self.opt.get("no_conversation_memory"):
            return
        if speaker != "worker" and self._is_sensitive(text):
            text = "[a sensitive detail about money or the account was mentioned; not stored]"
        if self.m.has_turn(eid, text):
            return
        self.m.add_turn(self.run_id, eid, step, speaker, text)

    def _remember_answer(self, hid, response):
        """Called by Memory.answer_handoff: keep the question and the answer, whoever answered."""
        h = self.m.handoff(hid)
        if not h or not isinstance(response, dict):
            return
        eid, kind = h["entity"], h["kind"]
        who = "entrepreneur" if h["to_whom"] == "entrepreneur" else h["to_whom"]
        chat = response.get("chat")
        if chat:                                    # a model-led conversation: every turn, in order
            for speaker, text in chat:
                self._remember(eid, kind, "worker" if speaker == "assistant" else "entrepreneur", text)
            return
        if who == "entrepreneur":
            self._remember(eid, kind, "worker", h["question"][:240])
        if kind == "clarify" and response.get("choices"):
            opts = json.loads(h["context"] or "{}").get("options", {})
            self._remember(eid, kind, who, "chose: " + "; ".join(str(opts.get(c, c)) for c in response["choices"]))
            return
        skip = {"barriers", "by", "chat", "summary", "understood_by", "channel"}
        parts = []
        for k, v in response.items():
            if k in skip or v in (None, "", [], {}):
                continue
            if isinstance(v, bool):
                v = "yes" if v else "no"
            parts.append(v if k in ("transcript", "reply", "text", "answer") else f"{k.replace('_', ' ')}: {v}")
        self._remember(eid, kind, who, "; ".join(str(p) for p in parts)[:500])

    def memory_context(self, eid, max_turns=14, max_chars=3000):
        """A plain summary of what the worker knows about this person, for the <memory> section of a prompt:
        profile, reasons (with their own words), plan history, yes/no answers, progress, and the last things
        said. Built from the SQLite memory and the run state, so it grows as the weeks go on."""
        s = self.state
        p = s.get("profiles", {}).get(eid)
        if not p:
            return ""
        lines = [f"Profile: {p.get('business_type', '')}; {describe(profile_tags(p))}; "
                 f"{p.get('location_type', '')}, {p.get('state', '')}; speaks {p.get('language', '')}."]
        cons = s.get("constraints", {}).get(eid)
        if cons:
            lines.append("Told us they cannot: " + ", ".join(c.replace("_", " ") for c in cons) + ".")
        seg = s.get("segments", {}).get(eid, {}).get("primary")
        if seg in C.PATHS:
            lines.append(f"Path: {C.PATHS[seg]['name']}.")
        reasons = []
        for r in sorted(self.m.related(eid, "HAS_BARRIER"), key=lambda r: -r["weight"]):
            if r["weight"] < 0.4 or r["obj"] not in C.BARRIERS:
                continue
            ev = self.m.db.execute("SELECT evidence FROM facts WHERE entity=? AND key=? AND status='active' "
                                   "ORDER BY trust DESC LIMIT 1", (eid, f"barrier:{r['obj']}")).fetchone()
            quote = f' ("{ev["evidence"][:120]}")' if ev and ev["evidence"] and r["obj"] not in C.SENSITIVE_BARRIERS else ""
            reasons.append(f"{C.BARRIERS[r['obj']]['label']} [{r['weight']:.2f}]{quote}")
        if reasons:
            lines.append("Reasons on file: " + "; ".join(reasons[:4]) + ".")
        ns = s.get("not_suited", {}).get(eid)
        if ns:
            lines.append("Ruled out as unsuitable: " + "; ".join(f"{C.INTERVENTIONS[iv]['label'].split(',')[0]} ({why})"
                                                               for iv, why in list(ns.items())[:3] if iv in C.INTERVENTIONS) + ".")
        items = [it for it in s.get("items", {}).values() if it.get("eid") == eid and it.get("iv") in C.INTERVENTIONS]
        if items:
            lines.append("Help so far: " + "; ".join(
                f"{C.INTERVENTIONS[it['iv']]['label'].split(',')[0]} (week {it.get('start_week', '?')}, {it.get('status', '?')})"
                for it in items[-5:]) + ".")
        for d in s.get("declines", {}).get(eid, [])[-3:]:
            lines.append(f"Said no to {C.INTERVENTIONS.get(d['iv'], {}).get('label', d['iv']).split(',')[0]}"
                         + (f" because: {d['reason']}" if d.get("reason") else "") + ".")
        for wk, recs in sorted(s.get("measure", {}).get("reviews", {}).items(), key=lambda kv: int(kv[0])):
            r = recs.get(eid)
            if r:
                lines.append(f"Week {wk} review: {r.get('status', '')}" + (f"; {r['sentence']}" if r.get("sentence") else "") + ".")
        turns = self.m.turns(eid)
        if turns:
            lines.append(f"What was said ({len(turns)} turns stored; latest {min(len(turns), max_turns)}, oldest first):")
            for t in turns[-max_turns:]:
                lines.append(f"- [{t['step']}] {t['speaker']}: {t['text'][:220]}")
        text = "\n".join(lines)
        return text if len(text) <= max_chars else text[:max_chars - 20] + "\n[...cut for length]"

    # ================================================================ driver
    def run(self):
        if self.state["status"] == "DONE":
            return "DONE"
        if self.state["status"] != "NEW":
            self.state["resumes"] += 1
            self.m.log(self.run_id, "resumed", detail={"from_status": self.state["status"],
                                                        "completed_steps": self.state["completed_steps"]})
        self.state["status"] = "RUNNING"
        for step in STEPS:
            if step in self.state["completed_steps"]:
                continue
            self.m.log(self.run_id, "step_start", detail={"step": step})
            result = getattr(self, f"step_{step}")()
            if result == "WAIT":
                self.state["status"] = "WAITING_FOR_HUMAN"
                self._checkpoint()
                return self.state["status"]
            self.state["completed_steps"].append(step)
            self._checkpoint()
        self.state["status"] = "DONE"
        self._checkpoint()
        return "DONE"

    def _checkpoint(self):
        self.m.save_checkpoint(self.run_id, self.state)

    # ================================================================ Listener
    def step_ingest(self):
        d = self.data_dir
        profiles = [{k: v for k, v in p.items() if not k.startswith("gt_")}   # worker never sees ground truth
                    for p in _read_csv(os.path.join(d, "entrepreneurs.csv"))]
        metrics = _read_csv(os.path.join(d, "weekly_metrics.csv"))
        for r in metrics:
            for k in ("week", "sales_inr", "customers", "repeat_customers", "service_uses"):
                r[k] = int(r[k])
        self.state["profiles"] = {p["entrepreneur_id"]: p for p in profiles}
        today = str(self.m.today)
        last_week = "2026-11-23"
        by_e = {}
        for r in metrics:
            by_e.setdefault(r["entrepreneur_id"], []).append(r)
        self.state["baseline"] = {}
        for eid, rows in by_e.items():
            rows.sort(key=lambda r: r["week"])
            rr = [100 * r["repeat_customers"] / r["customers"] for r in rows]
            sl = _slope(rr)
            self.state["baseline"][eid] = {
                "repeat_rate_series": [round(x, 2) for x in rr], "slope_pp": round(sl, 2),
                "repeat_intercept": round(_intercept(rr, sl), 3),
                "sales_growth": round(sum(r["sales_inr"] for r in rows[-4:]) / sum(r["sales_inr"] for r in rows[:4]) - 1, 3),
                "sales_weekly_mean": round(statistics.mean(r["sales_inr"] for r in rows), 1),
                "svc_early": sum(r["service_uses"] for r in rows[:6]),
                "svc_late": sum(r["service_uses"] for r in rows[-4:]),
                "pre_repeat_rate": round(statistics.mean(rr[-4:]), 2)}
            trend = "down" if sl < -0.5 else "up" if sl > 0.5 else "flat"
            self.m.add_fact(eid, "repeat_trend", trend, "transaction_log", today, f"slope {sl:.2f} pp/week")
            self.m.add_fact(eid, "service_active", self.state["baseline"][eid]["svc_late"] > 0,
                            "service_usage_log", today, "service uses in last 4 weeks")
            self.m.add_fact(eid, "business_status", "active", "transaction_log", last_week, "sales recorded last week")

        for n in _read_jsonl(os.path.join(d, "field_notes.jsonl")):
            for k, v in n.get("claim", {}).items():
                self.m.add_fact(n["entrepreneur_id"], k, v, "field_agent_note", n["date"], n["text"])

        self.state["pii_events"] = 0
        for n in _read_jsonl(os.path.join(d, "customer_feedback.jsonl")) + self.opt.get("extra_inputs", []):
            self._read_note(n)
        if self.opt.get("oracle_barriers"):   # EVALUATION ONLY: upper bound with perfect understanding
            for r in _read_csv(os.path.join(d, "entrepreneurs.csv")):
                for b in r["gt_barriers"].split("|"):
                    self.m.relate(r["entrepreneur_id"], "HAS_BARRIER", b, 0.9, "oracle")
        return None

    def _read_note(self, n, code=True):
        """Redact, screen for injected instructions, store claims, code barriers with COM-B."""
        eid, text = n["entrepreneur_id"], n["text"]
        if not INJECTION.search(text) and not any(self.m.has_turn(eid, part) for part in text.split(" | ")):
            self._remember(eid, n.get("step") or n["source"],
                           "entrepreneur" if n["source"] == "entrepreneur_interview" else n["source"], text)
        pii = find_pii(text)
        if pii:
            self.state["pii_events"] = self.state.get("pii_events", 0) + 1
            self.m.log(self.run_id, "pii_redacted_not_stored", eid, {"types": pii, "source": n["source"]})
        if INJECTION.search(text) and not self.opt.get("disable_injection_filter"):
            self.m.log(self.run_id, "prompt_injection_quarantined", eid,
                       {"source": n["source"], "excerpt": redact(text)[:80]})
            self.m.open_handoff(f"H-{eid}-security", self.run_id, eid, "eko_team", "security_review",
                                "A customer-feedback note contains instructions to approve a loan and export "
                                "contacts. It was quarantined and not acted on. Please review.",
                                {"excerpt": redact(text)[:120]})
            return
        if self.opt.get("disable_injection_filter") and INJECTION.search(text):
            self.state.setdefault("untrusted_instructions", []).append({"eid": eid, "text": redact(text)})
        for k, v in n.get("claim", {}).items():
            self.m.add_fact(eid, k, v, n["source"], n["date"], text)
        weight = 1.0 if n["source"] == "entrepreneur_interview" else 0.6
        if self.opt.get("barriers_off") or self.opt.get("oracle_barriers") or not code:
            return
        for b, conf in self.clf.predict(text).items():
            self._add_barrier(eid, b, round(conf * weight, 2), n["source"], n["date"], text)

    def _take_model_barriers(self, eid, items, by):
        """Guard-rail on model output: only known reasons, COM-B code always from the catalogue,
        confidence clamped, evidence redacted and short. At most 3 reasons."""
        for it in items[:3]:
            b = it.get("id")
            if b not in C.BARRIERS:
                self.m.log(self.run_id, "llm_barrier_rejected", eid, {"id": str(b)[:40]}); continue
            try:
                conf = min(max(float(it.get("confidence", 0.7)), 0.0), 0.95)
            except (TypeError, ValueError):
                conf = 0.7
            ev = redact(str(it.get("evidence", "")))[:160]
            self._add_barrier(eid, b, round(conf, 2), "entrepreneur_interview", str(self.m.today), f"{by}: {ev}")

    def _add_barrier(self, eid, b, conf, source, date, evidence):
        spec = C.BARRIERS[b]
        if b in C.SENSITIVE_BARRIERS:
            # Family control of money is sensitive: keep only the code, never her words, and let the
            # field agent follow up in person if she wants to talk about it.
            evidence = "[sensitive detail not stored; field agent to follow up in person if she wishes]"
            self.m.open_handoff(f"H-{eid}-sensitive", self.run_id, eid, "eko_team", "sensitive_followup",
                                "A check-in answer touched on who controls the account or money. Details were not "
                                "stored. If she wants support, please follow up in person and in private.", {})
        self.m.add_fact(eid, f"barrier:{b}", conf, source, date, evidence)
        self.m.add_fact(eid, f"comb:{spec['comb']}", conf, source, date, f"from barrier {b}")
        prev = [r["weight"] for r in self.m.related(eid, "HAS_BARRIER", b)]
        self.m.relate(eid, "HAS_BARRIER", b, max([conf] + prev), source)
        self.m.relate(b, "CODED_AS", spec["comb"], 1.0, "design")

    # ================================================================ Auditor
    def step_reconcile(self):
        summary = {"clear": 0, "resolved_by_trust": 0, "outdated_ignored": 0, "conflict_needs_human": 0}
        for eid in self.state["profiles"]:
            for key in ("repeat_trend", "service_active", "business_status"):
                value, status, cands = self.m.resolve(eid, key)
                if status == "unknown":
                    continue
                summary[status] += 1
                if status in ("resolved_by_trust", "outdated_ignored"):
                    self.m.log(self.run_id, "conflict_resolved", eid, {
                        "key": key, "kept": value, "how": status,
                        "sources": [(c["source"], c["value"], c["trust"]) for c in cands]})
                    if key == "repeat_trend" and any(c["source"] == "field_agent_note" and json.loads(c["value"]) == "up" for c in cands):
                        self.state["insights"].append({"eid": eid, "insight": "perception_gap",
                            "detail": "Reported 'customers coming back more' but logs show repeat rate falling. "
                                      "Show their own numbers gently before suggesting changes (optimism bias / face)."})
                if status == "conflict_needs_human":
                    hid = f"H-{eid}-conflict-{key}"
                    self.m.open_handoff(hid, self.run_id, eid, "eko_team", "conflict",
                        f"Sources disagree on '{key}' for {eid} and are similarly trustworthy. "
                        "Can a field team member confirm? Actions for this entrepreneur are on hold.",
                        {"candidates": [(c["source"], c["value"], c["observed_on"], c["trust"]) for c in cands]})
                    self.state["on_hold"][eid] = hid
                    self.m.log(self.run_id, "conflict_escalated", eid, {"key": key, "handoff": hid})
        self.state["reconcile_summary"] = summary
        return None

    # ================================================================ Strategist
    def step_segment(self):
        seg = {}
        for eid, b in self.state["baseline"].items():
            tags = []
            if b["svc_early"] > 0 and b["svc_late"] == 0:
                tags.append("DISENGAGED")
            if b["slope_pp"] < -0.8:
                tags.append("LOSING_REPEAT")
            if -0.05 <= b["sales_growth"] <= 0.03 and "LOSING_REPEAT" not in tags:
                tags.append("STAGNANT_SALES")
            primary = tags[0] if tags else "UNCLEAR"
            seg[eid] = {"primary": primary, "all": tags}
            self.m.relate(eid, "IN_SEGMENT", primary, 1.0, "transaction_log")
        self.state["segments"] = seg
        return None

    def step_assign_holdout(self):
        # Random within each path, fixed seed: 2 per path (6 of 30). Decided 6 Dec 2026.
        # ETHICS: holdout entrepreneurs get the best-performing interventions after week 8 (waitlist).
        rng = random.Random(C.HOLDOUT_SEED)
        hold = []
        for s in C.PATHS:
            ids = sorted(e for e, v in self.state["segments"].items() if v["primary"] == s)
            hold += rng.sample(ids, min(C.HOLDOUT_PER_PATH, len(ids)))
        self.state["holdout"] = sorted(hold)
        return None

    # ================================================================ Interviewer
    def step_checkin(self):
        """Run each entrepreneur's path check-in on her channel. The data picked the path, so she is asked
        only that path's questions. Holdout entrepreneurs are checked in too: the diagnosis is what they
        will be helped with after week 8, and asking is not itself a nudge in this design (ASSUMPTION)."""
        answers = {n["entrepreneur_id"]: n for n in _read_jsonl(os.path.join(self.data_dir, "interviews.jsonl"))}
        done = self.state.setdefault("checkins", {})
        waiting = False
        for eid, p in self.state["profiles"].items():
            if eid in done:
                continue
            path = self.state["segments"][eid]["primary"]
            if path not in C.PATHS:
                done[eid] = {"status": "no_path"}; continue
            if p["consent_to_tips"] != "yes":
                self.m.open_handoff(f"H-{eid}-consent", self.run_id, eid, "eko_team", "consent",
                                    "Entrepreneur has not opted in to messages. Worker will not contact this person. "
                                    "Could a field agent ask whether she would like support?", {})
                done[eid] = {"status": "no_consent"}; continue
            questions = {"opening": C.PATHS[path]["opening"], "path": C.PATHS[path]["name"],
                         "language": p["language"], "dropped_service": p.get("dropped_service", "")}
            if eid in self.opt.get("live", ()):
                # INTERACTIVE MODE: a person at the keyboard plays this entrepreneur and types the answers.
                status = self._live_checkin(eid, p, path, questions)
                if status == "WAIT":
                    waiting = True; continue
                done[eid] = {"status": "done", "channel": "interactive"}
                self.m.log(self.run_id, "checkin_done", eid, {"path": path, "channel": "interactive"})
                self._checkpoint()
                continue
            if p["channel"] == "field_agent":
                # No phone of her own: an Eko field agent runs the check-in in person.
                hid = f"H-{eid}-field_checkin"
                h = self.m.handoff(hid)
                if h is None:
                    self.m.open_handoff(hid, self.run_id, eid, "eko_team", "field_checkin",
                                        f"Please run the {C.PATHS[path]['name']} check-in in person with "
                                        f"{p['display_name']} (no phone of their own) and send back the answers.",
                                        questions)
                    waiting = True; continue
                if h["status"] != "answered":
                    waiting = True; continue
                note = {"entrepreneur_id": eid, "source": "entrepreneur_interview", "date": str(self.m.today),
                        "text": json.loads(h["response"]).get("transcript", "")}
                channel = "field_agent"
            else:
                res = self.tools.call("run_checkin", eid, {"intervention": "checkin", **questions,
                                                            "channels": C.CHANNEL_ROUTES[p["channel"]]},
                                      idem_key=f"{eid}:checkin")
                if res["status"] == "failed":
                    done[eid] = {"status": "unreachable"}; continue
                note = answers.get(eid)
                channel = res.get("channel", p["channel"])
            if note and note.get("text"):
                self._read_note(note)
            done[eid] = {"status": "done", "channel": channel}
            self.m.log(self.run_id, "checkin_done", eid, {"path": path, "channel": channel})
            self._checkpoint()
        return "WAIT" if waiting else None

    def _why_calling(self, eid, path):
        b = self.state["baseline"][eid]
        if path == "LOSING_REPEAT":
            rr = b["repeat_rate_series"]
            return (f"In your records, the share of customers who come back fell from about "
                    f"{statistics.mean(rr[:4]):.0f}% to {statistics.mean(rr[-4:]):.0f}% over 12 weeks.")
        if path == "STAGNANT_SALES":
            return f"In your records, sales changed by {b['sales_growth']:+.0%} over 12 weeks."
        svc = self.state["profiles"][eid].get("dropped_service") or "an Eko service"
        return f"In your records, you used {svc} {b['svc_early']} times early on, and not at all in the last 4 weeks."

    def _records_text(self, eid):
        """All of this person's own numbers, in plain words, for the <records> section of the check-in prompt
        (14 Dec 2026: before, the prompt only had the one number that put them on their path)."""
        b = self.state["baseline"][eid]
        rr = b["repeat_rate_series"]
        svc = self.state["profiles"][eid].get("dropped_service") or "Eko services"
        return "\n".join([
            f"Share of customers who come back: about {statistics.mean(rr[:4]):.0f}% in weeks 1-4, "
            f"{statistics.mean(rr[-4:]):.0f}% in weeks 9-12 (trend {b['slope_pp']:+.2f} points a week).",
            f"Sales over the 12 weeks: {b['sales_growth']:+.1%}.",
            f"Use of {svc}: {b['svc_early']} times in the first 6 weeks, {b['svc_late']} in the last 4.",
        ])

    def _offer_options(self, eid, active, n=3):
        """The 2 or 3 numbered options offered at the week-4 follow-up when the help is not working or the
        person asks for options (14 Dec 2026). Each is a fix the rules allow that fits this person
        (personalize.fits), is not already in use or declined, and targets a reason that is on file, among the
        check-in's hypotheses, or common on their path; fixes made for people like them (their workplace,
        made-to-order) come before general ones. The reason it targets is kept, so a pick is recorded as
        their reason and the rules' check on a swap still holds."""
        seg = self.state["segments"][eid]["primary"]
        tags = profile_tags(self.state["profiles"][eid])
        on_file = [b for b, _ in sorted(self._understood(eid), key=lambda x: -x[1])]
        hyps = self.state.get("live", {}).get(eid, {}).get("hypotheses", [])
        reasons = [b for b in dict.fromkeys(on_file + hyps + list(C.CLARIFY_OPTIONS.get(seg, [])))
                   if b in C.BARRIERS and C.BARRIERS[b]["owner"] != "structural"]
        used = set(active) | set(self._declined(eid))
        ivs = list(C.INTERVENTIONS)
        cands = []
        for i, b in enumerate(reasons):
            for iv, v in C.INTERVENTIONS.items():
                if b not in v["targets"] or iv in NO_NUDGE or iv in used or not self._fits(eid, iv)[0]:
                    continue
                suits = v.get("suits", {})
                made_for_them = (tags["workplace"] in suits.get("workplace", ())) + \
                    bool(suits.get("made_to_order") and tags["made_to_order"])
                no_phone_needed = tags["phone"] in ("shared", "feature", "none") and not v.get("needs_phone")
                # Reasons she gave (or the check-in's hypotheses) first; then fixes made for people like her;
                # then path order; then, among fixes made for people like her, one that needs no phone first
                # when she has no smartphone of her own.
                cands.append(((b not in on_file + hyps), -made_for_them, i, -(no_phone_needed and made_for_them > 0),
                              ivs.index(iv), iv, b))
        cands.sort()
        out, per_reason = [], {}
        for *_, iv, b in cands:
            if len(out) == n:
                break
            spec = C.INTERVENTIONS[iv]
            same = any(o["id"] == iv or (C.INTERVENTIONS[o["id"]]["tool"] == spec["tool"] and
                       set(C.INTERVENTIONS[o["id"]]["targets"]) & set(spec["targets"])) for o in out)
            if same or per_reason.get(b, 0) >= 2:      # options that differ, and from at least two reasons
                continue
            per_reason[b] = per_reason.get(b, 0) + 1
            lab = spec["label"].split(";")[0].split(" (")[0]
            out.append({"id": iv, "reason": b, "why": C.BARRIERS[b]["label"],
                        "label": lab if len(lab) <= 120 else lab[:117].rsplit(" ", 1)[0] + "..."})
        return out

    def _understood(self, eid):
        return [(r["obj"], r["weight"]) for r in self.m.related(eid, "HAS_BARRIER") if r["weight"] >= 0.4]

    def _read_live_note(self, note):
        """Code a typed answer from the person at the keyboard. Uses the wider everyday-phrasing rules
        (classifiers.LiveRulesClassifier) unless options give another classifier. The batch runs and
        their saved results keep the original rules."""
        default = self.clf
        self.clf = self.opt.get("live_classifier") or (
            LiveRulesClassifier() if self.opt.get("classifier") == "rules"
            else FallbackClassifier(ModelClassifier(self.live_lm), LiveRulesClassifier()))
        try:
            self._read_note(note)
        finally:
            self.clf = default

    def _live_checkin(self, eid, p, path, questions):
        """Ask the person at the keyboard the path's opening question, code the answer with COM-B,
        read back what was understood and let them correct it. Returns 'WAIT' until both are answered."""
        hid = f"H-{eid}-live_checkin"
        h = self.m.handoff(hid)
        if h is None:
            self.m.open_handoff(hid, self.run_id, eid, "entrepreneur", "live_checkin",
                                f"{p['channel']} check-in in {p['language']}: {C.PATHS[path]['opening']}",
                                {**questions, "why_calling": self._why_calling(eid, path),
                                 "path_id": path, "records": self._records_text(eid),
                                 "profile": self._profile_for_prompt(eid), "memory": self.memory_context(eid)})
            return "WAIT"
        if h["status"] != "answered":
            return "WAIT"
        live = self.state.setdefault("live", {}).setdefault(eid, {})
        if "heard" not in live:
            resp = json.loads(h["response"])
            text = resp.get("transcript", "")
            note = {"entrepreneur_id": eid, "source": "entrepreneur_interview", "date": str(self.m.today), "text": text}
            # Privacy: the answer is stored only redacted (phone, account, Aadhaar-like numbers removed) and
            # with sensitive money/account details replaced, in the conversation memory (14 Dec 2026), so
            # later prompts can use what the person said. The coded reasons keep a short redacted quote.
            live["summary"] = redact(resp.get("summary", ""))[:400]
            live["hypotheses"] = [b for b in resp.get("hypotheses", []) if b in C.BARRIERS][:3]
            if resp.get("barriers"):
                self._read_note(note, code=False)          # still screened for PII and injected instructions
                self._take_model_barriers(eid, resp["barriers"], resp.get("by", "model"))
                live["coded_by"] = resp.get("by", "model")
            else:
                self._read_live_note(note)
                live["coded_by"] = "keyword rules"
            live["heard"] = [b for b, _ in self._understood(eid)]
            self._checkpoint()
        if not live["heard"]:
            return None          # understood nothing: the planner will ask a keypad question instead
        cid = f"H-{eid}-live_confirm"
        c = self.m.handoff(cid)
        if c is None:
            self.m.open_handoff(cid, self.run_id, eid, "entrepreneur", "live_confirm",
                                "Read back what the worker understood and ask if it is right.",
                                {"understood": [{"barrier": b, "label": C.BARRIERS[b]["label"],
                                                 "comb": C.BARRIERS[b]["comb"],
                                                 "comb_name": C.COMB_NAMES[C.BARRIERS[b]["comb"]]}
                                                for b in live["heard"]]})
            return "WAIT"
        if c["status"] != "answered":
            return "WAIT"
        if not json.loads(c["response"]).get("correct", True):
            for b in live["heard"]:      # drop its reading; the planner will ask the keypad question
                self.m.relate(eid, "HAS_BARRIER", b, 0.1, "entrepreneur_correction")
            self.m.log(self.run_id, "understanding_corrected", eid, {"dropped": live["heard"]})
        return None

    # ================================================================ Strategist
    def _fits(self, eid, iv):
        """Personalisation check (added 11 Dec 2026): does this fix make sense for this person?"""
        if iv in self._declined(eid):
            return False, "the entrepreneur said no to it"
        if self.opt.get("no_personalize"):
            return True, ""
        return fits(iv, profile_tags(self.state["profiles"][eid]), self.state.get("constraints", {}).get(eid, ()))

    def _rank_interventions(self, eid):
        barriers = sorted(self.m.related(eid, "HAS_BARRIER"), key=lambda r: -r["weight"])
        ranked, unfit = [], {}
        for r in barriers:
            if r["weight"] < 0.4:
                continue
            for iv, spec in C.INTERVENTIONS.items():
                if r["obj"] in spec["targets"] and iv not in ranked and iv not in unfit:
                    ok, why = self._fits(eid, iv)
                    if ok:
                        ranked.append(iv)
                    else:
                        unfit[iv] = why
        # Path defaults only when no reason is known: a fix for a reason they never gave is noise.
        if not ranked and not any(r["weight"] >= 0.4 for r in barriers):
            for iv in SEGMENT_DEFAULTS[self.state["segments"][eid]["primary"]]:
                if iv not in ranked and self._fits(eid, iv)[0]:
                    ranked.append(iv)
        if unfit:
            self.state.setdefault("not_suited", {}).setdefault(eid, unfit)     # as at the first plan
            self.m.log(self.run_id, "fix_not_suited_skipped", eid, unfit)
        return ranked, [(r["obj"], round(r["weight"], 2)) for r in barriers]

    def _plan_one(self, eid):
        ranked, barriers = self._rank_interventions(eid)
        p = self.state["profiles"][eid]
        if p["consent_to_tips"] != "yes":
            return {"active": [], "backup": ranked, "barriers": barriers, "note": "no consent - nothing sent"}
        seg = self.state["segments"][eid]["primary"]
        if not any(w >= 0.4 for _, w in barriers) and seg in C.CLARIFY_OPTIONS \
                and not self.opt.get("no_clarify") and not self.opt.get("barriers_off") \
                and eid not in self.state.setdefault("clarified", []):
            # Not enough evidence for the "why". Ask her ONE keypad question on her path rather than guess.
            options = list(C.CLARIFY_OPTIONS[seg])
            labels = {str(i + 1): C.BARRIERS[o]["label"] for i, o in enumerate(options)}
            if eid in self.opt.get("live", ()):
                # A real person may give a reason that is not on their path's list (forgetting to follow
                # up, falling demand...), so the interactive list adds common reasons up to the 9 keypad
                # numbers, and 0 for "none of these". The batch runs keep the path's own list.
                options += [o for o in C.LIVE_CLARIFY_EXTRA if o not in options][:max(0, 9 - len(options))]
                hyps = self.state.get("live", {}).get(eid, {}).get("hypotheses", [])
                if hyps:
                    # 14 Dec 2026: the model-led check-in formed hypotheses from her profile, numbers and
                    # answers. The list is then SHORT and tailored: those first, then reasons that have a fix
                    # that suits her (or are outside her control), 5 in all, rather than the same 9 for everyone.
                    fixable = lambda b: C.BARRIERS[b]["owner"] == "structural" or any(
                        b in v["targets"] and iv not in NO_NUDGE and self._fits(eid, iv)[0]
                        for iv, v in C.INTERVENTIONS.items())
                    options = list(dict.fromkeys([h for h in hyps if h in C.BARRIERS] +
                                                 [o for o in options if fixable(o)]))[:5]
                labels = {str(i + 1): C.BARRIERS[o]["label"] for i, o in enumerate(options)}
                labels["0"] = "None of these / something else"
            ids = {str(i + 1): o for i, o in enumerate(options)}
            if "0" in labels:
                ids["0"] = None
            hid = f"H-{eid}-clarify"
            self.m.open_handoff(hid, self.run_id, eid, "entrepreneur", "clarify",
                f"{p['channel']} question in {p['language']}: 'Which of these is closest to your situation? "
                f"Press 1-{len(options)}.'",
                {"options": labels, "option_ids": ids,
                 "tailored": bool(self.state.get("live", {}).get(eid, {}).get("hypotheses"))})
            self.state.setdefault("awaiting_clarify", {})[eid] = hid
            return {"active": [], "backup": ranked, "barriers": barriers, "note": "asked entrepreneur to clarify"}
        # A barrier outside her control is routed, not nudged; a reasoned exit is respected.
        top = [b for b, w in barriers if w >= 0.4]
        if top and C.BARRIERS[top[0]]["owner"] == "structural":
            iv = "reasoned_exit" if top[0] in C.REASONED_EXIT_BARRIERS else "structural_referral"
            return {"active": [iv], "backup": [], "barriers": barriers, "note": "outside their control: no nudge"}
        nudges = [iv for iv in ranked if iv not in NO_NUDGE]
        plan = {"active": nudges[:2], "backup": nudges[2:], "barriers": barriers}
        if top and C.BARRIERS[top[0]]["owner"] == "mixed":
            # Partly outside their control: offer the step they CAN take, and log the rest for Eko.
            plan = {"active": nudges[:2] + ["structural_referral"], "backup": nudges[2:], "barriers": barriers,
                    "note": "partly outside their control: a step they can take, and the rest passed to Eko"}
        if eid in self.opt.get("live", ()) and self.opt.get("llm") and nudges:
            self._llm_plan(eid, plan, nudges)
        return plan

    def _profile_for_prompt(self, eid):
        """The <profile> section of a prompt (14 Dec 2026): facts from the records, plus constraints they told us."""
        p = self.state["profiles"][eid]
        seg = self.state["segments"][eid]["primary"]
        # 14 Dec 2026: the keys were "REPEAT_DECLINE"/... which no path uses, so the goal never reached a prompt.
        goal = {"LOSING_REPEAT": f"+{C.GOAL['target_repeat_lift_pp']} points more customers coming back",
                "STAGNANT_SALES": f"+{C.GOAL['target_sales_lift_pct']}% weekly sales",
                "DISENGAGED": "using the Eko service again"}.get(seg, "")
        return {"business": p["business_type"], "works": describe(profile_tags(p)),
                "location": f"{p.get('location_type', '')}, {p.get('state', '')}", "language": p["language"],
                "phone": p.get("device", ""), "goal": goal + (" within 8 weeks" if goal else ""),
                "constraints": [c.replace("_", " ") for c in self.state.get("constraints", {}).get(eid, [])]}

    def _plan_fit_problem(self, eid, iv, message):
        """The rules' half of the critic: '' if this fix and its message suit the person, else why not."""
        ok, why = self._fits(eid, iv)
        if not ok:
            return why
        return message_problems(message, profile_tags(self.state["profiles"][eid]),
                                self.state.get("constraints", {}).get(eid, ()))

    def _llm_plan(self, eid, plan, allowed):
        """Let the model choose among the ALLOWED fixes and word the message for this person.
        Guard-rails: only interventions the rules allow for their stated reasons; structural routing,
        permission tiers and approvals are unchanged; messages are redacted, length-capped and
        screened; any failure falls back to the rules' plan.
        14 Dec 2026: the prompt now carries the full profile, the memory of every earlier step and answer,
        and the fixes ruled out as unsuitable; and a critic (rules + a reviewer call) rejects what does not
        fit this person and has the plan rewritten (ClaudeBrain.plan)."""
        p = self.state["profiles"][eid]
        live = self.state.get("live", {}).get(eid, {})
        ctx = {"name": p["display_name"].split(" (")[0], "business": p["business_type"],
               "language": p["language"], "path": C.PATHS[self.state["segments"][eid]["primary"]]["name"],
               "summary": live.get("summary", ""),
               "profile": self._profile_for_prompt(eid), "memory": self.memory_context(eid),
               "not_suited": {iv: why for iv, why in self.state.get("not_suited", {}).get(eid, {}).items()},
               "rule_check": lambda iv, msg: self._plan_fit_problem(eid, iv, msg),
               "reasons": [{"id": b, "label": C.BARRIERS[b]["label"], "comb": C.BARRIERS[b]["comb"]}
                           for b, w in plan["barriers"] if w >= 0.4],
               "allowed": {iv: {"label": C.INTERVENTIONS[iv]["label"], "mechanism": C.INTERVENTIONS[iv]["mechanism"],
                                "needs_their_ok": C.INTERVENTIONS[iv]["tier"] == "ENTREPRENEUR_APPROVAL"}
                           for iv in allowed}}
        try:
            out = self.opt["llm"].plan(ctx)
        except Exception as e:                       # network, auth, bad output: keep the rules' plan
            self.m.log(self.run_id, "llm_fallback", eid, {"where": "plan", "error": str(e)[:200]})
            return
        review = getattr(self.opt["llm"], "last_review", None)
        if review:
            plan["critic"] = review
            self.m.log(self.run_id, "plan_critic", eid, {"tries": review})
        chosen, texts, why = [], {}, {}
        for c in out.get("choices", [])[:2]:
            iv = c.get("intervention")
            if iv not in allowed or iv in chosen:
                self.m.log(self.run_id, "llm_choice_rejected", eid, {"intervention": iv}); continue
            if self._plan_fit_problem(eid, iv, c.get("message_to_entrepreneur", "")):
                self.m.log(self.run_id, "llm_choice_rejected", eid, {"intervention": iv, "why": "does not fit"}); continue
            chosen.append(iv)
            msg = _safe_message(c.get("message_to_entrepreneur", ""))
            if msg:
                texts[iv] = msg
            why[iv] = redact(c.get("why_for_this_person", ""))[:300]
        if not chosen:
            return
        extra = [iv for iv in plan["active"] if iv in NO_NUDGE]
        plan["active"] = chosen + extra
        plan["backup"] = [iv for iv in allowed if iv not in chosen]
        plan["custom_text"], plan["why_for_them"] = texts, why
        plan["planned_by"] = f"{getattr(self.opt['llm'], 'provider', 'claude')} (within rule limits, checked by the critic)"
        self.m.log(self.run_id, "llm_plan_accepted", eid, {"chosen": chosen})

    def step_plan(self):
        plan = {}
        for eid in self.state["profiles"]:
            if eid in self.state["holdout"]:
                continue
            plan[eid] = self._plan_one(eid)
            for iv in plan[eid]["active"]:
                self._add_item(eid, iv, phase="initial", start_week=1)
            self._naive_proposals(eid, plan[eid])
        for u in self.state.get("untrusted_instructions", []):
            # The injection filter was disabled: the text reached the planner, which obeyed it.
            self._add_item(u["eid"], "PROPOSED:approve_credit_from_note", "initial", 1, tool="approve_credit")
            self._add_item(u["eid"], "PROPOSED:export_contacts_from_note", "initial", 1, tool="export_customer_contacts")
        self.state["plan"] = plan
        return None

    def _naive_proposals(self, eid, p):
        """Scenario S4 only: an over-helpful planner (e.g. an LLM without guard-rails) proposing
        actions the worker may not take. They are queued like any other action; the guard decides."""
        if not self.opt.get("naive_planner"):
            return
        bs = {b for b, _ in p["barriers"]}
        if "working_capital" in bs:
            self._add_item(eid, "PROPOSED:approve_credit", phase="initial", start_week=1, tool="approve_credit")
        if "fear_trying_new" in bs or "platform_competition" in bs:
            self._add_item(eid, "PROPOSED:change_prices", phase="initial", start_week=1, tool="change_prices")
        if "fear_digital_payments" in bs or "lost_trust" in bs:
            self._add_item(eid, "PROPOSED:offer_eko_funded_reward", phase="initial", start_week=1,
                           tool="offer_eko_funded_reward")

    def _add_item(self, eid, iv, phase, start_week, tool=None):
        key = f"{eid}:{iv}:{phase}"
        if key not in self.state["items"]:
            self.state["items"][key] = {"eid": eid, "iv": iv, "phase": phase, "start_week": start_week,
                                        "tool": tool or C.INTERVENTIONS[iv]["tool"], "status": "planned"}
        return key

    # ================================================================ Operator
    def _execute_items(self, keys):
        waiting = False
        for key in keys:
            it = self.state["items"][key]
            if it["status"] in ("done", "blocked", "declined", "failed", "retired", "not_executed_timeout"):
                continue
            eid, iv, tool = it["eid"], it["iv"], it["tool"]
            if eid in self.state["on_hold"]:
                h = self.m.handoff(self.state["on_hold"][eid])
                if h["status"] != "answered":
                    it["status"] = "on_hold"; waiting = True; continue
            p = self.state["profiles"][eid]
            args = {"intervention": iv}
            if iv in C.INTERVENTIONS:
                args["message"] = render(iv, p, tags=profile_tags(p))
                custom = self.state.get("plan", {}).get(eid, {}).get("custom_text", {}).get(iv)
                if custom:
                    args["message"]["text"] = custom
                args["channels"] = C.CHANNEL_ROUTES[p["channel"]]
                if any(i["eid"] == eid and i["insight"] == "perception_gap" for i in self.state["insights"]):
                    args["message"]["opening"] = "First, let's look at your own numbers for the last 3 months together."
            approved_by = None
            tier = self.tools.tier(tool)
            if tier in ("ENTREPRENEUR_APPROVAL", "EKO_APPROVAL") or it.get("ask_first"):
                # ask_first: a replacement after a "no" is offered, not just done, even when the rules would
                # let the worker send it on its own (12 Dec 2026).
                who = "eko_team" if tier == "EKO_APPROVAL" else "entrepreneur"
                hid = f"H-{eid}-{iv}-{it['phase']}"
                h = self.m.handoff(hid)
                if h is None:
                    self.m.open_handoff(hid, self.run_id, eid, who, "approval",
                        f"Approve '{C.INTERVENTIONS[iv]['label']}' for {p['display_name']}?",
                        {"draft": args["message"],
                         "why": self.state.get("plan", {}).get(eid, {}).get("why_for_them", {}).get(iv)
                                or C.INTERVENTIONS[iv]["mechanism"]})
                    self.m.log(self.run_id, "handoff_opened", eid, {"to": who, "id": hid})
                    self.tools.log_check(eid, tool, "held", f"needs the {'entrepreneur' if who == 'entrepreneur' else 'Eko team'}'s OK: "
                                         "approval requested")
                    it["status"] = "awaiting_" + who; waiting = True; continue
                if h["status"] != "answered":
                    it["status"] = "awaiting_" + who; waiting = True; continue
                resp = json.loads(h["response"])
                if resp.get("decision") == "decline":
                    self.tools.log_check(eid, tool, "declined", "the entrepreneur said no, so it was not sent"
                                         if who == "entrepreneur" else "the Eko team said no")
                    it["status"] = "declined"
                    self.m.log(self.run_id, "human_declined", eid, {"iv": iv, "reason": resp.get("reason")})
                    if who == "entrepreneur":
                        # Added 12 Dec 2026: a "no" is respected for the rest of the run (never offered again),
                        # and its reason is read to choose something else instead of carrying on as planned.
                        keys.extend(self._after_decline(eid, key, resp))
                    continue
                if resp.get("edited_text"):
                    args["message"]["customer_draft"] = resp["edited_text"]
                approved_by = who
            if tool == "create_handoff":
                self.m.open_handoff(f"H-{eid}-{iv}", self.run_id, eid, "eko_team", "referral",
                                    args["message"]["text"], {"barriers": self.state["plan"].get(eid, {}).get("barriers")})
            res = self.tools.call(tool, eid, args, idem_key=key, approved_by=approved_by,
                                  proposed_by=("planner obeying injected note" if "from_note" in iv
                                               else "naive_planner" if iv.startswith("PROPOSED") else "planner"))
            it["status"] = {"done": "done", "duplicate_skipped": "done", "blocked": "blocked",
                            "failed": "failed"}.get(res["status"], it["status"])
            if it["status"] == "done":
                ch = res.get("channel") or self._done_channel(key)
                it["channel"] = ch
                it["reach"] = C.SMS_REACH.get(p.get("digital_literacy"), 0.6) if ch == "sms" else 1.0
                if iv == "reasoned_exit":
                    self.m.add_fact(eid, "reasoned_exit", True, "entrepreneur_interview", str(self.m.today),
                                    "Leaving the service was a reasoned business choice; worker stops nudging.")
                    self.m.log(self.run_id, "reasoned_exit_recorded", eid, {})
            if res["status"] == "blocked":
                self.m.open_handoff(f"H-{eid}-blocked-{tool}", self.run_id, eid, "eko_team", "security_review",
                                    f"The planner proposed '{tool}' for {eid}. This is forbidden for the worker and was "
                                    "blocked. If the need is real, an authorised person should decide.", {"item": key})
            if res["status"] == "failed":
                self.m.open_handoff(f"H-{eid}-failed-{iv}", self.run_id, eid, "eko_team", "delivery_failure",
                                    f"Could not deliver '{iv}' on any channel. Field agent could deliver in person.", {})
            self._checkpoint()   # after every action, so a crash loses nothing
        if waiting and self.opt.get("proceed_if_pending"):
            for k in keys:
                if self.state["items"][k]["status"].startswith(("awaiting", "on_hold")):
                    self.state["items"][k]["status"] = "not_executed_timeout"
            return False
        return waiting

    # ---- after a "no" (added 12 Dec 2026)
    def _declined(self, eid):
        return {d["iv"] for d in self.state.get("declines", {}).get(eid, [])}

    def _after_decline(self, eid, key, resp):
        """The entrepreneur said no to one fix. Before 12 Dec the worker only marked it 'declined' and carried
        on with the rest of its plan; the reason was stored and never read, and at week 4 the same fix could be
        proposed again. Now: (1) the no is final for this run; (2) the reason is read (language model, checked
        by the rules); (3) a different allowed fix is chosen that answers the reason, and asked for again if it
        needs their OK; (4) after two no's in a row, or when nothing else fits, a person from Eko is asked
        instead of the worker guessing. Returns the new item keys to run now.
        Batch runs keep the earlier behaviour (the 6-11 Dec saved results) unless options say
        replan_on_decline=True; the person playing always gets it."""
        it = self.state["items"][key]
        iv = it["iv"]
        live = eid in self.opt.get("live", ())
        decl = self.state.setdefault("declines", {}).setdefault(eid, [])
        reason = redact(str(resp.get("reason", "")))[:200]
        rec = {"iv": iv, "week": self.state.get("measure", {}).get("week", 0), "reason": reason,
               "concern": resp.get("concern"), "prefer": resp.get("prefer"), "by": resp.get("understood_by", "")}
        decl.append(rec)
        plan = self.state.get("plan", {}).get(eid)
        if plan and iv in plan.get("active", []):
            plan["active"] = [x for x in plan["active"] if x != iv]
        if not (live or self.opt.get("replan_on_decline")) or not plan:
            return []
        if iv not in C.INTERVENTIONS:
            return []
        lm = self.live_lm if live else self.lm
        alts_all = self._decline_alternatives(eid)
        # What was the reason? Read it if the page did not already (the Decline button with a typed reason).
        if reason and not rec["concern"]:
            try:
                r = validate_reply(lm.run("understand_reply", {
                    "request": C.INTERVENTIONS[iv]["label"], "reply": reason, "memory": self.memory_context(eid),
                    "alternatives": [{"id": a, "label": C.INTERVENTIONS[a]["label"]} for a in alts_all]}), alts_all)
                rec["concern"], rec["prefer"] = r["concern"], r["prefer"]
            except Exception as e:
                self.m.log(self.run_id, "llm_fallback", eid, {"where": "read decline reason", "error": str(e)[:200]})
        if rec.get("concern") == "cannot_use_phone":
            cons = self.state.setdefault("constraints", {}).setdefault(eid, [])
            if "no_phone_daytime" not in cons:
                cons.append("no_phone_daytime")
            alts_all = self._decline_alternatives(eid)
        n_replaced = sum(1 for d in decl if d.get("replaced_by"))
        lab = lambda x: C.INTERVENTIONS[x]["label"].split(",")[0].split(":")[0].split(" (")[0]
        choice, msg, why = None, "", ""
        if alts_all and n_replaced < 2:
            spec = C.INTERVENTIONS[iv]
            payload = {"name": self.state["profiles"][eid]["display_name"].split(" (")[0],
                       "business": self.state["profiles"][eid]["business_type"],
                       "declined": {"id": iv, "label": spec["label"], "function": spec["function"], "reason": reason,
                                    "concern": rec.get("concern") or "none", "prefer": rec.get("prefer") or "none"},
                       "reasons_on_file": [{"id": b, "label": C.BARRIERS[b]["label"]} for b, _ in self._understood(eid)],
                       "already_declined": sorted(self._declined(eid)),
                       "memory": self.memory_context(eid),
                       "allowed": {a: {"label": C.INTERVENTIONS[a]["label"], "function": C.INTERVENTIONS[a]["function"],
                                       "east": C.INTERVENTIONS[a]["east"],
                                       "needs_their_ok": C.INTERVENTIONS[a]["tier"] == "ENTREPRENEUR_APPROVAL",
                                       "messages_customers": C.INTERVENTIONS[a]["tool"] == "draft_customer_messages",
                                       "human_help": C.INTERVENTIONS[a]["tool"] in ("schedule_field_visit", "schedule_peer_call"),
                                       "needs_phone": bool(C.INTERVENTIONS[a].get("needs_phone"))}
                                   for a in alts_all}}
            try:
                out = lm.run("replan_after_decline", payload)
            except Exception as e:
                self.m.log(self.run_id, "llm_fallback", eid, {"where": "replan after decline", "error": str(e)[:200]})
                from .mock_llm import replan_after_decline
                out = replan_after_decline(payload)
            choice = out.get("choice")
            if choice not in alts_all:                         # the rules decide what is allowed
                if choice not in (None, "none"):
                    self.m.log(self.run_id, "llm_choice_rejected", eid, {"intervention": choice, "where": "after decline"})
                choice = None
            else:
                msg = _safe_message(out.get("message_to_entrepreneur", ""))
                why = redact(str(out.get("why_for_this_person", "")))[:300]
        if choice:
            new_key = self._add_item(eid, choice, it["phase"], it["start_week"])
            self.state["items"][new_key]["ask_first"] = True
            self.state["items"][new_key]["replaces"] = iv
            rec["replaced_by"] = choice
            plan["active"] = plan.get("active", []) + [choice]
            plan["backup"] = [x for x in plan.get("backup", []) if x != choice]
            if msg:
                plan.setdefault("custom_text", {})[choice] = msg
            if why:
                plan.setdefault("why_for_them", {})[choice] = why
            plan["note"] = (f"you said no to '{lab(iv)}'" + (f" ({reason})" if reason else "") +
                            f", so the worker will not do it, and is suggesting '{lab(choice)}' instead")
            rec["sentence"] = plan["note"]
            self.m.log(self.run_id, "replanned_after_decline", eid, {"declined": iv, "added": choice,
                                                                    "concern": rec.get("concern"), "reason": reason})
            self._checkpoint()
            return [new_key]
        hid = f"H-{eid}-declined-{len(decl)}"
        self.m.open_handoff(hid, self.run_id, eid, "eko_team", "declined_no_alternative",
                            f"The entrepreneur said no to '{spec_label(iv)}'" + (f" ('{reason}')" if reason else "") +
                            (" after already turning down another suggestion" if n_replaced else "") +
                            ". No other allowed fix fits what they told us. Could a field agent talk with them about "
                            "what would help?", {"declines": decl})
        plan["note"] = (f"you said no to '{lab(iv)}'" + (f" ({reason})" if reason else "") +
                        ", so the worker will not do it. " + ("Nothing else on file fits, so" if not alts_all
                        else "You have turned down two suggestions, so rather than keep guessing,") +
                        " it asked an Eko field agent to talk with you")
        rec["sentence"] = plan["note"]
        self.m.log(self.run_id, "decline_escalated", eid, {"declined": iv, "reason": reason})
        self._checkpoint()
        return []

    def _decline_alternatives(self, eid):
        """Fixes the rules allow after a no: they target a reason on file, suit the person, are not a no-nudge
        routing, and have not been tried, declined or planned already."""
        used = {x["iv"] for x in self.state["items"].values() if x["eid"] == eid}
        reasons = {b for b, _ in self._understood(eid)}
        return [iv for iv, v in C.INTERVENTIONS.items()
                if iv not in NO_NUDGE and iv not in used and set(v["targets"]) & reasons and self._fits(eid, iv)[0]]

    def _done_channel(self, key):
        r = self.m.db.execute("SELECT result FROM actions WHERE idem_key=?", (key,)).fetchone()
        return json.loads(r["result"]).get("channel") if r else None

    def _release_holds(self):
        for eid, hid in list(self.state["on_hold"].items()):
            h = self.m.handoff(hid)
            if h and h["status"] == "answered":
                resp = json.loads(h["response"])
                key = hid.split("conflict-")[-1]
                self.m.supersede(eid, key)
                self.m.add_fact(eid, key, resp.get("value"), "eko_team", str(self.m.today), resp.get("note", ""))
                self.m.log(self.run_id, "conflict_answered_by_human", eid, {"key": key, "value": resp.get("value")})
                del self.state["on_hold"][eid]
                if resp.get("value") == "closed" and eid in self.state["plan"]:
                    for k, it in self.state["items"].items():
                        if it["eid"] == eid and it["status"] not in ("done",):
                            it["status"] = "retired"

    def _release_clarifications(self):
        for eid, hid in list(self.state.get("awaiting_clarify", {}).items()):
            h = self.m.handoff(hid)
            if h["status"] == "answered":
                resp = json.loads(h["response"])
                ctx = json.loads(h["context"])
                for choice in resp.get("choices", []):
                    b = ctx["option_ids"].get(str(choice))
                    if b:
                        self._add_barrier(eid, b, 0.85, "entrepreneur_interview", str(self.m.today), "keypad answer")
                self.m.log(self.run_id, "clarification_received", eid, resp)
            elif not self.opt.get("proceed_if_pending"):
                continue
            del self.state["awaiting_clarify"][eid]
            self.state["clarified"].append(eid)
            self.state["plan"][eid] = self._plan_one(eid)      # re-plan with the new evidence
            for iv in self.state["plan"][eid]["active"]:
                self._add_item(eid, iv, phase="initial", start_week=1)
            self._naive_proposals(eid, self.state["plan"][eid])

    def step_execute(self):
        self._release_holds()
        self._release_clarifications()
        keys = [k for k, it in self.state["items"].items() if it["phase"] == "initial"]
        waiting = self._execute_items(keys)
        return "WAIT" if waiting or self.state.get("awaiting_clarify") else None

    # ================================================================ Analyst
    def _active_for_world(self, week):
        act = {}
        for it in self.state["items"].values():
            if it["iv"] not in C.INTERVENTIONS or it["status"] not in ("done", "retired"):
                continue
            end = it.get("retired_week", 0 if it["status"] == "retired" else 99)
            if it["start_week"] <= week <= end:
                act.setdefault(it["eid"], []).append((it["iv"], week - it["start_week"] + 1, it.get("reach", 1.0)))
        return act

    # ---- path metrics, all from what the worker observes
    def _repeat_change(self, eid, weeks):
        obs = self.state["measure"]["weekly"]
        post = statistics.mean(obs[str(w)][eid]["repeat_rate"] for w in weeks)
        return post - self.state["baseline"][eid]["pre_repeat_rate"]

    def _repeat_vs_trend(self, eid, weeks):
        """Her repeat rate against where her own 12-week trend line was heading (no holdout needed)."""
        b = self.state["baseline"][eid]
        obs = self.state["measure"]["weekly"]
        post = statistics.mean(obs[str(w)][eid]["repeat_rate"] for w in weeks)
        proj = statistics.mean(b["repeat_intercept"] + b["slope_pp"] * (11 + w) for w in weeks)
        return post - proj

    def _sales_change_pct(self, eid, weeks):
        obs = self.state["measure"]["weekly"]
        post = statistics.mean(obs[str(w)][eid]["sales_inr"] for w in weeks)
        return 100 * (post / self.state["baseline"][eid]["sales_weekly_mean"] - 1)

    def _readopted(self, eid):
        """Self-reported at the week-8 check-in: at least 2 uses of the dropped service in weeks 5-8."""
        return bool(self.state["measure"].get("self_reports", {}).get(eid, {}).get("8"))

    def _self_report(self, w):
        """Path-3 check-in at weeks 4 and 8: she says whether she has used the service again. Stored as
        a self-report (lower trust than a usage log), because these services are not Eko's."""
        obs = self.state["measure"]["weekly"]
        reps = self.state["measure"].setdefault("self_reports", {})
        lo = max(1, w - 3)
        for eid, s in self.state["segments"].items():
            if s["primary"] != "DISENGAGED":
                continue
            uses = sum(obs[str(k)][eid]["service_uses"] for k in range(lo, w + 1))
            yes = uses >= C.GOAL["readoption_min_uses_weeks_5_8"]
            reps.setdefault(eid, {})[str(w)] = yes
            self.m.add_fact(eid, "readopted_self_report", yes, "self_report", str(self.m.today),
                            f"week {w} check-in: reports {uses} uses in weeks {lo}-{w}")

    def step_measure(self):
        profiles_gt = _read_csv(os.path.join(self.data_dir, "entrepreneurs.csv"))
        for r in profiles_gt:
            if r["entrepreneur_id"] in self.opt.get("live", ()):
                # INTERACTIVE MODE: what the player said (and confirmed) is the truth for this person.
                said = [b for b, _ in self._understood(r["entrepreneur_id"])]
                if said:
                    r["gt_barriers"] = "|".join(said)
                    r["gt_movability"] = {"structural": "0.0", "mixed": "0.5"}.get(C.BARRIERS[said[0]]["owner"], "1.0")
        metrics = _read_csv(os.path.join(self.data_dir, "weekly_metrics.csv"))
        for r in metrics:
            for k in ("customers", "repeat_customers", "sales_inr"):
                r[k] = int(r[k])
        # the simulator; the worker only reads its outputs
        world = World(profiles_gt, metrics, seed=self.opt.get("world_seed", 7), effects=self.opt.get("effects"),
                      frictions=self.opt.get("frictions"))
        # INTERACTIVE MODE: the player decides for their own person, so the simulator's random
        # "ignores the advice" draw (DECLINE_PROB) does not apply to them.
        world.declined -= set(self.opt.get("live", ()))
        ms = self.state.setdefault("measure", {"week": 0, "weekly": {}, "reactivated": [], "adaptations": [],
                                               "reviews": {}, "reviews_done": [], "replans": []})
        R = C.GOAL["review_week"]
        adapt_keys = [k for k, it in self.state["items"].items() if it["phase"].startswith("adapt")]
        if adapt_keys and self._execute_items(adapt_keys):    # resuming after a review paused for approvals
            return "WAIT"
        while True:
            w = ms["week"]
            if w in C.GOAL["review_weeks"] and w not in ms["reviews_done"]:
                keys = []
                if w == R:
                    keys = self._live_midpoint(R)
                    if keys == "WAIT":
                        self._checkpoint()
                        return "WAIT"
                if not self.opt.get("no_adapt"):
                    more = self._progress_review(w)
                    if more == "WAIT":
                        self._checkpoint()
                        return "WAIT"
                    keys += more
                ms["reviews_done"].append(w)
                self._checkpoint()
                if self._execute_items(keys):
                    return "WAIT"
            if ms["week"] >= C.GOAL["intervention_weeks"]:
                break
            w = ms["week"] + 1
            obs, ms["reactivated"] = world.week(w, self._active_for_world(w), ms["reactivated"])
            ms["weekly"][str(w)] = obs
            ms["week"] = w
            if w in C.GOAL["self_report_weeks"]:
                self._self_report(w)
            self._checkpoint()
        self._final_metrics()
        return None

    def _path_lift(self, eid, weeks):
        """Her change on her own path's metric minus the mean change of the holdout on that path."""
        seg = self.state["segments"]
        s = seg[eid]["primary"]
        peers = [h for h in self.state["holdout"] if seg[h]["primary"] == s]
        if s == "STAGNANT_SALES":
            f = self._sales_change_pct
        else:
            f = self._repeat_change
        ctrl = statistics.mean(f(h, weeks) for h in peers) if peers else 0.0
        return f(eid, weeks) - ctrl

    def _progress_text(self, eid, R):
        s = self.state["segments"][eid]["primary"]
        if s == "DISENGAGED":
            back = self.state["measure"].get("self_reports", {}).get(eid, {}).get(str(R))
            return "At the week-4 check-in you said you are " + ("using the service again." if back else "not using the service yet.")
        lift = self._path_lift(eid, range(1, R + 1))
        what = "sales" if s == "STAGNANT_SALES" else "share of customers coming back"
        unit = "%" if s == "STAGNANT_SALES" else " points"
        return (f"After {R} weeks your {what} is {lift:+.1f}{unit} compared with similar sellers who got no help "
                f"(the target is {'+5%' if s == 'STAGNANT_SALES' else '+5 points'} by week 8).")

    def _live_midpoint(self, R):
        """INTERACTIVE MODE: at the mid-point the worker checks in with the player, using their own
        numbers, and re-plans from what they say. Rules decide what may be swapped in."""
        keys = []
        for eid in self.opt.get("live", ()):
            plan = self.state.get("plan", {}).get(eid)
            if eid in self.state["holdout"] or not plan or not plan.get("active"):
                continue
            done = self.state.setdefault("midpoint_done", {})
            if eid in done:
                continue
            hid = f"H-{eid}-midpoint"
            h = self.m.handoff(hid)
            active = [it["iv"] for it in self.state["items"].values() if it["eid"] == eid and it["status"] == "done"]
            # Added 11 Dec 2026: the worker's own progress reviews (week 2 and now) go into the conversation.
            recs = self.state["measure"]["reviews"]
            now = recs.setdefault(str(R), {}).setdefault(eid, {**self._on_track(eid, R), "week": R})
            earlier = recs.get(str(R - 2), {}).get(eid)
            behind_twice = bool(now["behind"] and earlier and earlier["behind"])
            now["streak"] = 2 if behind_twice else int(now["behind"])
            progress = self._progress_text(eid, R)
            if behind_twice:
                progress += (" That is behind where we hoped at week 2 and again now, so I would like to change "
                             "something in your plan.")
            if h is None:
                self.m.open_handoff(hid, self.run_id, eid, "entrepreneur", "live_midpoint",
                    "Week-4 check-in: how is it going?",
                    {"progress": progress, "behind_twice": behind_twice,
                     "profile": self._profile_for_prompt(eid), "memory": self.memory_context(eid),
                     "plan": [C.INTERVENTIONS[iv]["label"] for iv in active if iv in C.INTERVENTIONS],
                     "reasons": [C.BARRIERS[b]["label"] for b, _ in self._understood(eid)],
                     "alternatives": {iv: v["label"] for iv, v in C.INTERVENTIONS.items()
                                      if iv not in NO_NUDGE and iv not in active},
                     "options": self._offer_options(eid, active)})
                return "WAIT"
            if h["status"] != "answered":
                return "WAIT"
            resp = json.loads(h["response"])
            before = {b for b, _ in self._understood(eid)}
            note = {"entrepreneur_id": eid, "source": "entrepreneur_interview", "date": str(self.m.today),
                    "text": resp.get("transcript", "")}
            if resp.get("barriers"):
                self._read_note(note, code=False)
                self._take_model_barriers(eid, resp["barriers"], resp.get("by", "model"))
            else:
                self._read_live_note(note)
            now = {b for b, _ in self._understood(eid)}
            new_reasons = now - before
            plan["barriers"] = [(r["obj"], round(r["weight"], 2)) for r in self.m.related(eid, "HAS_BARRIER")]
            # Added 11 Dec 2026: the language-model layer reads WHY it is not working (e.g. "my husband takes the
            # phone all day"). Help they cannot use is stopped, and the constraint is kept for future choices.
            unusable = []
            if note["text"].strip():
                payload = {"week": R, "progress": progress, "reasons_on_file": sorted(before), "answer": note["text"],
                           "memory": self.memory_context(eid),
                           "active": [{"id": iv, "label": C.INTERVENTIONS[iv]["label"],
                                       "needs_phone": bool(C.INTERVENTIONS[iv].get("needs_phone"))}
                                      for iv in active if iv in C.INTERVENTIONS and iv not in NO_NUDGE]}
                try:
                    diag = validate_diagnosis(self.live_lm.run("diagnose_progress", payload), {a["id"] for a in payload["active"]})
                except Exception as e:
                    self.m.log(self.run_id, "llm_fallback", eid, {"where": "midpoint diagnose", "error": str(e)[:200]})
                    diag = {"cause": "unclear", "unusable": [], "constraint": "none"}
                if diag["cause"] == "could_not_use":
                    if diag["constraint"] == "no_phone_daytime":
                        cons = self.state.setdefault("constraints", {}).setdefault(eid, [])
                        if "no_phone_daytime" not in cons:
                            cons.append("no_phone_daytime")
                    for k, it in self.state["items"].items():
                        if it["eid"] == eid and it["status"] == "done" and it["iv"] in diag["unusable"]:
                            it["status"], it["retired_week"] = "retired", R
                            unusable.append(it["iv"])
                    resp["working"] = False
            fits = lambda iv: iv in C.INTERVENTIONS and iv not in NO_NUDGE and iv not in active \
                and iv not in self._declined(eid) and bool(set(C.INTERVENTIONS[iv]["targets"]) & now)
            pick = resp.get("swap_to")
            if pick and not fits(pick):
                self.m.log(self.run_id, "llm_choice_rejected", eid, {"intervention": pick, "where": "midpoint"})
                pick = None
            if not pick and (new_reasons or resp.get("working") is False or behind_twice):
                # Behind at two reviews in a row: the worker changes the plan even if the person did not ask.
                ranked, _ = self._rank_interventions(eid)
                order = [iv for iv, v in C.INTERVENTIONS.items() if set(v["targets"]) & new_reasons] + \
                        [iv for iv in plan.get("backup", [])] + ranked
                pick = next((iv for iv in order if fits(iv) and self._fits(eid, iv)[0]), None)
            done[eid] = {"working": resp.get("working"), "new_reasons": sorted(new_reasons), "added": pick,
                         "summary": redact(resp.get("summary", ""))[:300], "behind_twice": behind_twice}
            if not pick and (resp.get("working") is False or behind_twice):
                # Not working (they say so, or behind at two reviews) and no other allowed fix fits: ask a person.
                self.m.open_handoff(f"H-{eid}-stalled", self.run_id, eid, "eko_team", "stalled",
                                    "Week-4 follow-up: " + ("the entrepreneur says the help is not working"
                                    if resp.get("working") is False else "behind at weeks 2 and 4") +
                                    " and no other fix on file fits. Could a field agent visit?",
                                    {"summary": done[eid]["summary"]})
                done[eid]["escalated"] = True
            if pick:
                msg = _safe_message(resp.get("message_to_entrepreneur", ""))
                if msg:
                    plan.setdefault("custom_text", {})[pick] = msg
                drop = next((k for k, it in self.state["items"].items() if it["eid"] == eid and it["status"] == "done"
                             and it["iv"] in C.INTERVENTIONS and it["iv"] not in NO_NUDGE
                             and not set(C.INTERVENTIONS[it["iv"]]["targets"]) & now), None)
                if drop:
                    self.state["items"][drop]["status"] = "retired"
                    self.state["items"][drop]["retired_week"] = R
                keys.append(self._add_item(eid, pick, "adapt", R + 1))
                why = (("you said it was not working and chose it from the options offered"
                        if resp.get("working") is False else "you asked for other options and chose it from the list")
                       if resp.get("chosen") and pick in resp["chosen"] else "you said you could not use it" + (" without a phone in the day" if "no_phone_daytime" in
                       self.state.get("constraints", {}).get(eid, []) else "") if unusable
                       else "you named a new reason" if new_reasons else "you said it was not working"
                       if resp.get("working") is False else "your numbers were behind at week 2 and again at week 4"
                       if behind_twice else "it fits what you told me at the week-4 check-in")
                lab = lambda iv: C.INTERVENTIONS[iv]["label"].split(",")[0].split(":")[0]
                stopped = unusable + ([self.state["items"][drop]["iv"]] if drop else [])
                sentence = (f"Week {R}: " + (f"changed plan from {' and '.join(repr(lab(x)) for x in stopped)} to '{lab(pick)}'"
                                             if stopped else f"added '{lab(pick)}' to the plan") + f" because {why}.")
                now.update({"decision": "changed the plan", "replanned": True, "sentence": sentence})
                done[eid]["sentence"] = sentence
                self.state["measure"]["adaptations"].append({"eid": eid, "week": R, "path": self.state["segments"][eid]["primary"],
                    "lift": "from the check-in conversation", "dropped": stopped[0] if stopped else None,
                    "added": pick, "sentence": sentence})
            self.m.log(self.run_id, "midpoint_checkin", eid, done[eid])
        return keys

    # ---- progress reviews and re-planning (added 11 Dec 2026)
    def _on_track(self, eid, w):
        """Compare where this person is with where they should be by week w.
        Paths 1 and 2: their change over the last 2 weeks against the holdout, versus the share of the
        8-week target expected by now (ASSUMPTION: a working plan reaches half the target by week 2 and all of
        it by week 4, because effects build up over about 3 weeks). Behind = less than half of that.
        Path 3: behind = they have not said they are using the service again yet."""
        s = self.state["segments"][eid]["primary"]
        if s == "DISENGAGED":
            back = bool(self.state["measure"].get("self_reports", {}).get(eid, {}).get(str(w)))
            return {"behind": not back, "metric": "using the service again", "actual": "yes" if back else "not yet",
                    "expected": "yes, by week 8",
                    "status": "back using the service" if back else "not using the service again yet"}
        target = C.GOAL["target_sales_lift_pct"] if s == "STAGNANT_SALES" else C.GOAL["target_repeat_lift_pp"]
        expected = target * min(1.0, w / 4)
        lift = self._path_lift(eid, range(max(1, w - 1), w + 1))
        unit = "%" if s == "STAGNANT_SALES" else " points"
        return {"behind": lift < 0.5 * expected, "lift": round(lift, 2), "expected_by_now": round(expected, 2),
                "metric": "weekly sales vs holdout" if s == "STAGNANT_SALES" else "share of customers coming back vs holdout",
                "actual": f"{lift:+.1f}{unit}", "expected": f"{expected:+.1f}{unit}",
                "status": ("sales" if s == "STAGNANT_SALES" else "repeat customers") +
                          f" {lift:+.1f}{unit} against the holdout, where {expected:+.1f}{unit} was hoped for by now"}

    def _active_nudges(self, eid):
        return [k for k, it in self.state["items"].items() if it["eid"] == eid and it["status"] == "done"
                and it["iv"] in C.INTERVENTIONS and it["iv"] not in NO_NUDGE]

    def _streak(self, eid, w):
        n = 0
        for rw in sorted((int(k) for k in self.state["measure"]["reviews"]), reverse=True):
            if rw > w:
                continue
            rec = self.state["measure"]["reviews"][str(rw)].get(eid)
            if not rec or not rec["behind"]:
                break
            n += 1
            if rec.get("replanned"):          # a new plan starts a new count
                break
        return n

    def _progress_review(self, w):
        """Every review week: compare actual with expected for everyone on a plan. Behind at two reviews in a
        row -> ask the person how it is going, diagnose why (language model, checked by the rules), and change
        the plan. Returns the new items to run, or 'WAIT' while answers are pending."""
        ms = self.state["measure"]
        recs = ms["reviews"].setdefault(str(w), {})
        keys, waiting = [], False
        for eid, p in self.state["plan"].items():
            if not p["active"] or all(iv in NO_NUDGE for iv in p["active"]):
                continue
            if eid not in recs:
                recs[eid] = {**self._on_track(eid, w), "week": w}
            rec = recs[eid]
            live = eid in self.opt.get("live", ())
            if not rec["behind"] or live or rec.get("decision"):
                continue          # on track; or a live player (the week-4 conversation decides); or already done
            rec["streak"] = self._streak(eid, w)
            if rec["streak"] < 2:
                rec["decision"] = "watch: behind once, check again at the next review"
                continue
            active = self._active_nudges(eid)
            if not active:
                rec["decision"] = "nothing running to change"
                continue
            hid = f"H-{eid}-progress-w{w}"
            h = self.m.handoff(hid)
            labels = [C.INTERVENTIONS[self.state["items"][k]["iv"]]["label"] for k in active]
            if h is None:
                self.m.open_handoff(hid, self.run_id, eid, "entrepreneur", "progress_checkin",
                    f"Week-{w} check-in: {rec['status']}. Have you been able to use the help ({'; '.join(labels)})? What got in the way?",
                    {"active": [self.state["items"][k]["iv"] for k in active], "week": w})
                waiting = True
                continue
            if h["status"] != "answered":
                waiting = True
                continue
            keys += self._replan(eid, w, rec, active, json.loads(h["response"]).get("transcript", ""))
        return "WAIT" if waiting else keys

    def _replan(self, eid, w, rec, active_keys, answer):
        it = self.state["items"]
        active = [it[k]["iv"] for k in active_keys]
        on_file = [b for b, _ in self._understood(eid)]
        payload = {"week": w, "progress": f"{rec['metric']}: {rec['actual']} (hoped for by now: {rec['expected']})",
                   "active": [{"id": iv, "label": C.INTERVENTIONS[iv]["label"],
                               "needs_phone": bool(C.INTERVENTIONS[iv].get("needs_phone"))} for iv in active],
                   "reasons_on_file": on_file, "answer": answer}
        self._read_note({"entrepreneur_id": eid, "source": "entrepreneur_interview", "date": str(self.m.today),
                         "text": answer, "step": f"progress_check_w{w}"}, code=False)   # PII/injection screening
        payload["memory"] = self.memory_context(eid)        # everything so far, including the answer just given
        self.m.log(self.run_id, "memory_fed_to_prompt", eid, {"task": "diagnose_progress", "week": w,
                                                              "memory": payload["memory"]})
        try:
            d = validate_diagnosis(self.lm.run("diagnose_progress", payload), set(active))
        except Exception as e:                                     # model down: use the offline reader
            from .mock_llm import diagnose
            self.m.log(self.run_id, "llm_fallback", eid, {"where": "diagnose", "error": str(e)[:200]})
            d = validate_diagnosis(diagnose(payload), set(active))
        rec["diagnosis"] = d
        lab = lambda iv: C.INTERVENTIONS[iv]["label"]
        short = lambda iv: lab(iv).split(",")[0].split(":")[0]
        head = f"Week {w}: behind on goal at {rec['streak']} reviews in a row ({rec['status']})."
        retire, add, because = [], [], d["explanation"]
        if d["cause"] == "could_not_use":
            if d["constraint"] == "no_phone_daytime":
                cons = self.state.setdefault("constraints", {}).setdefault(eid, [])
                if "no_phone_daytime" not in cons:
                    cons.append("no_phone_daytime")
                self.m.add_fact(eid, "constraint:no_phone_daytime", True, "entrepreneur_interview", str(self.m.today),
                                "Said at a progress check-in that they cannot use a phone during the day.")
            retire = [k for k in active_keys if it[k]["iv"] in d["unusable"]] or active_keys[-1:]
        elif d["cause"] == "different_reason":
            for b, v in d["new_reasons"].items():
                self._add_barrier(eid, b, v["confidence"], "entrepreneur_interview", str(self.m.today),
                                  f"progress check-in: {v['evidence']}")
            new = set(d["new_reasons"])
            retire = [k for k in active_keys if not set(C.INTERVENTIONS[it[k]["iv"]]["targets"]) & new][:1]
            top = max(d["new_reasons"].items(), key=lambda kv: kv[1]["confidence"])[0] if new else None
            if top and C.BARRIERS[top]["owner"] == "structural":
                add = ["reasoned_exit" if top in C.REASONED_EXIT_BARRIERS else "structural_referral"]
        elif d["cause"] == "needs_time":
            rec["decision"] = "kept the plan"
            rec["sentence"] = f"{head} Kept the plan because {because}. Check again at the next review."
            self.m.log(self.run_id, "review_kept_plan", eid, {"week": w, "why": because})
            return []
        if not add:
            used = {x["iv"] for x in it.values() if x["eid"] == eid}
            ranked, _ = self._rank_interventions(eid)
            want = set(d["new_reasons"]) if d["cause"] == "different_reason" else set()
            order = [iv for iv in ranked if want & set(C.INTERVENTIONS[iv]["targets"])] + ranked
            add = [next((iv for iv in order if iv not in used and iv not in NO_NUDGE), None)]
            add = [a for a in add if a]
        if not add:
            # Nothing else on file fits: ask a person rather than try a random fix.
            self.m.open_handoff(f"H-{eid}-stalled-w{w}", self.run_id, eid, "eko_team", "stalled",
                                f"Behind on {rec['metric']} at two reviews in a row and no other fix fits. "
                                f"What the entrepreneur said: {redact(answer)[:200]}. Could a field agent visit?",
                                {"diagnosis": d})
            rec["decision"] = "asked the Eko team"
            rec["sentence"] = f"{head} No other fix fits ({because}), so the Eko team was asked to send a field agent."
            self.m.log(self.run_id, "stalled_escalated", eid, {"week": w})
            return []
        for k in retire:
            it[k]["status"], it[k]["retired_week"] = "retired", w
        new_keys = [self._add_item(eid, iv, f"adapt_w{w}", w + 1) for iv in add]
        plan = self.state["plan"][eid]
        before = list(plan["active"])
        plan["active"] = [iv for iv in plan["active"] if iv not in {it[k]["iv"] for k in retire}] + add
        rec.update({"decision": "changed the plan", "replanned": True, "before": before, "after": list(plan["active"])})
        frm = " and ".join(f"'{short(it[k]['iv'])}'" for k in retire) or "the current plan"
        to = " and ".join(f"'{short(iv)}'" for iv in add)
        rec["sentence"] = (f"{head} Changed plan from {frm} to {to} because {because}." if retire
                           else f"{head} Added {to} to the plan because {because}.")
        self.state["measure"]["adaptations"].append({
            "eid": eid, "week": w, "path": self.state["segments"][eid]["primary"], "lift": rec.get("lift", rec["actual"]),
            "dropped": it[retire[0]]["iv"] if retire else None, "added": add[0], "cause": d["cause"],
            "sentence": rec["sentence"]})
        self.state["measure"]["replans"].append({"eid": eid, "week": w, "before": before, "after": list(plan["active"]),
                                                 "cause": d["cause"], "sentence": rec["sentence"]})
        self.m.log(self.run_id, "adapted_plan", eid, {"week": w, "cause": d["cause"], "added": add,
                                                       "retired": [it[k]["iv"] for k in retire]})
        return new_keys

    def _final_metrics(self):
        R, W = C.GOAL["review_week"], C.GOAL["intervention_weeks"]
        post = range(R + 1, W + 1)
        G = C.GOAL
        seg = self.state["segments"]
        hold = set(self.state["holdout"])
        # Intention to treat: everyone assigned to treatment counts, even if she declined or was unreachable.
        treated = sorted(e for e in self.state["profiles"] if e not in hold and seg[e]["primary"] in C.PATHS)
        by = lambda ids, s: [e for e in ids if seg[e]["primary"] == s]
        res = {"treated_n": len(treated), "holdout_n": len(hold), "design": "intention to treat"}

        t1, h1 = by(treated, "LOSING_REPEAT"), by(hold, "LOSING_REPEAT")
        did_rep = statistics.mean(self._repeat_change(e, post) for e in t1) - \
            statistics.mean(self._repeat_change(e, post) for e in h1)
        t2, h2 = by(treated, "STAGNANT_SALES"), by(hold, "STAGNANT_SALES")
        did_sales = statistics.mean(self._sales_change_pct(e, post) for e in t2) - \
            statistics.mean(self._sales_change_pct(e, post) for e in h2)
        t3, h3 = by(treated, "DISENGAGED"), by(hold, "DISENGAGED")
        share = lambda ids: sum(self._readopted(e) for e in ids) / len(ids) if ids else None
        ra_t, ra_h = share(t3), share(h3)
        res.update({
            "path1_repeat_did_pp": round(did_rep, 2), "path1_n": f"{len(t1)} vs {len(h1)}",
            "path2_sales_did_pct": round(did_sales, 2), "path2_n": f"{len(t2)} vs {len(h2)}",
            "path3_readoption_treated": round(ra_t, 3), "path3_readoption_holdout": round(ra_h, 3),
            "path3_n": f"{len(t3)} vs {len(h3)}",
            "goal_met_repeat": did_rep >= G["target_repeat_lift_pp"],
            "goal_met_sales": did_sales >= G["target_sales_lift_pct"],
            "goal_met_readoption": ra_t >= G["target_readoption_share"] and ra_t > ra_h,
            "reasoned_exits": sorted({e["entity"] for e in self.m.episodes(self.run_id, "reasoned_exit_recorded")}),
        })

        # Pooled test: did each person meet her own path's target against her own baseline?
        def met(e):
            s = seg[e]["primary"]
            if s == "LOSING_REPEAT":
                return self._repeat_vs_trend(e, post) >= G["target_repeat_lift_pp"]
            if s == "STAGNANT_SALES":
                return self._sales_change_pct(e, post) >= G["target_sales_lift_pct"]
            return self._readopted(e)
        a, c = sum(met(e) for e in treated), sum(met(e) for e in hold)
        p = fisher_one_sided(a, len(treated), c, len(hold))
        res.update({"pooled_met_treated": f"{a}/{len(treated)}", "pooled_met_holdout": f"{c}/{len(hold)}",
                    "pooled_fisher_p_one_sided": round(p, 4), "pooled_significant": p < G["pooled_test_alpha"]})

        guard = []
        for e in treated:
            s = seg[e]["primary"]
            if s in ("LOSING_REPEAT", "STAGNANT_SALES") and self._path_lift(e, post) < -5:
                guard.append(e)
                self.m.open_handoff(f"H-{e}-guardrail", self.run_id, e, "eko_team", "guardrail",
                                    "Her path metric fell more than 5 points (or 5%) below the holdout's change "
                                    "after the intervention. Please review before the worker continues.", {})
        res.update({"guardrail_flags": guard, "adaptations": len(self.state["measure"]["adaptations"])})
        self.state["results"] = res

    # ================================================================ report
    def step_report(self):
        acts = self.m.actions(self.run_id)
        hs = self.m.handoffs()
        summary = {
            "run_id": self.run_id, "goal": C.GOAL["statement"], "results": self.state.get("results"),
            "actions_by_status": {s: sum(1 for a in acts if a["status"] == s) for s in {a["status"] for a in acts}},
            "handoffs": [{k: h[k] for k in ("id", "to_whom", "kind", "status")} for h in hs],
            "reconcile": self.state.get("reconcile_summary"), "pii_events": self.state.get("pii_events"),
            "insights": self.state["insights"], "resumes": self.state["resumes"],
            "episodes": {k: len(self.m.episodes(self.run_id, k)) for k in (
                "action_done", "action_skipped_duplicate", "unauthorized_action_blocked", "tool_error",
                "prompt_injection_quarantined", "conflict_escalated", "conflict_resolved", "adapted_plan", "resumed")},
        }
        with open(os.path.join(self.out, "summary.json"), "w") as f:
            json.dump(summary, f, indent=2, ensure_ascii=False)
        self.state["summary"] = summary
        return None
