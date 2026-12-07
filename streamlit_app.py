"""Web version of the Eko Growth Worker prototype.

    streamlit run streamlit_app.py

Two pages:
  * Try a check-in: play one synthetic entrepreneur; the worker calls you, codes your answers,
    plans help, asks your OK and runs the 8 simulated weeks. Same engine as play.py.
  * Results: the saved results of the automatic runs (scenarios, 200 simulated worlds, ablation,
    model comparison), read from outputs/.
  * Sample conversations: three recorded games from the interactive version
    (outputs/sample_conversations.json, made by scenarios/sample_conversations.py).
Plain-language explanations shared with the Vercel site are in webapp/explain.py.

Free keyword mode by default. Claude mode is offered only when the site owner has put
ANTHROPIC_API_KEY in the app's secrets; visitors are never asked for a key.
"""
import html
import json
import os

import pandas as pd
import streamlit as st

from webapp import explain as X
from webapp import theme
from webapp.game import Game, playable

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "outputs")

st.set_page_config(page_title="Eko Growth Worker", page_icon="🌱", layout="wide")
theme.apply()


# ---------------------------------------------------------------- Claude mode (owner's key only)
def owner_key():
    try:
        return str(st.secrets.get("ANTHROPIC_API_KEY", "")).strip()
    except Exception:          # no secrets file at all: keyword mode
        return ""


def owner_model():
    try:
        return str(st.secrets.get("EKO_MODEL", "claude-haiku-5-5"))
    except Exception:
        return "claude-haiku-5-5"


def make_brain():
    try:
        import anthropic
        from worker.llm import ClaudeBrain
        return ClaudeBrain(owner_model(), client=anthropic.Anthropic(api_key=owner_key()))
    except Exception as e:
        st.warning(f"Claude mode could not start ({str(e)[:120]}). Using the free keyword mode.")
        return None


@st.cache_data(show_spinner=False)
def people():
    return playable()


# ---------------------------------------------------------------- page: play
def say_worker(g, text, speaker="Assistant"):
    g.events.append({"who": "worker", "text": f"**{speaker}:** {text}"})


def show_events(g):
    render_events(g.events)


def render_events(events):
    for e in events:
        if e["who"] == "you":
            with st.chat_message("user", avatar=":material/person:"):
                st.markdown(e["text"])
        elif e["who"] == "worker":
            with st.chat_message("assistant", avatar=":material/call:"):
                st.markdown(e["text"])
        elif e["who"] == "plan":
            with st.chat_message("assistant", avatar=":material/checklist:"):
                st.markdown(e["text"])
        else:
            st.caption(e["text"])


def free_text_form(key, label, button="Send"):
    with st.form(key, clear_on_submit=True):
        text = st.text_area(label, height=90)
        sent = st.form_submit_button(button, type="primary")
    if sent and not text.strip():
        st.warning("Please type an answer, even a short one.")
        return None
    return text.strip() if sent else None


def claude_conversation(g, h):
    """Claude mode: the model decides each next question. Returns True while it is still running."""
    key = f"claude_out_{h['id']}"
    if key not in st.session_state:
        with st.spinner("Claude is thinking..."):
            st.session_state[key] = g.claude_step(h)
    out = st.session_state[key]
    if out is None:
        return False                       # Claude failed: fall back to keyword mode
    for who, text in g.chat:
        with st.chat_message("user" if who == "entrepreneur" else "assistant",
                             avatar=":material/person:" if who == "entrepreneur" else ":material/call:"):
            st.markdown(text)
    if out.get("reasoning"):
        st.caption(f"Worker's reasoning: {out['reasoning']}")
    if out.get("action") == "finish":
        with st.chat_message("assistant", avatar=":material/call:"):
            st.markdown(out.get("say", ""))
        if st.button("Continue", type="primary"):
            for who, text in g.chat:
                g.events.append({"who": "you" if who == "entrepreneur" else "worker", "text": text})
            say_worker(g, out.get("say", ""))
            del st.session_state[key]
            with st.spinner("The worker is carrying on..."):
                g.claude_finish(h, out)
            st.rerun()
        return True
    reply = free_text_form(f"claude_form_{h['id']}_{len(g.chat)}", f"Answer as {g.me}")
    if reply:
        with st.spinner("Claude is thinking..."):
            st.session_state[key] = g.claude_step(h, reply)
        st.rerun()
    return True


