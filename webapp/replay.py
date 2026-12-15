"""A stateless way to play the check-in game, for hosts such as Vercel.

The Streamlit app keeps one Game object alive between clicks. A serverless host cannot: each
request may run on a different machine with an empty /tmp. So here the browser keeps the game
as plain data, {"eid": "P09", "answers": [...]}, and sends it with every request. The server
rebuilds the game from scratch, replays the answers in order (the worker is deterministic, so
the same answers always give the same game), and returns what the page should show next.
A whole game replays in about a second.

Each answer is a small dict tagged with the kind of question it answers:
    {"kind": "live_checkin", "text": "..."}
    {"kind": "live_confirm", "correct": true}
    {"kind": "clarify", "choices": ["1", "3"]}       ("0" means "none of these")
    {"kind": "approval", "choice": "reply" | "approve" | "edit" | "decline", "text": "..."}
                                                     ("reply" = your own words, read by the offline stand-in)
    {"kind": "live_midpoint", "text": "...", "working": true}
    {"kind": "live_midpoint", "text": "...", "working": false, "pick": "2"}
                                                     (offline week 4: the numbered option she chose, "0" = none)
    {"kind": "chat", "text": "..."}                  (Gemini mode: her next line in a model-led conversation)
    {"kind": "chat_continue"}                        (Gemini mode: "Continue" after the model ends the call)

Each response also carries g.activity(), the Worker activity panel (all simulated).

Gemini mode (added 14 Dec 2026): {"mode": "gemini", "tape": [...]} as well. Gemini, through the site
owner's GEMINI_API_KEY, runs the conversation and reads the answers, as in the Streamlit app; every
model answer is kept on the tape (webapp/tape.py), which the response returns and the browser sends
back, so earlier turns are replayed, not asked again. With no key the game runs in offline mode and
says so. The worker's logic and the words the page shows are the same as in streamlit_app.py.
"""
import os

from .game import Game, playable    # noqa: F401  (playable is re-exported for the API)
from .tape import Tape, TapeError
from worker.llm import plain_words
from . import render, trail

MAX_TEXT = 2000
MAX_ANSWERS = 40


class ReplayError(ValueError):
    """The answers sent do not fit the game (old or edited data): the page should start over."""


def gemini_available():
    from worker.llm_tasks import gemini_key
    return bool(gemini_key())


def gemini_model():
    from worker.llm_tasks import DEFAULT_MODELS
    return os.environ.get("EKO_GEMINI_MODEL", "").strip() or os.environ.get("GEMINI_MODEL", "").strip() \
        or DEFAULT_MODELS["gemini"]


def _gemini(tape_entries):
    """(brain, reader, tape): GeminiBrain and the answer reader, both answered from one shared tape."""
    from worker.gemini_rest import GeminiREST
    from worker.llm import GeminiBrain
    from worker.llm_tasks import WithFallback, _mock
    model = gemini_model()
    tape = Tape(tape_entries, lambda: GeminiREST(model), model)
    brain = GeminiBrain(client=object())          # same prompts, critic and rules; the tape answers
    brain.cli, brain.model, brain.usage = tape, tape.model, tape.usage
    return brain, WithFallback(tape, _mock()), tape


def _say(g, text, speaker="Assistant"):
    g.events.append({"who": "worker", "text": f"**{speaker}:** {text}"})


def _clean(text):
    return str(text or "").strip()[:MAX_TEXT]


def _settle(g, conv):
    """Carry on until the player has a real question waiting, or the game is over. In Gemini mode a
    check-in or week-4 call starts with the model's first turn (kept in conv[hid])."""
    for _ in range(200):
        if g.finished:
            return None
        h = g.current()
        if h is None:
            g.advance()
        elif h["kind"] in ("live_checkin", "live_midpoint") and g.llm is not None:
            if h["id"] not in conv:
                conv[h["id"]] = g.claude_step(h)       # None: the model failed and the game is now offline
            if conv[h["id"]] is not None:
                h["chat"] = True
            return h
        elif h["kind"] in ("live_checkin", "live_confirm", "clarify", "approval", "live_midpoint"):
            return h
        else:
            g.answer({"ack": True})
    raise ReplayError("The game did not settle.")


def _confirm_text(ctx):
    lines = "\n".join(f"- {u['label']}  \n  *COM-B: {trail.comb_words(u['comb'])}, meaning {trail.COMB[u['comb']][2]}*" for u in ctx["understood"])
    return f"Let me check I understood you. What I heard:\n\n{lines}\n\nIs that right?"


