"""Interactive mode: play one entrepreneur yourself while the worker runs on its own.

    python play.py            (you play Mithu, P09: losing repeat customers)
    python play.py P11        (pick anyone from P01 to P30)
    python play.py --list     (who can be played, and on which path)
    python play.py P09 --claude   Claude runs the conversation: it decides what to ask next from
                                  your answers, codes the reasons, chooses and words the help within
                                  the rules' limits, and runs the week-4 follow-up. Needs
                                  `pip install anthropic` and your own API key (asked for at a hidden
                                  prompt, or read from ANTHROPIC_API_KEY). Without it: keyword mode.
    python play.py P09 --gemini   Google Gemini runs the conversation AND reads your answers (free key
                                  from aistudio.google.com/apikey in GEMINI_API_KEY, or pasted at the
                                  prompt; `pip install google-genai`). --model=gemini-3.8-flash picks
                                  another Gemini model.
    python play.py P09 --llm=gemini   only the reading of your answers uses Gemini.
    python play.py P09 --llm=claude-cli
                                  Claude reads your answers (reasons, replies to "may I go ahead?",
                                  why a plan is not working) with NO API key, through Claude Code
                                  signed in on this computer (install Claude Code, run `claude` once
                                  to sign in). Add --claude as well and Claude runs the whole
                                  conversation the same keyless way. If Claude cannot answer, the
                                  offline stand-in does, and the game says so.

The worker starts the conversation, as it would in real life: it noticed something in your
records and calls you. You type your answers in your own words. It codes them with COM-B, picks
interventions, asks for your OK before anything reaches your customers, and carries on.
Simulated people answer for the other 29 entrepreneurs and the Eko team. What you say (and
confirm) becomes the truth for your person in the simulated world. Each game starts fresh.
Nothing real is contacted: messages go to outputs/play/outbox.jsonl.
Works in Windows PowerShell, macOS and Linux with plain `python` (3.10+, no installs).
"""
import json, os, shutil, statistics, sys, textwrap

if hasattr(sys.stdout, "reconfigure"):          # Windows consoles: never crash on a special character
    sys.stdout.reconfigure(errors="replace")

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from worker import config as C                 # noqa: E402
from worker.agent import Worker                # noqa: E402
from worker.humans import default_policy       # noqa: E402
from webapp.trail import COMB, comb_words      # noqa: E402

DATA, OUT, RUN = os.path.join(HERE, "data"), os.path.join(HERE, "outputs"), "play"


def say(text=""):
    print(textwrap.fill(text, 92) if text else "")


def ask(prompt):
    try:
        return input(prompt)
    except EOFError:                  # input closed (e.g. Ctrl+Z / Ctrl+D): stop cleanly
        print("\n   Stopped. Run python play.py again to start a new game.")
        sys.exit(0)


def pause():
    ask("\n   [press Enter to continue] ")


def ask_choice(prompt, valid):
    while True:
        a = ask(f"\n>> {prompt} ").strip().lower()
        if a in valid:
            return a
        print(f"   Please type one of: {', '.join(valid)}")


BRAIN = {"llm": None, "profile": None}


def thinking(text):
    if text:
        from worker.llm import plain_words
        print(textwrap.fill(f"(worker's reasoning: {plain_words(text)})", 92, initial_indent="     ", subsequent_indent="      "))


def drop_to_keywords(err):
    print(f"\n   ({getattr(BRAIN['llm'], 'label', 'The model')} is not available: {str(err)[:160]}. "
          "Carrying on in free keyword mode.)")
    BRAIN["llm"] = None
    OPTS.pop("llm", None)


LAST_CHAT = []      # the last model-led conversation, kept in the worker's memory with the answer