def ask_you(g, h):
    ctx, kind, me = h["ctx"], h["kind"], g.me
    st.divider()

    if kind == "live_checkin":
        st.markdown(f"#### Check-in ({h['channel']}, in {ctx['language']})")
        if g.llm is not None and claude_conversation(g, h):
            return
        extra = (" You have no phone of your own, so it sent an Eko field agent with its questions."
                 if h["speaker"] == "Field agent" else "")
        st.caption(f"The worker starts the conversation.{extra} In a real call this would be spoken in "
                   f"{ctx['language']}. Mention what really gets in the way: time, money, family, fear, "
                   "the network, and so on.")
        question = f"Namaste {me}. {ctx['why_calling']} {ctx['opening']}"
        with st.chat_message("assistant", avatar=":material/call:"):
            st.markdown(f"**{h['speaker']}:** {question}")
        text = free_text_form(f"f_{h['id']}", f"Answer as {me}, in your own words")
        if text:
            say_worker(g, question, h["speaker"])
            g.answer({"transcript": text, "channel": "typed (you)"}, text)
            st.rerun()

    elif kind == "live_confirm":
        lines = "\n".join(f"- {u['label']}  \n  *COM-B code {u['comb']}: {u['comb_name']}*" for u in ctx["understood"])
        question = f"Let me check I understood you. What I heard:\n\n{lines}\n\nIs that right?"
        with st.chat_message("assistant", avatar=":material/call:"):
            st.markdown(question)
        c1, c2 = st.columns(2)
        if c1.button("Yes, that's right", type="primary", width="stretch"):
            say_worker(g, question)
            g.answer({"correct": True}, "Yes")
            st.rerun()
        if c2.button("No, that's wrong", width="stretch"):
            say_worker(g, question)
            g.answer({"correct": False}, "No")
            say_worker(g, "Thank you for correcting me. I will ask one short question instead of guessing.")
            st.rerun()

    elif kind == "clarify":
        question = ("I am not sure I understood why. Which of these is closest to your situation? "
                    "(On a real call you would press the number on the keypad.)")
        with st.chat_message("assistant", avatar=":material/call:"):
            st.markdown(question)
        opts = ctx["options"]
        with st.form(f"f_{h['id']}"):
            picks = st.multiselect("Pick one or two", list(opts), format_func=lambda k: f"{k}. {opts[k]}",
                                   max_selections=2)
            sent = st.form_submit_button("Send", type="primary")
        if sent:
            if not picks:
                st.warning("Please pick at least one.")
            else:
                say_worker(g, question + "\n\n" + "\n".join(f"{k}. {v}" for k, v in opts.items()))
                g.answer({"choices": picks, "channel": "keypad (you)"}, "Pressed " + " and ".join(picks))
                st.rerun()

    elif kind == "approval":
        d = ctx["draft"]
        st.markdown(f"#### Voice note to you ({d.get('language', '')})")
        st.caption("The worker wants your OK before anything reaches your customers.")
        body = f"**Message to you:** {d['text']}"
        if d.get("customer_draft"):
            body += f"\n\n**Draft for customers:** {d['customer_draft']}"
        body += f"\n\n**Why it suggests this:** {ctx['why']}"
        with st.chat_message("assistant", avatar=":material/call:"):
            st.markdown(body)
        choice = st.radio("Your answer", ["Approve", "Approve with my own wording", "Decline"], horizontal=True,
                          key=f"r_{h['id']}")
        with st.form(f"f_{h['id']}"):
            extra = ""
            if choice == "Approve with my own wording":
                extra = st.text_area("Type the message you want to send instead")
            elif choice == "Decline":
                extra = st.text_input("Why not? (one line)")
            sent = st.form_submit_button("Send answer", type="primary")
        if sent:
            say_worker(g, body)
            if choice == "Approve":
                g.answer({"decision": "approve"}, "Approve")
            elif choice == "Decline":
                g.answer({"decision": "decline", "reason": extra}, f"Decline: {extra}" if extra else "Decline")
            else:
                g.answer({"decision": "approve", "edited_text": extra}, f"Approve, but send this instead: {extra}")
            st.rerun()

    elif kind == "live_midpoint":
        st.markdown("#### Week-4 follow-up")
        st.info(ctx["progress"])
        if g.llm is not None and claude_conversation(g, h):
            return
        question = "How is the help going? Have you been able to try it? What got in the way?"
        with st.chat_message("assistant", avatar=":material/call:"):
            st.markdown(f"**Assistant:** {question}")
        with st.form(f"f_{h['id']}"):
            text = st.text_area(f"Answer as {me}", height=90)
            working = st.radio("Is it helping so far?", ["Yes", "No"], horizontal=True)
            sent = st.form_submit_button("Send", type="primary")
        if sent:
            say_worker(g, f"Week-4 follow-up. {ctx['progress']} {question}")
            g.answer({"transcript": text.strip(), "working": working == "Yes"},
                     f"{text.strip()}  \n*Is it helping? {working}*" if text.strip() else f"*Is it helping? {working}*")
            st.rerun()

    else:
        g.answer({"ack": True})
        st.rerun()