CLARIFY_Q = ("I am not sure I understood why. Which of these is closest to your situation? "
             "(On a real call you would press the number on the keypad.)")
MIDPOINT_Q = "How is the help going? Have you been able to try it? What got in the way?"


def _approval_body(ctx):
    d = ctx["draft"]
    body = f"**Message to you:** {d['text']}"
    if d.get("customer_draft"):
        body += f"\n\n**Draft for customers:** {d['customer_draft']}"
    return body + f"\n\n**Why it suggests this:** {ctx['why']}"


def _apply_chat(g, h, a, conv):
    """One click in a model-led conversation, exactly as streamlit_app.claude_conversation does it."""
    out = conv[h["id"]]
    if a.get("kind") == "chat_continue":
        if out.get("action") != "finish":
            raise ReplayError("The conversation has not ended yet.")
        for who, text in g.chat:
            g.events.append({"who": "you" if who == "entrepreneur" else "worker", "text": text})
        _say(g, out.get("say", ""))
        del conv[h["id"]]
        g.claude_finish(h, out)
    elif a.get("kind") == "chat":
        text = _clean(a.get("text"))
        if not text or out.get("action") == "finish":
            raise ReplayError("Empty or late chat answer.")
        conv[h["id"]] = g.claude_step(h, text)
        if conv[h["id"]] is None:                    # the model failed mid-call: carry on offline
            del conv[h["id"]]
    else:
        raise ReplayError(f"Expected a chat answer, got {a!r:.80}.")


def _apply(g, h, a, conv):
    """Apply one answer, exactly as the Streamlit page does for the same click."""
    kind, ctx, me = h["kind"], h["ctx"], g.me
    if h.get("chat"):
        if not isinstance(a, dict):
            raise ReplayError("Bad answer.")
        return _apply_chat(g, h, a, conv)
    if not isinstance(a, dict) or a.get("kind") != kind:
        raise ReplayError(f"Expected an answer to '{kind}', got {a!r:.80}.")

    if kind == "live_checkin":
        text = _clean(a.get("text"))
        if not text:
            raise ReplayError("Empty check-in answer.")
        _say(g, f"Namaste {me}. {ctx['why_calling']} {ctx['opening']}", h["speaker"])
        g.answer({"transcript": text, "channel": "typed (you)"}, text)

    elif kind == "live_confirm":
        q = _confirm_text(ctx)
        _say(g, q)
        if a.get("correct"):
            g.answer({"correct": True}, "Yes")
        else:
            g.answer({"correct": False}, "No")
            _say(g, "Thank you for correcting me. I will ask one short question instead of guessing.")

    elif kind == "clarify":
        opts = ctx["options"]
        picks = [str(p) for p in (a.get("choices") or []) if str(p) in opts][:2]
        if not picks:
            raise ReplayError("No valid choice picked.")
        _say(g, g.clarify_lead(ctx) + "\n\n" + "\n".join(f"{k}. {v}" for k, v in opts.items()))
        g.answer({"choices": picks, "channel": "keypad (you)"}, "Pressed " + " and ".join(picks))

    elif kind == "approval":
        body = _approval_body(ctx)
        _say(g, body)
        choice, extra = a.get("choice"), _clean(a.get("text"))
        if choice == "reply":
            if not extra:
                raise ReplayError("Empty reply.")
            g.reply_to_approval(extra)
        elif choice == "approve":
            g.answer({"decision": "approve"}, "Approve")
        elif choice == "decline":
            g.answer({"decision": "decline", "reason": extra}, f"Decline: {extra}" if extra else "Decline")
        elif choice == "edit":
            g.answer({"decision": "approve", "edited_text": extra}, f"Approve, but send this instead: {extra}")
        else:
            raise ReplayError("Unknown approval choice.")

    elif kind == "live_midpoint":
        text, working = _clean(a.get("text")), bool(a.get("working"))
        pick = a.get("pick")
        _say(g, f"Week-4 follow-up. {ctx['progress']} {MIDPOINT_Q}")
        g.answer_midpoint(text, working, None if pick is None else str(pick)[:2])