def claude_conversation(turn, ctx, me):
    """Run a model-led conversation. Returns (final turn, list of your answers) or (None, answers)."""
    history, answers = [], []
    LAST_CHAT[:] = []
    while True:
        try:
            out = turn(ctx, history)
        except Exception as e:
            drop_to_keywords(e)
            return None, answers
        thinking(out.get("reasoning"))
        first, *rest = (out.get("say") or "").split("\n")      # a numbered list of options keeps its lines
        say(f"Assistant: {first}")
        for line in rest:
            print(f"     {line}")
        if out.get("action") == "finish":
            LAST_CHAT[:] = history + [("assistant", out.get("say", ""))]
            return out, answers
        history.append(("assistant", out.get("say", "")))
        while True:
            a = ask("\n>> You: ").strip()
            if a:
                break
            print("   Please type an answer, even a short one.")
        history.append(("entrepreneur", a)); answers.append(a)
        print()


def ask_you(h, me):
    ctx = json.loads(h["context"])
    print("\n" + "=" * 92)
    prof = BRAIN["profile"]
    if h["kind"] == "live_checkin" and BRAIN["llm"]:
        how = {"ivr": "IVR phone call", "whatsapp_voice": "WhatsApp voice note", "field_agent": "Eko field agent visit"}
        ch = h["question"].split(" check-in")[0]
        say(f"CHECK-IN with {me} ({how.get(ch, ch)}, in {ctx['language']}). {BRAIN['llm'].label} is running the conversation; "
            "answer in your own words.")
        print()
        c = {"name": me, "business": prof["business_type"], "location": f"{prof['location_type']}, {prof['state']}",
             "language": ctx["language"], "path": ctx["path"], "why_calling": ctx["why_calling"],
             "dropped_service": ctx.get("dropped_service"), "profile": ctx.get("profile", {}),
             "memory": ctx.get("memory", ""), "records": ctx.get("records", ""), "path_id": ctx.get("path_id", "")}
        out, answers = claude_conversation(BRAIN["llm"].checkin_turn, c, me)
        if out is not None:
            return {"transcript": " | ".join(answers), "barriers": out.get("barriers", []),
                    "hypotheses": out.get("hypotheses", []),
                    "summary": out.get("summary", ""), "by": BRAIN["llm"].provider, "chat": list(LAST_CHAT)}
        say(f"Assistant: {ctx['opening']}")      # fallback: one open question, keyword-coded
        return {"transcript": ask("\n>> You: ").strip() or "-", "channel": "typed (you)"}
    if h["kind"] == "live_midpoint":
        say(f"WEEK-4 FOLLOW-UP with {me}. {ctx['progress']}")
        if BRAIN["llm"]:
            c = {"name": me, **ctx}
            out, answers = claude_conversation(BRAIN["llm"].midpoint_turn, c, me)
            if out is not None:
                return {"transcript": " | ".join(answers), "barriers": out.get("barriers", []),
                        "working": out.get("working"), "swap_to": out.get("swap_to"), "chosen": out.get("chosen"),
                        "message_to_entrepreneur": out.get("message_to_entrepreneur", ""),
                        "summary": out.get("summary", ""), "by": BRAIN["llm"].provider, "chat": list(LAST_CHAT)}
        say("Assistant: How is the help going? Have you been able to try it? What got in the way?")
        text = ask("\n>> You: ").strip()
        a = ask_choice("Is it helping so far? yes / no", ["yes", "no", "y", "n"])[0]
        return {"transcript": text, "working": a == "y"}
    if h["kind"] == "live_checkin":
        how = {"ivr": "IVR phone call", "whatsapp_voice": "WhatsApp voice note", "field_agent": "Eko field agent visit"}
        ch = h["question"].split(" check-in")[0]
        speaker = "Field agent" if ch == "field_agent" else "Assistant"
        say(f"CHECK-IN with {me} ({how.get(ch, ch)}, in {ctx['language']}). The worker starts the conversation"
            + (": you have no phone of your own, so it sent an Eko field agent with its questions." if ch == "field_agent" else "."))
        print()
        say(f"{speaker}: Namaste {me}. {ctx['why_calling']} {ctx['opening']}")
        print()
        say(f"(Answer as {me}, in your own words. In a real call this would be spoken in {ctx['language']}. "
            "Mention what really gets in the way: time, money, family, fear, the network, and so on.)")
        while True:
            a = ask("\n>> You: ").strip()
            if a:
                return {"transcript": a, "channel": "typed (you)"}
            print("   Please type an answer, even a short one.")
    if h["kind"] == "live_confirm":
        say("Assistant: Let me check I understood you. What I heard:")
        for u in ctx["understood"]:
            print(f"     - {u['label']}")
            print(f"         (COM-B: {comb_words(u['comb'])}, meaning {COMB[u['comb']][2]})")
        a = ask_choice("Is that right? yes / no", ["yes", "no", "y", "n"])[0]
        if a == "n":
            say("Assistant: Thank you for correcting me. I will ask one short question instead of guessing.")
        return {"correct": a == "y"}
    if h["kind"] == "clarify":
        lead = ("From your numbers and what you told me, it may be one of these. Which is closest to your situation?"
                if ctx.get("tailored") else "I am not sure I understood why. Which of these is closest to your situation?")
        say(f"Assistant to {me}: {lead} (On a real call you would press the number on the keypad.)")
        for k, v in ctx["options"].items():
            print(f"     {k}. {v}")
        while True:
            a = ask("\n>> Press one or two numbers (e.g. 2 or 2 4): ").split()
            if a and all(x in ctx["options"] for x in a):
                return {"choices": a[:2], "channel": "keypad (you)"}
            print("   Please type numbers from the list.")
    if h["kind"] == "approval":
        d = ctx["draft"]
        say(f"VOICE NOTE to {me} ({d.get('language', '')}): the worker wants your OK before anything reaches your customers.")
        print(f"\n   Message to you:      {d['text']}")
        if d.get("customer_draft"):
            print(f"   Draft for customers: {d['customer_draft']}")
        print(f"   Why it suggests this: {ctx['why']}")
        from worker.llm_tasks import make_llm, validate_reply
        reader = OPTS.get("live_lm") or make_llm("mock")
        alts = CURRENT["w"]._decline_alternatives(h["entity"]) if CURRENT.get("w") else []
        while True:
            text = ask(">> Your answer, in your own words (e.g. yes / no, because ... / send it, but say ...): ").strip()
            if not text:
                continue
            fb = getattr(reader, "fallbacks", 0)
            r = validate_reply(reader.run("understand_reply", {
                "request": h["question"], "draft": d.get("text", ""), "customer_draft": d.get("customer_draft", ""),
                "reply": text, "memory": CURRENT["w"].memory_context(h["entity"]) if CURRENT.get("w") else "",
                "alternatives": [{"id": a, "label": C.INTERVENTIONS[a]["label"]} for a in alts]}), alts)
            if getattr(reader, "fallbacks", 0) > fb:
                print(f"   ({'Gemini' if reader.provider == 'gemini' else 'Claude'} could not answer: {reader.last_error[:120]}. The offline stand-in read it instead.)")
            by = getattr(reader, "answered_by", reader.provider)
            base = {"reply": text, "understood_by": by, "understood": r["intent"]}
            print(f"   [how the worker read it ({'Claude' if by.startswith('claude') else 'Gemini' if by == 'gemini' else 'offline stand-in'}): {r['intent']}"
                  + (f", because: {r['reason']}" if r["reason"] else "") + "]")
            if r["intent"] == "approve":
                return {**base, "decision": "approve"}
            if r["intent"] == "change_wording":
                return {**base, "decision": "approve", "edited_text": r["new_wording"]}
            if r["intent"] == "decline":
                return {**base, "decision": "decline", "reason": r["reason"] or text, "concern": r["concern"],
                        "prefer": r["prefer"]}
            say("Assistant: Sorry, I did not understand. Nothing has been sent. Shall I go ahead? You can say yes, "
                "no (and why), or give me your own words for the message.")
    return {"ack": True}