def show_result(g):
    st.divider()
    r = g.result()
    st.markdown(f'<div class="eko-done"><span class="eko-dot"></span>The worker ran all {r["weeks"]} simulated '
                'weeks, checked progress at week 4, and answered the Eko team and the other 29 entrepreneurs '
                'along the way.</div>', unsafe_allow_html=True)
    st.markdown("### Your result (simulated)")
    if r.get("series"):
        df = pd.DataFrame(r["series"]).set_index("week")
        st.caption(r["unit"] + " each week: you vs the average of people on your path in the holdout group "
                   "(who got no help).")
        st.line_chart(df, color=theme.CHART_COLORS)
    for line in r["lines"]:
        st.markdown(f"- {line}")
    if r.get("group"):
        st.markdown(f"**{r['group']}**")
    if r["outbox"]:
        with st.expander("Everything the worker 'sent' (nothing real was contacted)"):
            st.download_button("Download outbox.jsonl", r["outbox"], file_name="outbox.jsonl")
            rows = [json.loads(l) for l in r["outbox"].splitlines() if l.strip()]
            mine = [x for x in rows if json.dumps(x).find(f'"{g.eid}"') >= 0]
            st.json(mine[:50] if mine else rows[:50], expanded=False)


def show_activity(g):
    """The worker's side of the game, read from its memory after every step. All simulated."""
    a = g.activity()
    st.markdown('<span class="eko-chip"><span class="eko-dot"></span>Live · simulated</span>', unsafe_allow_html=True)
    st.markdown("### Worker activity")
    st.caption(f"Simulated week {a['week']} of 8. Nothing real is sent: every 'sent' action is written to a "
               "local outbox file, and the Eko team's answers come from simulated people.")

    with st.expander(f"Plan ({len(a['plan'])})", expanded=True):
        if a["plan_note"]:
            st.caption(f"Note: {a['plan_note']}")
        if not a["plan"]:
            st.caption("No plan yet: the worker first needs to know why.")
        elif any(it.get("east") for it in a["plan"]):
            st.caption("EAST: how each message is shaped (Easy, Attractive, Social, Timely).")
        for it in a["plan"]:
            east = f" · EAST: {it['east']}" if it.get("east") else ""
            st.markdown(f"- {it['label']}  \n  *{it['status']}{', by ' + it['channel'].replace('_', ' ') if it['channel'] else ''}{east}*")

    with st.expander(f"Permission checks ({len(a['checks'])})", expanded=True):
        st.caption("Every action goes through the permission guard first. Low-risk tools run on their own, "
                   "anything that reaches customers needs your OK, and forbidden tools (credit, prices, "
                   "rewards, exporting contacts) are always blocked.")
        if not a["checks"]:
            st.caption("None yet.")
        rows = "".join(
            f'<div class="eko-row"><span class="eko-badge eko-{html.escape(c["outcome"])}">{html.escape(c["outcome"])}</span>'
            f'<div>{html.escape(c["tool"])}<br><small>{html.escape(c["reason"])} · permission level '
            f'{html.escape(c["tier"].replace("_", " ").lower())}</small></div></div>' for c in a["checks"])
        if rows:
            st.markdown(rows, unsafe_allow_html=True)

    with st.expander(f"Approval requests ({len(a['approvals'])})", expanded=True):
        if not a["approvals"]:
            st.caption("None yet.")
        for x in a["approvals"]:
            ans = x["answer"] if x["status"] == "answered" else "waiting for an answer"
            st.markdown(f"- {x['question']}  \n  *asked: {x['who']} · answer: {ans}*")

    with st.expander(f"Actions carried out, simulated ({len(a['sent'])})", expanded=True):
        if not a["sent"]:
            st.caption("None yet.")
        for x in a["sent"]:
            st.markdown(f"- **{x['what']}**  \n  *{x['tool']} · by {x['channel'].replace('_', ' ')} (written to the outbox)*")
            if x["text"]:
                st.caption(f"Message: {x['text']}")
            if x["customer_draft"]:
                st.caption(f"Draft for customers: {x['customer_draft']}")

    with st.expander(f"Handoffs to the Eko team ({len(a['eko'])})", expanded=bool(a["eko"])):
        st.caption("Questions the worker passed to a person at Eko instead of acting itself. "
                   "Answers are simulated.")
        if not a["eko"]:
            st.caption("None yet.")
        for x in a["eko"]:
            ans = x["answer"] if x["status"] == "answered" else "waiting"
            st.markdown(f"- {x['question']}  \n  *{x['kind'].replace('_', ' ')} · {ans}*")