def _question(g, h, conv):
    """What the page needs to show the waiting question."""
    kind, ctx, me = h["kind"], h["ctx"], g.me
    q = {"kind": kind}
    if h.get("chat"):
        out = conv[h["id"]]
        title = (f"Check-in ({h['channel']}, in {ctx['language']})" if kind == "live_checkin"
                 else "Week-4 follow-up")
        return {"kind": "chat", "title": title, "info": ctx.get("progress") if kind == "live_midpoint" else None,
                "chat": [{"who": "you" if who == "entrepreneur" else "worker", "text": t} for who, t in g.chat],
                "reasoning": plain_words(out.get("reasoning", "")), "finish": out.get("action") == "finish",
                "say": out.get("say", "") if out.get("action") == "finish" else "",
                "label": f"Answer as {me}", "by": g.llm.label}
    if kind == "live_checkin":
        extra = (" You have no phone of your own, so it sent an Eko field agent with its questions."
                 if h["speaker"] == "Field agent" else "")
        q.update(title=f"Check-in ({h['channel']}, in {ctx['language']})",
                 hint=f"The worker starts the conversation.{extra} In a real call this would be spoken in "
                      f"{ctx['language']}. Mention what really gets in the way: time, money, family, fear, "
                      "the network, and so on.",
                 say=f"**{h['speaker']}:** Namaste {me}. {ctx['why_calling']} {ctx['opening']}",
                 label=f"Answer as {me}, in your own words")
    elif kind == "live_confirm":
        q.update(say=_confirm_text(ctx))
    elif kind == "clarify":
        q.update(say=g.clarify_lead(ctx), options=ctx["options"])
    elif kind == "approval":
        d = ctx["draft"]
        q.update(title=f"Voice note to you ({d.get('language', '')})",
                 hint="The worker wants your OK before anything reaches your customers.",
                 say=_approval_body(ctx),
                 # 15 Dec 2026: the same parts, separately, so the page can show the customer message on a phone.
                 draft={"to_you": d.get("text", ""), "customers": d.get("customer_draft", ""),
                        "why": ctx.get("why", ""), "language": d.get("language", "")})
    elif kind == "live_midpoint":
        q.update(title="Week-4 follow-up", info=ctx["progress"], say=f"**Assistant:** {MIDPOINT_Q}",
                 label=f"Answer as {me}", menu=g.midpoint_menu(ctx),
                 options={str(i): o["label"] for i, o in enumerate(ctx.get("options") or [], 1)})
    return q


def play(eid, answers, mode="offline", tape=None):
    """Rebuild the game for `eid`, replay `answers`, and return everything the page shows."""
    if not isinstance(answers, list) or len(answers) > MAX_ANSWERS:
        raise ReplayError("Bad answers list.")
    if eid not in {p["id"] for p in people()}:
        raise ReplayError(f"Unknown or unplayable person {eid!r:.20}.")
    note = ""
    brain = reader = t = None
    if mode == "gemini":
        if gemini_available():
            try:
                brain, reader, t = _gemini(tape or [])
            except TapeError as e:
                raise ReplayError(str(e))
        else:
            note = ("Gemini is not switched on for this site (the owner has not set GEMINI_API_KEY), so this game "
                    "runs in offline mode: the built-in stand-in reads your answers, not a real language model.")
    g = Game(eid, brain, reader=reader)
    conv = {}
    try:
        for a in answers:
            h = _settle(g, conv)
            if h is None:
                raise ReplayError("The game was already over.")
            _apply(g, h, a, conv)
        h = _settle(g, conv)
        out = {"eid": eid, "me": g.me, "intro": g.intro, "events": g.events, "finished": g.finished,
               "question": _question(g, h, conv) if h is not None else None, "activity": _activity(g),
               "mode": "gemini" if t is not None else "offline", "note": note,
               "reader": g.reader_name(), "model_on": g.llm is not None}
        if t is not None:
            out["tape"] = t.entries
            out["model"] = t.model
        if g.finished:
            r = g.result()
            outbox = r.pop("outbox", "")
            rows = [line for line in outbox.splitlines() if line.strip()]
            mine = [line for line in rows if f'"{eid}"' in line]
            r["outbox"] = "\n".join(rows) + ("\n" if rows else "")
            r["outbox_mine"] = (mine or rows)[:50]
            out["result"] = r
        return out
    finally:
        g.cleanup()


def _activity(g):
    """The activity panel's data, plus its decision trail, action list and memory as HTML (webapp/render.py),
    so the Vercel page shows exactly what the Streamlit page shows (14 Dec 2026)."""
    a = g.activity()
    a["html"] = {"why": render.trail_html(a["trail"], a["modes"]), "legend": render.legend(a["modes"], compact=True),
                 "did": render.actions_html(a["actions"], a["modes"]), "memory": render.memory_html(a["memory"])}
    for k in ("trail", "memory"):          # already in the HTML; keeps each answer small
        a.pop(k, None)
    return a


_PEOPLE = None


def people():
    """Playable people, computed once per server process."""
    global _PEOPLE
    if _PEOPLE is None:
        _PEOPLE = playable()
    return _PEOPLE
