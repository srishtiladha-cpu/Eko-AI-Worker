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

Each response also carries g.activity(), the Worker activity panel (all simulated).
Keyword mode only. The worker's logic and the words the page shows are the same as in
streamlit_app.py.
"""
from .game import Game, playable    # noqa: F401  (playable is re-exported for the API)

MAX_TEXT = 2000
MAX_ANSWERS = 40


class ReplayError(ValueError):
    """The answers sent do not fit the game (old or edited data): the page should start over."""


def _say(g, text, speaker="Assistant"):
    g.events.append({"who": "worker", "text": f"**{speaker}:** {text}"})


def _clean(text):
    return str(text or "").strip()[:MAX_TEXT]


def _settle(g):
    """Carry on until the player has a real question waiting, or the game is over."""
    for _ in range(200):
        if g.finished:
            return None
        h = g.current()
        if h is None:
            g.advance()
        elif h["kind"] in ("live_checkin", "live_confirm", "clarify", "approval", "live_midpoint"):
            return h
        else:
            g.answer({"ack": True})
    raise ReplayError("The game did not settle.")


def _confirm_text(ctx):
    lines = "\n".join(f"- {u['label']}  \n  *COM-B code {u['comb']}: {u['comb_name']}*" for u in ctx["understood"])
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


def _apply(g, h, a):
    """Apply one answer, exactly as the Streamlit page does for the same click."""
    kind, ctx, me = h["kind"], h["ctx"], g.me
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
        _say(g, CLARIFY_Q + "\n\n" + "\n".join(f"{k}. {v}" for k, v in opts.items()))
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
        _say(g, f"Week-4 follow-up. {ctx['progress']} {MIDPOINT_Q}")
        g.answer({"transcript": text, "working": working},
                 f"{text}  \n*Is it helping? {'Yes' if working else 'No'}*" if text
                 else f"*Is it helping? {'Yes' if working else 'No'}*")


def _question(g, h):
    """What the page needs to show the waiting question."""
    kind, ctx, me = h["kind"], h["ctx"], g.me
    q = {"kind": kind}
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
        q.update(say=CLARIFY_Q, options=ctx["options"])
    elif kind == "approval":
        q.update(title=f"Voice note to you ({ctx['draft'].get('language', '')})",
                 hint="The worker wants your OK before anything reaches your customers.",
                 say=_approval_body(ctx))
    elif kind == "live_midpoint":
        q.update(title="Week-4 follow-up", info=ctx["progress"], say=f"**Assistant:** {MIDPOINT_Q}",
                 label=f"Answer as {me}")
    return q


def play(eid, answers):
    """Rebuild the game for `eid`, replay `answers`, and return everything the page shows."""
    if not isinstance(answers, list) or len(answers) > MAX_ANSWERS:
        raise ReplayError("Bad answers list.")
    if eid not in {p["id"] for p in people()}:
        raise ReplayError(f"Unknown or unplayable person {eid!r:.20}.")
    g = Game(eid)
    try:
        for a in answers:
            h = _settle(g)
            if h is None:
                raise ReplayError("The game was already over.")
            _apply(g, h, a)
        h = _settle(g)
        out = {"eid": eid, "me": g.me, "intro": g.intro, "events": g.events, "finished": g.finished,
               "question": _question(g, h) if h is not None else None, "activity": g.activity()}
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


_PEOPLE = None


def people():
    """Playable people, computed once per server process."""
    global _PEOPLE
    if _PEOPLE is None:
        _PEOPLE = playable()
    return _PEOPLE