STATUS_WORDS = {"done": "done", "awaiting_entrepreneur": "waiting for your OK",
                "awaiting_eko_team": "waiting for the Eko team", "retired": "stopped", "declined": "you said no"}


def show_plan(w, eid, seen):
    """Print the plan only when something in it changed since last time (seen: key -> status)."""
    p = w.state.get("plan", {}).get(eid)
    if not p:
        return False
    items = {k: v for k, v in w.state["items"].items() if v["eid"] == eid}
    now = {k: v["status"] for k, v in items.items()}
    note = p.get("note", "")
    if now == seen.get("items") and note == seen.get("note"):
        return False
    if note and note != seen.get("note"):
        say(f"Worker's note: {note}.")
    if p.get("planned_by") and not seen.get("planned_by"):
        say(f"Plan chosen by {p['planned_by']}.")
        seen["planned_by"] = True
    if items:
        say("The worker's plan for you:")
        for k, it in items.items():
            label = C.INTERVENTIONS[it["iv"]]["label"] if it["iv"] in C.INTERVENTIONS else it["iv"]
            print(f"     - {label}  [{STATUS_WORDS.get(it['status'], it['status'])}]")
            if it["iv"] in C.INTERVENTIONS and k not in seen.get("items", {}):
                spec = C.INTERVENTIONS[it["iv"]]
                mine = p.get("why_for_them", {}).get(it["iv"])
                print(textwrap.fill(f"why: {mine or spec['mechanism']}  (approach: {spec['function']})", 92,
                                    initial_indent="         ", subsequent_indent="              "))
    seen["items"], seen["note"] = now, note
    return True


