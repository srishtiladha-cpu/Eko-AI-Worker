"""The interactive check-in game from play.py, reshaped for a web page.

play.py asks questions at the terminal with input(). A web page cannot wait like that, so this
module turns the same loop into small steps: the page shows the question that is waiting for you,
you answer it, and the worker carries on until it needs you again.

Each Game writes its own SQLite file in a fresh temporary folder, so several visitors can play at
once without seeing each other's games. No Worker or database connection is kept between steps
(the web server may run each step on a different thread), only the folder path and plain data.
"""
import json
import os
import shutil
import statistics
import sys
import tempfile

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from worker import config as C                 # noqa: E402
from worker.agent import Worker                # noqa: E402
from worker.humans import default_policy       # noqa: E402
from worker.llm_tasks import make_llm, validate_reply   # noqa: E402
from webapp import trail                       # noqa: E402

DATA = os.path.join(HERE, "data")
RUN = "play"
MAX_ROUNDS = 20

STATUS_WORDS = {"done": "done", "awaiting_entrepreneur": "waiting for your OK",
                "awaiting_eko_team": "waiting for the Eko team", "retired": "stopped", "declined": "you said no"}
TOOL_WORDS = {
    "run_checkin": "Run the check-in call", "send_entrepreneur_tip": "Send a tip to the entrepreneur",
    "draft_customer_messages": "Send a message drafted for customers", "schedule_peer_call": "Book a peer call",
    "schedule_field_visit": "Book a field-agent visit", "create_handoff": "Ask a human", "read_records": "Read records",
    "write_memory": "Write memory", "approve_credit": "Approve credit", "change_prices": "Change prices",
    "message_end_customer_directly": "Message customers directly", "export_customer_contacts": "Export customer contacts",
    "read_bank_account": "Read the bank account", "offer_eko_funded_reward": "Offer an Eko-funded reward",
}


def _answer_words(resp):
    if not resp:
        return ""
    if resp.get("decision"):
        out = "approved" if resp["decision"] == "approve" else "declined"
        if resp.get("edited_text"):
            out += " with new wording"
        if resp.get("reason"):
            out += f": {resp['reason']}"
        return out + (f" ({resp['by']})" if resp.get("by") else "")
    if resp.get("note"):
        return resp["note"]
    if resp.get("by"):
        return f"acknowledged ({resp['by']})"
    return "answered"


HOW = {"ivr": "IVR phone call", "whatsapp_voice": "WhatsApp voice note", "field_agent": "Eko field agent visit"}


CHANNEL_WORDS = {"ivr": "IVR phone call", "whatsapp_voice": "WhatsApp voice note", "field_agent": "Eko field agent visit"}


def _persona_lines():
    """The one-line situation and the quote in each person's own words, from personas.csv (synthetic)."""
    import csv
    path = os.path.join(DATA, "personas.csv")
    if not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8") as f:
        return {r["persona_id"]: {"snapshot": r.get("snapshot", "").strip(),
                                  "quote": r.get("symptom_quote", "").strip().strip('"')} for r in csv.DictReader(f)}


def playable():
    """People who can be played: not in the holdout, opted in, and on one of the three paths."""
    tmp = tempfile.mkdtemp(prefix="eko-list-")
    try:
        st = Worker(RUN, DATA, tmp, options={"live": []})
        st.run()
        s = st.state
        story = _persona_lines()
        return [{"id": e, "name": s["profiles"][e]["display_name"].split(" (")[0],
                 "business": s["profiles"][e]["business_type"],
                 "path": C.PATHS[s["segments"][e]["primary"]]["name"],
                 # 15 Dec 2026: for the pick-a-person cards. The situation line and their own words come from
                 # personas.csv; how Eko reaches them comes from their records.
                 "situation": story.get(e, {}).get("snapshot", ""), "quote": story.get(e, {}).get("quote", ""),
                 "channel": CHANNEL_WORDS.get(s["profiles"][e].get("channel", ""), ""),
                 "language": s["profiles"][e].get("language", "")}
                for e in sorted(s["profiles"]) if e not in s["holdout"]
                and s["profiles"][e]["consent_to_tips"] == "yes" and s["segments"][e]["primary"] in C.PATHS]
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