def page_play():
    theme.hero("Try a check-in",
               "You play one synthetic micro-entrepreneur. The AI worker noticed something in your records and "
               "calls you. Answer in your own words. It codes your reasons with COM-B, picks help that fits, asks "
               "your OK before anything reaches your customers, and runs 8 simulated weeks. Simulated people "
               "answer for the other 29 entrepreneurs and the Eko team.")

    g = st.session_state.get("game")
    if g is None:
        with st.expander("What is this interactive version? (read this first)", expanded=True):
            st.markdown(X.INTERACTIVE)
        ps = people()
        label = {p["id"]: f"{p['id']}  {p['name']}: {p['business']} ({p['path']})" for p in ps}
        ids = [p["id"] for p in ps]
        eid = st.selectbox("Who do you want to play?", ids, index=ids.index("P09") if "P09" in ids else 0,
                           format_func=lambda k: label[k])
        use_claude = False
        if owner_key():
            use_claude = st.toggle("Let Claude run the conversation", value=False,
                                   help="Claude decides what to ask next, codes your reasons and words the help. "
                                        "The rules still decide what is allowed.")
        else:
            st.caption("Running in the free keyword mode. It misses many free-text answers, so expect a "
                       "multiple-choice question when it is not sure.")
        if st.button("Start the check-in", type="primary"):
            with st.spinner("The worker is reading everyone's records..."):
                st.session_state.game = Game(eid, make_brain() if use_claude else None)
            st.rerun()
        return

    with st.container(border=True):
        st.markdown(g.intro["who"])
        st.markdown(f"**What the worker saw in your last 12 weeks:** {g.intro['saw']}  \n"
                    f"**So it put you on:** {g.intro['path']}")
        st.caption(f"The worker's goal: {g.intro['goal']}")
        if g.llm is not None:
            st.caption(f"Claude mode on ({g.llm.model}). The rules still decide what is allowed.")
    if st.button("Start over with someone else"):
        g.cleanup()
        for k in [k for k in st.session_state if k.startswith("claude_out_")]:
            del st.session_state[k]
        del st.session_state["game"]
        st.rerun()

    left, right = st.columns([3, 2], gap="large")
    with right:
        with st.container(border=True, key="activity"):
            show_activity(g)
    with left:
        show_events(g)
        if g.finished:
            show_result(g)
        else:
            h = g.current()
            if h is None:
                with st.spinner("The worker is carrying on..."):
                    g.advance()
                st.rerun()
            ask_you(g, h)


# ---------------------------------------------------------------- page: results
def load(name):
    p = os.path.join(OUT, name)
    if not os.path.exists(p):
        return None
    with open(p, encoding="utf-8") as f:
        return json.load(f) if name.endswith(".json") else f.read()


def legend(cols):
    st.markdown("**What the columns mean**\n\n" + "\n".join(f"- **{name}**: {help_}" for _, name, help_ in cols))