def playable(w):
    st = w.state
    return [e for e in sorted(st["profiles"]) if e not in st["holdout"]
            and st["profiles"][e]["consent_to_tips"] == "yes" and st["segments"][e]["primary"] in C.PATHS]


OPTS = {}
CURRENT = {}


def start(out_dir, eid):
    shutil.rmtree(os.path.join(out_dir, RUN), ignore_errors=True)
    w = Worker(RUN, DATA, out_dir, options=OPTS)
    w.run()
    return w


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("-")]
    eid = (args[0] if args else "P09").upper()
    OPTS["live"] = [eid]
    reader = next((a.split("=", 1)[1] for a in sys.argv if a.startswith("--llm=")), os.environ.get("EKO_LLM", "mock"))
    from worker.llm_tasks import ClaudeCLI, make_llm
    OPTS["live_lm"] = make_llm(reader)
    if OPTS["live_lm"].provider == "claude-cli":
        print(f"   Claude reads your answers ({OPTS['live_lm'].model}, through Claude Code on this computer, no API key).")
    elif reader.replace("_", "-") == "claude-cli":
        print("   Claude Code (the `claude` command) is not installed here, so the offline stand-in reads your answers.")
    model = next((a.split("=", 1)[1] for a in sys.argv if a.startswith("--model=")), None)
    if "--gemini" in sys.argv:
        # Gemini runs the conversation and reads every answer (added 14 Dec 2026).
        try:
            from worker.llm import GeminiBrain
            from worker.llm_tasks import GeminiJSON, WithFallback
            BRAIN["llm"] = GeminiBrain(model)
            OPTS["llm"] = BRAIN["llm"]
            OPTS["live_lm"] = WithFallback(BRAIN["llm"].cli, make_llm("mock"))   # same key, same model
            print(f"   Gemini mode on ({BRAIN['llm'].model}). The rules still decide what is allowed.")
        except Exception as e:
            print(f"   Gemini mode needs `pip install google-genai` and a Gemini API key ({str(e)[:120]}). "
                  "Using the free keyword mode instead.")
    elif OPTS["live_lm"].provider == "gemini":
        print(f"   Gemini reads your answers ({OPTS['live_lm'].model}).")
    elif getattr(OPTS["live_lm"], "unavailable", "") and reader == "gemini":
        print(f"   {OPTS['live_lm'].unavailable}: the offline stand-in reads your answers.")
    if "--claude" in sys.argv:
        try:
            from worker.llm import ClaudeBrain
            if OPTS["live_lm"].provider == "claude-cli" and not os.environ.get("ANTHROPIC_API_KEY"):
                BRAIN["llm"] = ClaudeBrain(cli=ClaudeCLI(model))
            else:
                BRAIN["llm"] = ClaudeBrain(model) if model else ClaudeBrain()
            OPTS["llm"] = BRAIN["llm"]
            print(f"   Claude mode on ({BRAIN['llm'].model}). The rules still decide what is allowed.")
        except Exception as e:
            print(f"   Claude mode needs `pip install anthropic` and an API key ({str(e)[:120]}). "
                  "Using the free keyword mode instead.")
    out_dir = OUT
    try:
        w = start(out_dir, eid)
    except Exception as e:            # e.g. a OneDrive folder locking the database file while it syncs
        import tempfile
        out_dir = os.path.join(tempfile.gettempdir(), "eko-ai-worker")
        print(f"   (Could not write to outputs/ here: {e}. Using {out_dir} instead.)")
        w = start(out_dir, eid)
    st = w.state
    if "--list" in sys.argv or eid not in st["profiles"]:
        if eid not in st["profiles"] and "--list" not in sys.argv:
            print(f"Unknown id {eid}.")
        print("You can play any of these (the others are in the holdout group or have not opted in):")
        for e in playable(w):
            print(f"   {e}  {st['profiles'][e]['display_name']:<28} {C.PATHS[st['segments'][e]['primary']]['name']}")
        return
    prof = st["profiles"][eid]
    BRAIN["profile"] = prof
    me = prof["display_name"].split(" (")[0]
    b, seg = st["baseline"][eid], st["segments"][eid]["primary"]

    print("\n" + "#" * 92)
    say(f"You are {me}: {prof['business_type']}, {prof['location_type']}, {prof['state']}, {prof['language']}, "
        f"{prof['device']} (the worker reaches you by {prof['channel'].replace('_', ' ')}).")
    say(f"The worker's Goal: {C.GOAL['statement']}")
    print()
    say(f"What it saw in your last 12 weeks: repeat-customer rate {b['pre_repeat_rate']}% "
        f"(trend {b['slope_pp']:+} points/week), sales growth {b['sales_growth']:+.1%}, "
        f"service uses {b['svc_early']} early vs {b['svc_late']} recently.  ->  {C.PATHS.get(seg, {}).get('name', seg)}")
    if eid in st["holdout"]:
        say("You were picked at random for the HOLDOUT group: the worker deliberately does nothing for you for "
            "8 weeks, so it can measure whether its help works. Pick someone else (python play.py --list).")
        return
    if prof["consent_to_tips"] != "yes":
        say("You have not agreed to receive messages, so the worker will not contact you. It asked an Eko field "
            "agent to check with you instead. Pick someone else (python play.py --list).")
        return
    if seg not in C.PATHS:
        say("Your records do not fit any of the three paths, so the worker has nothing to ask you. Pick someone else.")
        return
    say("The worker has finished reading everyone's records and is now calling each person. Your turn.")
    pause()

    rounds, shown, seen = 0, False, {}
    while w.state["status"] != "DONE" and rounds < 20:
        rounds += 1
        mine = False
        CURRENT["w"] = w
        for h in w.m.handoffs(status="open"):
            if h["entity"] == eid and h["to_whom"] == "entrepreneur":
                w.m.answer_handoff(h["id"], ask_you(h, me)); mine = True
            else:
                w.m.answer_handoff(h["id"], default_policy(h))
        if mine:
            print("\n   ...the worker carries on from where it stopped (finished actions are never repeated)...")
        w = Worker(RUN, DATA, out_dir, options=OPTS)
        w.run()
        if not shown and w.state.get("checkins", {}).get(eid):
            shown = True
            found = [r for r in w.m.related(eid, "HAS_BARRIER") if r["weight"] >= 0.4]
            say("What the worker now holds about why: " + ("; ".join(
                f"{C.BARRIERS[r['obj']]['label']} (COM-B: {comb_words(C.BARRIERS[r['obj']]['comb'])})" for r in found)
                if found else "nothing it is sure of yet, so it will ask you one short question."))
        show_plan(w, eid, seen)

    ms = w.state.get("measure", {})
    print()
    say(f"The worker ran all {ms.get('week', 0)} simulated weeks, checked progress at weeks 2, 4 and 6, "
        "and answered the Eko team and the other 29 entrepreneurs along the way.")
    print("\n" + "#" * 92)
    say("RESULT for you (simulated):")
    weekly = w.state["measure"]["weekly"]
    peers = [h for h in w.state["holdout"] if w.state["segments"][h]["primary"] == seg]
    if seg == "DISENGAGED":
        rep = w.state["measure"].get("self_reports", {}).get(eid, {})
        say(f"Your check-ins: week 4 back using it: {rep.get('4')}, week 8: {rep.get('8')}.")
    else:
        key, unit = ("sales_inr", "Rs") if seg == "STAGNANT_SALES" else ("repeat_rate", "%")
        mine = [weekly[str(k)][eid][key] for k in range(1, 9)]
        ctrl = [statistics.mean(weekly[str(k)][h][key] for h in peers) for k in range(1, 9)]
        print(f"   week:              " + " ".join(f"{k:>8}" for k in range(1, 9)))
        print(f"   you ({unit}):".ljust(21) + " ".join(f"{x:>8.1f}" for x in mine))
        print(f"   holdout ({unit}):".ljust(21) + " ".join(f"{x:>8.1f}" for x in ctrl))
    for a in w.state["measure"]["adaptations"]:
        if a["eid"] == eid:
            lab = lambda iv: C.INTERVENTIONS[iv]["label"] if iv in C.INTERVENTIONS else iv
            say(a.get("sentence") or (f"At week {a.get('week', 4)} the worker changed your plan: it added '{lab(a['added'])}'"
                + (f" and stopped '{lab(a['dropped'])}'." if a["dropped"] else ".")))
    mp = w.state.get("midpoint_done", {}).get(eid)
    if mp and mp.get("escalated"):
        say(("At week 4 your numbers were behind for the second review in a row" if mp.get("working") is not False else "At week 4 you said it was not working") + " and nothing else on file fitted, so the worker asked an Eko "
            "field agent to visit you instead of guessing.")
    elif mp and not mp.get("added"):
        say("At week 4 the worker kept your plan as it was, based on what you told it.")
    r = w.state["results"]
    say(f"Whole group vs holdout: repeat rate {r['path1_repeat_did_pp']:+} points (goal +5), sales "
        f"{r['path2_sales_did_pct']:+}% (goal +5%), re-adoption {r['path3_readoption_treated']:.0%} vs "
        f"{r['path3_readoption_holdout']:.0%} (goal 35%). Met own target: {r['pooled_met_treated']} treated vs "
        f"{r['pooled_met_holdout']} holdout (p = {r['pooled_fisher_p_one_sided']}).")
    if BRAIN["llm"]:
        u = BRAIN["llm"].usage
        say(f"{BRAIN['llm'].label} use this game: {u['calls']} calls, {u['input_tokens']} input and "
            f"{u['output_tokens']} output tokens, {BRAIN['llm'].cost_note()}.")
    say(f"Everything the worker 'sent' is in {os.path.join(out_dir, RUN, 'outbox.jsonl')}. Nothing real was contacted.")


if __name__ == "__main__":
    main()