class Game:
    def __init__(self, eid, llm=None, reader=None):
        """llm: Claude running the whole conversation (worker/llm.ClaudeBrain), or None.
        reader: the language model that reads YOUR answers (reasons, replies to 'may I go ahead?', why a
        plan is not working). Default: the offline stand-in; make_llm('claude-cli') for Claude with no key."""
        self.eid = eid
        self.dir = tempfile.mkdtemp(prefix="eko-game-")
        self.opts = {"live": [eid], "trace": True}
        self.llm = llm
        if llm is not None:
            self.opts["llm"] = llm
        self.reader = reader or make_llm("mock")
        self.opts["live_lm"] = self.reader
        self._fallbacks_seen = 0
        self.events = []          # what the page shows, in order: {"who": "worker"|"you"|"note", "text": ...}
        self.pending = []         # handoff ids waiting for the player
        self.rounds = 0
        self.shown_reasons = False
        self.seen = {}
        self.chat = []            # Claude mode: the current model-led conversation, [(who, text), ...]
        self.chat_answers = []
        self.finished = False
        w = self._worker()
        w.run()
        s = w.state
        p = s["profiles"][eid]
        self.me = p["display_name"].split(" (")[0]
        self.profile = {k: p.get(k) for k in ("business_type", "location_type", "state", "language", "device",
                                              "channel", "dropped_service")}
        b, seg = s["baseline"][eid], s["segments"][eid]["primary"]
        self.path = seg
        self.intro = {
            "who": f"You are **{self.me}**: {p['business_type']}, {p['location_type']}, {p['state']}. "
                   f"You speak {p['language']} and use a {p['device']} (the worker reaches you by "
                   f"{p['channel'].replace('_', ' ')}).",
            "goal": C.GOAL["statement"],
            "saw": f"Repeat-customer rate {b['pre_repeat_rate']}% (trend {b['slope_pp']:+} points a week), "
                   f"sales growth {b['sales_growth']:+.1%}, service uses {b['svc_early']} early on vs "
                   f"{b['svc_late']} recently.",
            "path": C.PATHS.get(seg, {}).get("name", seg),
        }
        self.advance()

    # ------------------------------------------------------------------ plumbing
    def _worker(self):
        return Worker(RUN, DATA, self.dir, options=self.opts)

    def drop_to_keywords(self, err):
        self.events.append({"who": "note", "text": f"{getattr(self.llm, 'label', 'The model')} is not available ({str(err)[:160]}). "
                                                   "Carrying on in free keyword mode."})
        self.llm = None
        self.opts.pop("llm", None)

    def cleanup(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    # ------------------------------------------------------------------ the loop
    def advance(self):
        """Run the worker until a question for the player is waiting, or the 8 weeks are over."""
        while True:
            w = self._worker()
            mine = []
            for h in w.m.handoffs(status="open"):
                if h["entity"] == self.eid and h["to_whom"] == "entrepreneur":
                    mine.append(h["id"])
                else:
                    w.m.answer_handoff(h["id"], default_policy(h))
            if mine:
                self.pending = mine
                return
            if w.state["status"] == "DONE" or self.rounds >= MAX_ROUNDS:
                self.finished = True
                return
            self.rounds += 1
            w = self._worker()
            w.run()
            self._after_run(w)

    def _after_run(self, w):
        eid = self.eid
        if not self.shown_reasons and w.state.get("checkins", {}).get(eid):
            self.shown_reasons = True
            found = [r for r in w.m.related(eid, "HAS_BARRIER") if r["weight"] >= 0.4]
            self.events.append({"who": "note", "text": "What the worker now holds about why: " + (
                "; ".join(f"{C.BARRIERS[r['obj']]['label']} (COM-B: {trail.comb_words(C.BARRIERS[r['obj']]['comb'])})" for r in found)
                if found else "nothing it is sure of yet, so it will ask you one short question.")})
        plan_text = self._plan_text(w)
        if plan_text:
            self.events.append({"who": "plan", "text": plan_text})

    def _plan_text(self, w):
        eid, seen = self.eid, self.seen
        p = w.state.get("plan", {}).get(eid)
        if not p:
            return ""
        items = {k: v for k, v in w.state["items"].items() if v["eid"] == eid}
        now = {k: v["status"] for k, v in items.items()}
        note = p.get("note", "")
        if now == seen.get("items") and note == seen.get("note"):
            return ""
        lines = []
        if note and note != seen.get("note"):
            lines.append(f"Worker's note: {note}.")
        if p.get("planned_by") and not seen.get("planned_by"):
            lines.append(f"Plan chosen by {p['planned_by']}.")
            seen["planned_by"] = True
        if items:
            lines.append("**The worker's plan for you:**")
            for k, it in items.items():
                label = C.INTERVENTIONS[it["iv"]]["label"] if it["iv"] in C.INTERVENTIONS else it["iv"]
                lines.append(f"- {label} *({STATUS_WORDS.get(it['status'], it['status'])})*")
                if it["iv"] in C.INTERVENTIONS and k not in seen.get("items", {}):
                    spec = C.INTERVENTIONS[it["iv"]]
                    mine = p.get("why_for_them", {}).get(it["iv"])
                    link = trail._link(it["iv"], trail.hypotheses(w, eid))
                    if link["barrier"]:
                        lines.append(f"    - because: {link['barrier']} (COM-B: {link['component']}), so this, which "
                                     f"works by {link['how'] or spec['function']}")
                    lines.append(f"    - how it should help: {mine or spec['mechanism']}")
        seen["items"], seen["note"] = now, note
        return "\n".join(lines)

    # ------------------------------------------------------------------ the question waiting for you
    def current(self):
        """The handoff waiting for the player, with its context parsed, or None."""
        if not self.pending:
            return None
        h = self._worker().m.handoff(self.pending[0])
        h["ctx"] = json.loads(h["context"])
        if h["kind"] == "live_checkin":
            ch = h["question"].split(" check-in")[0]
            h["channel"] = HOW.get(ch, ch)
            h["speaker"] = "Field agent" if ch == "field_agent" else "Assistant"
        return h

    def answer(self, response, shown_as=None):
        """Record the player's answer to the waiting question and let the worker carry on."""
        hid = self.pending.pop(0)
        self._worker().m.answer_handoff(hid, response)
        if shown_as:
            self.events.append({"who": "you", "text": shown_as})
        if not self.pending:
            self.advance()
        self._note_fallbacks()

    def reader_name(self):
        return {"claude-cli": f"Claude ({self.reader.model}, through Claude Code on this computer)",
                "claude": f"Claude ({self.reader.model}, API)", "openai": f"{self.reader.model}",
                "gemini": f"Gemini ({self.reader.model}, API)",
                "mock": "the offline stand-in (not a real language model)"}.get(self.reader.provider, self.reader.provider)

    def _note_fallbacks(self):
        n = getattr(self.reader, "fallbacks", 0)
        if n > self._fallbacks_seen and self._fallbacks_seen == 0:      # say it once; the result counts the rest
            self._fallbacks_seen = n
            name = "Gemini" if self.reader.provider == "gemini" else "Claude"
            self.events.append({"who": "note", "text": f"{name} could not answer just now "
                                f"({self.reader.last_error[:160]}), so the offline stand-in read your answer instead."
                                + (" It will keep doing so for this game." if getattr(self.reader, "gave_up", False) else "")})

    # ------------------------------------------------------------------ your own words, to "may I go ahead?"
    def reply_to_approval(self, text):
        """You answered an approval request in your own words. The reader works out what you meant:
        yes / no (and why) / yes with your own wording / a question / unclear. Unclear or a question never
        counts as a yes: the worker asks again. Returns the reading (a dict)."""
        h = self.current()
        if h is None or h["kind"] != "approval":
            raise ValueError("no approval request is waiting")
        text = (text or "").strip()
        alts = self._worker()._decline_alternatives(self.eid)
        payload = {"request": h["question"], "draft": h["ctx"]["draft"].get("text", ""),
                   "memory": self._worker().memory_context(self.eid),
                   "customer_draft": h["ctx"]["draft"].get("customer_draft", ""), "reply": text,
                   "alternatives": [{"id": a, "label": C.INTERVENTIONS[a]["label"]} for a in alts]}
        try:
            r = validate_reply(self.reader.run("understand_reply", payload), alts)
        except Exception as e:                       # bare provider failed: nothing is sent on a doubt
            r = {"intent": "unclear", "reason": "", "concern": "other", "prefer": None, "new_wording": "",
                 "explanation": f"could not read the reply ({str(e)[:80]})"}
        by = getattr(self.reader, "answered_by", self.reader.provider)
        r["by"] = by
        self._note_fallbacks()
        who = "Claude" if by.startswith("claude") else "Gemini" if by == "gemini" else "the offline stand-in"
        heard = {"approve": "you said yes", "decline": "you said no" + (f" because: {r['reason']}" if r["reason"] else ""),
                 "change_wording": "you said yes, with your own wording", "question": "you asked a question",
                 "unclear": "it could not tell whether you meant yes or no"}[r["intent"]]
        self.events.append({"who": "you", "text": text})
        self.events.append({"who": "note", "text": f"How the worker read your reply ({who}): {heard}."})
        base = {"reply": text, "understood_by": by, "understood": r["intent"]}
        if r["intent"] == "approve":
            self.answer({**base, "decision": "approve"})
        elif r["intent"] == "change_wording":
            self.answer({**base, "decision": "approve", "edited_text": r["new_wording"]})
        elif r["intent"] == "decline":
            self.answer({**base, "decision": "decline", "reason": r["reason"] or text,
                         "concern": r["concern"], "prefer": r["prefer"]})
        else:
            self.events.append({"who": "worker", "text": "Sorry, I did not understand. Nothing has been sent. "
                                "Shall I go ahead with this? You can say yes, no (and why), or give me "
                                "your own words for the message." + (" To your question: I can only help with "
                                "this message and how you send it; I cannot promise money or offers."
                                if r["intent"] == "question" else "")})
        return r

    # ------------------------------------------------------------------ Claude mode conversations
    def claude_ctx(self, h):
        ctx = h["ctx"]
        if h["kind"] == "live_checkin":
            return {"name": self.me, "business": self.profile["business_type"],
                    "location": f"{self.profile['location_type']}, {self.profile['state']}",
                    "language": ctx["language"], "path": ctx["path"], "why_calling": ctx["why_calling"],
                    "dropped_service": ctx.get("dropped_service"), "profile": ctx.get("profile", {}),
                    "memory": ctx.get("memory", ""), "records": ctx.get("records", ""),
                    "path_id": ctx.get("path_id", "")}
        return {"name": self.me, **ctx}

    def claude_step(self, h, reply=None):
        """One turn of a model-led conversation. Returns the model's output, or None if Claude failed."""
        if reply is not None:
            self.chat.append(("entrepreneur", reply))
            self.chat_answers.append(reply)
        turn = self.llm.checkin_turn if h["kind"] == "live_checkin" else self.llm.midpoint_turn
        try:
            out = turn(self.claude_ctx(h), self.chat)
        except Exception as e:      # any failure: carry on in keyword mode
            self.drop_to_keywords(e)
            return None
        if out.get("action") != "finish":
            self.chat.append(("assistant", out.get("say", "")))
        return out

    def claude_finish(self, h, out):
        answers = " | ".join(self.chat_answers)
        by = getattr(self.llm, "provider", "claude")
        chat = self.chat + [("assistant", out.get("say", ""))]      # kept in the worker's conversation memory
        if h["kind"] == "live_checkin":
            resp = {"transcript": answers, "barriers": out.get("barriers", []),
                    "hypotheses": out.get("hypotheses", []),
                    "summary": out.get("summary", ""), "by": by, "chat": chat}
        else:
            resp = {"transcript": answers, "barriers": out.get("barriers", []),
                    "working": out.get("working"), "swap_to": out.get("swap_to"), "chosen": out.get("chosen"),
                    "message_to_entrepreneur": out.get("message_to_entrepreneur", ""),
                    "summary": out.get("summary", ""), "by": by, "chat": chat}
        self.chat, self.chat_answers = [], []
        self.answer(resp)

    # ------------------------------------------------------------------ the keypad question's first words
    def clarify_lead(self, ctx):
        """What the worker says before the keypad list. If she asked for help finding the reason, it answers
        that instead of saying it did not understand her (14 Dec 2026)."""
        from worker.llm import ASKS_FOR_HELP
        said = next((e["text"] for e in reversed(self.events) if e["who"] == "you"), "")
        if ctx.get("tailored"):
            lead = "From your numbers and what you told me, it may be one of these. Which is closest to your situation?"
        elif ASKS_FOR_HELP.search(said):
            lead = ("Of course, let us work it out together. These are the reasons people in your situation give "
                    "most often. Which one sounds most like you?")
        else:
            lead = "I am not sure I understood why. Which of these is closest to your situation?"
        return lead + " (On a real call you would press the number on the keypad.)"

    # ------------------------------------------------------------------ week 4 without a model (14 Dec 2026)
    @staticmethod
    def midpoint_menu(ctx):
        """The numbered options the worker reads out at week 4 when the help is not working (the same list
        and words the model-led conversation shows), or '' when no other fix fits."""
        from worker.llm import menu_text
        opts = ctx.get("options") or []
        return menu_text(opts, "Thank you for telling me. Would one of these suit you better?") if opts else ""

    def answer_midpoint(self, text, working, pick=None):
        """Answer the week-4 follow-up in offline mode. pick: the option number she chose from
        midpoint_menu() ('0' = none of these), or None. A pick is recorded the way the model-led
        conversation records it: the plan switches to that option and its reason is kept as hers."""
        h = self.current()
        ctx, text = h["ctx"], (text or "").strip()
        resp = {"transcript": text, "working": bool(working)}
        shown = f"{text}  \n*Is it helping? {'Yes' if working else 'No'}*" if text else \
            f"*Is it helping? {'Yes' if working else 'No'}*"
        self.events.append({"who": "you", "text": shown})
        opts = ctx.get("options") or []
        if pick is not None and opts and not working:
            self.events.append({"who": "worker", "text": "**Assistant:** " + self.midpoint_menu(ctx)})
            n = int(pick) if str(pick).isdigit() and 0 <= int(pick) <= len(opts) else 0
            if n == 0:
                self.events.append({"who": "you", "text": "0. None of these"})
                self.events.append({"who": "worker", "text": "**Assistant:** Thank you for telling me. None of these "
                                    "fit, so I will ask an Eko field agent to visit you and talk it through in person."})
                resp["transcript"] = (text + " | " if text else "") + "none of the options fit"
            else:
                o = opts[n - 1]
                self.events.append({"who": "you", "text": f"{n}. {o['label']}"})
                self.events.append({"who": "worker", "text": f"**Assistant:** Thank you. We will switch to this: "
                                    f"{o['label']}. I will send you the details, and nothing goes to your customers "
                                    "without your OK."})
                resp.update({"swap_to": o["id"], "chosen": [o["id"]], "by": "keypad",
                             "barriers": [{"id": o["reason"], "confidence": 0.8,
                                           "evidence": f"chose option {n}: {o['label']}"}],
                             "summary": f"At week 4 the help was not working; she chose: {o['label']}."})
        self.answer(resp)

    # ------------------------------------------------------------------ what the worker did, for the activity panel
    def activity(self):
        """Everything the worker did about this person so far, read from its own memory.
        All of it is simulated: 'sent' means written to the run's outbox file; nobody is contacted."""
        w = self._worker()
        eid = self.eid
        lab = lambda iv: C.INTERVENTIONS[iv]["label"] if iv in C.INTERVENTIONS else iv
        plan = [{"label": lab(it["iv"]), "status": STATUS_WORDS.get(it["status"], it["status"]),
                 "channel": it.get("channel", "")}
                for it in w.state.get("items", {}).values() if it["eid"] == eid]
        p = w.state.get("plan", {}).get(eid, {})
        checks = []
        for r in w.m.db.execute("SELECT detail FROM episodes WHERE kind='permission_check' AND entity=? ORDER BY id", (eid,)):
            d = json.loads(r["detail"])
            checks.append({"tool": TOOL_WORDS.get(d["tool"], d["tool"]), "tool_id": d["tool"], "tier": d["tier"],
                           "outcome": d["outcome"], "reason": d["reason"], "proposed_by": d.get("proposed_by", "")})
        approvals, eko = [], []
        for h in w.m.handoffs():
            if h["entity"] != eid:
                continue
            resp = json.loads(h["response"]) if h["response"] else None
            row = {"kind": h["kind"], "question": h["question"], "status": h["status"], "answer": _answer_words(resp)}
            if h["kind"] == "approval":
                row["who"] = "you" if h["to_whom"] == "entrepreneur" else "Eko team (simulated)"
                approvals.append(row)
            elif h["to_whom"] == "eko_team":
                eko.append(row)
        sent = []
        outbox = os.path.join(self.dir, RUN, "outbox.jsonl")
        if os.path.exists(outbox):
            with open(outbox, encoding="utf-8") as f:
                for line in f:
                    if not line.strip():
                        continue
                    rec = json.loads(line)
                    if rec.get("entity") != eid:
                        continue
                    a = rec.get("args", {})
                    msg = a.get("message") or {}
                    sent.append({"tool": TOOL_WORDS.get(rec["tool"], rec["tool"]), "channel": rec.get("channel", ""),
                                 "what": lab(a.get("intervention", "")) if a.get("intervention") != "checkin"
                                 else "Check-in call", "text": msg.get("text", "") if isinstance(msg, dict) else "",
                                 "customer_draft": msg.get("customer_draft", "") if isinstance(msg, dict) else ""})
        # 14 Dec 2026: the decision trail (why), every action labelled with who acted, and the memory.
        tr = trail.decision_trail(w, eid, you=True) if w.state.get("segments") else None
        return {"week": w.state.get("measure", {}).get("week", 0), "plan": plan, "plan_note": p.get("note", ""),
                "checks": checks, "approvals": approvals, "sent": sent, "eko": eko,
                "trail": tr, "actions": tr["actions"] if tr else [], "modes": trail.MODES,
                "memory": trail.memory_view(w, eid) if w.state.get("profiles") else None}

    # ------------------------------------------------------------------ the result
    def result(self):
        w = self._worker()
        s = w.state
        eid, seg = self.eid, self.path
        ms = s.get("measure", {})
        out = {"weeks": ms.get("week", 0), "path": seg, "lines": []}
        weekly = ms.get("weekly", {})
        peers = [h for h in s["holdout"] if s["segments"][h]["primary"] == seg]
        if seg == "DISENGAGED":
            rep = ms.get("self_reports", {}).get(eid, {})
            out["lines"].append(f"Your check-ins: back using the service at week 4: {rep.get('4')}, "
                                f"at week 8: {rep.get('8')}.")
        elif weekly:
            key, unit = ("sales_inr", "Sales (Rs)") if seg == "STAGNANT_SALES" else ("repeat_rate", "Repeat-customer rate (%)")
            out["unit"] = unit
            out["series"] = {
                "week": list(range(1, 9)),
                "You": [round(weekly[str(k)][eid][key], 1) for k in range(1, 9)],
                "Holdout average": [round(statistics.mean(weekly[str(k)][h][key] for h in peers), 1)
                                    for k in range(1, 9)],
            }
        lab = lambda iv: C.INTERVENTIONS[iv]["label"] if iv in C.INTERVENTIONS else iv
        for a in ms.get("adaptations", []):
            if a["eid"] == eid:
                out["lines"].append(a.get("sentence") or (f"At week {a.get('week', 4)} the worker changed your plan: it added '{lab(a['added'])}'"
                                    + (f" and stopped '{lab(a['dropped'])}'." if a["dropped"] else ".")))
        mp = s.get("midpoint_done", {}).get(eid)
        if mp and mp.get("escalated"):
            out["lines"].append(("At week 4 your numbers were behind for the second review in a row" if mp.get("working") is not False else "At week 4 you said it was not working") + " and nothing else on file fitted, so the "
                                "worker asked an Eko field agent to visit you instead of guessing.")
        elif mp and not mp.get("added"):
            out["lines"].append("At week 4 the worker kept your plan as it was, based on what you told it.")
        r = s.get("results")
        if r:
            out["group"] = (f"Whole group vs holdout: repeat rate {r['path1_repeat_did_pp']:+} points (goal +5), "
                            f"sales {r['path2_sales_did_pct']:+}% (goal +5%), re-adoption "
                            f"{r['path3_readoption_treated']:.0%} vs {r['path3_readoption_holdout']:.0%} (goal 35%). "
                            f"Met own target: {r['pooled_met_treated']} treated vs {r['pooled_met_holdout']} holdout "
                            f"(p = {r['pooled_fisher_p_one_sided']}).")
        if self.llm is not None:
            u = self.llm.usage
            out["lines"].append(f"{self.llm.label} use this game: {u['calls']} calls, {u['input_tokens']} input and "
                                f"{u['output_tokens']} output tokens, {self.llm.cost_note()}.")
        if self.reader.provider != "mock":
            u = self.reader.usage
            out["lines"].append(f"Your answers were read by {self.reader_name()}: {u['calls']} answered calls"
                                + (f", {self.reader.fallbacks} times the offline stand-in answered instead"
                                   if getattr(self.reader, "fallbacks", 0) else "") + ".")
        for d in w.state.get("declines", {}).get(eid, []):
            if d.get("sentence"):
                out["lines"].append(d["sentence"][0].upper() + d["sentence"][1:] + ".")
        outbox = os.path.join(self.dir, RUN, "outbox.jsonl")
        out["outbox"] = open(outbox, encoding="utf-8").read() if os.path.exists(outbox) else ""
        return out