def page_results():
    theme.hero("Results of the automatic runs",
               "Saved results produced by run_all.sh on synthetic data. The worker runs on its own, simulated "
               "people answer its questions, and its effect is measured against a holdout group of 6 people "
               "picked at random.", chip="Reproducible · synthetic data")
    st.info(X.RESULTS_INTRO)
    with st.container(border=True):
        st.markdown(X.AUTOMATIC_RUNS)

    sr = load("scenario_results.md")
    if sr:
        st.header("One normal run and three runs with trouble added")
        st.markdown(X.SCENARIOS_INTRO)
        with st.expander("All the numbers for the four runs", expanded=False):
            st.markdown(sr.split("\n", 1)[1] if sr.startswith("#") else sr)

    mw = load("many_worlds.json")
    if mw:
        b = mw["base"]
        n = b["worlds"]
        st.header(f"Across {n} simulated worlds")
        st.markdown(X.WORLDS_INTRO)
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Sales target met", X.pct1(b["share_goal_sales"]),
                  help=f"{round(b['share_goal_sales'] * n)} of {n} worlds. Mean lift {b['sales_did_mean_pct']}% (target 5%)")
        c2.metric("Repeat target met", X.pct1(b["share_goal_repeat"]),
                  help=f"{round(b['share_goal_repeat'] * n)} of {n} worlds. Mean lift {b['repeat_did_mean_pp']} points (target 5)")
        c3.metric("Re-adoption target met", X.pct1(b["share_goal_readoption"]),
                  help=f"{round(b['share_goal_readoption'] * n)} of {n} worlds. Mean {b['readoption_treated_mean']:.0%} "
                       f"treated vs {b['readoption_holdout_mean']:.0%} holdout (target 35%)")
        c4.metric("Pooled test significant", X.pct1(b["share_pooled_significant"]),
                  help=f"{round(b['share_pooled_significant'] * n)} of {n} worlds: more helped people than holdout "
                       "people met their own target, by a margin unlikely to be chance")
        st.caption(f"Share of the {n} worlds in which each target was met. Hover over a number for the count.")

    md = load("many_worlds.md")
    if md:
        with st.expander("Sensitivity sweeps (how the results change with the assumed effect sizes)"):
            st.markdown(X.SWEEPS_INTRO)
            st.markdown(md.split("\n", 1)[1] if md.startswith("#") else md)

    ab = load("ablation.json")
    if ab:
        st.header("Ablation: which parts of the worker matter")
        st.markdown(X.ABLATION_INTRO)
        t = X.tables(ab, None)["ablation"]
        st.table(pd.DataFrame(t["rows"], columns=t["head"]).set_index("Version"))   # st.table wraps long text
        legend(X.ABLATION_COLS)
        st.markdown(X.ABLATION_TAKEAWAYS)

    mc = load("model_comparison.json")
    if mc:
        st.header("Reading reasons from interview text: methods compared")
        st.markdown(X.METHODS_INTRO)
        t = X.tables(None, mc)["methods"]
        st.table(pd.DataFrame(t["rows"], columns=t["head"]).set_index("Method"))   # st.table wraps long text
        legend(X.METHODS_COLS)
        st.markdown(X.METHODS_TAKEAWAYS)


def page_samples():
    theme.hero("Sample conversations",
               "Three full check-ins recorded from the interactive version, with answers written in advance.",
               chip="Recorded · synthetic people")
    st.markdown(X.SAMPLES_INTRO)
    st.markdown(X.COMB_EAST)
    samples = load("sample_conversations.json") or []
    if not samples:
        st.warning("No samples saved yet. Run python scenarios/sample_conversations.py.")
    for i, smp in enumerate(samples):
        with st.expander(smp["title"], expanded=(i == 0)):
            st.caption(f"What it shows: {smp['shows']}")
            with st.container(border=True):
                st.markdown(smp["intro"]["who"])
                st.markdown(f"**What the worker saw in the last 12 weeks:** {smp['intro']['saw']}  \n"
                            f"**So it chose:** {smp['intro']['path']}")
            render_events(smp["events"])
            a = smp["activity"]
            if a["eko"]:
                st.markdown("**Passed to the Eko team (answers simulated):**\n\n"
                            + "\n".join(f"- {x['question']}" for x in a["eko"]))
            st.markdown("**How it ended (simulated):**\n\n" + "\n".join(f"- {l}" for l in smp["result"]["lines"]))
            if smp["result"].get("group"):
                st.caption(smp["result"]["group"])


def page_about():
    theme.hero("About the prototype", "How the Eko Growth Worker is built, how to run it, and what it found.",
               chip="Prototype · version 2")
    readme = os.path.join(HERE, "README.md")
    text = open(readme, encoding="utf-8").read()
    st.markdown(text.split("\n", 1)[1] if text.startswith("# ") else text)


pages = {"Try a check-in": page_play, "Results": page_results, "Sample conversations": page_samples,
         "About the prototype": page_about}
with st.sidebar:
    st.markdown("## Eko")
    st.markdown("**Growth Worker**")
    st.caption("A prototype AI worker for 30 synthetic micro-entrepreneurs. All data is synthetic.")
    choice = st.radio("Go to", list(pages), label_visibility="collapsed")
pages[choice]()
