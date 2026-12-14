"""Web version of the Eko Growth Worker prototype.

    streamlit run streamlit_app.py

Two pages:
  * Try a check-in: play one synthetic entrepreneur; the worker calls you, codes your answers,
    plans help, asks your OK and runs the 8 simulated weeks. Same engine as play.py.
  * Results: the saved results of the automatic runs (scenarios, 200 simulated worlds, ablation,
    model comparison), read from outputs/.

Who reads your answers (12 Dec 2026): the offline stand-in by default, or Claude with NO API key
when Claude Code is installed and signed in on the computer running this app (EKO_LLM=claude-cli, or
pick it on the page). That works on your own laptop, not on Streamlit Cloud. "Let Claude run the whole
conversation" is offered with Claude Code, or when the site owner has put ANTHROPIC_API_KEY in the
app's secrets; visitors are never asked for a key.
"""
import html
import json
import os

import pandas as pd
import streamlit as st

from webapp import render, theme, trail
from webapp.game import Game, playable
from worker.llm_tasks import ClaudeCLI, claude_cli_available, make_llm
from worker.llm import plain_words

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "outputs")

st.set_page_config(page_title="Eko Growth Worker", page_icon="🌱", layout="wide")
theme.apply()


# ---------------------------------------------------------------- model mode (owner's key only)
def gemini_owner_key():
    """Gemini (added 14 Dec 2026): GEMINI_API_KEY in the environment or the app's secrets."""
    return setting("GEMINI_API_KEY", "").strip()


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


def setting(name, default=""):
    v = os.environ.get(name)
    if v:
        return v
    try:
        return str(st.secrets.get(name, default))
    except Exception:
        return default


READERS = {"mock": "Offline stand-in (built in, works everywhere; not a real language model)",
           "claude-cli": "Claude, through Claude Code signed in on this computer (no API key)",
           "gemini": "Google Gemini (the site owner's free Gemini API key)"}


def make_reader(reader):
    if reader == "gemini":
        from worker.llm_tasks import GeminiJSON, WithFallback
        try:
            return WithFallback(GeminiJSON(setting("EKO_GEMINI_MODEL", "") or None, api_key=gemini_owner_key()),
                                make_llm("mock"))
        except Exception as e:
            st.warning(f"Gemini could not start ({str(e)[:120]}). The offline stand-in reads your answers.")
            return make_llm("mock")
    return make_llm(reader)


def make_brain(reader=None):
    if reader == "gemini" or (gemini_owner_key() and not owner_key() and not claude_cli_available()):
        try:
            from worker.llm import GeminiBrain
            return GeminiBrain(setting("EKO_GEMINI_MODEL", "") or None, api_key=gemini_owner_key())
        except Exception as e:
            st.warning(f"Gemini mode could not start ({str(e)[:120]}). Using the free keyword mode.")
            return None
    try:
        from worker.llm import ClaudeBrain
        if not owner_key() and claude_cli_available():
            return ClaudeBrain(cli=ClaudeCLI())        # keyless: the computer's Claude Code login
        import anthropic
        return ClaudeBrain(owner_model(), client=anthropic.Anthropic(api_key=owner_key()))
    except Exception as e:
        st.warning(f"Claude mode could not start ({str(e)[:120]}). Using the free keyword mode.")
        return None


@st.cache_data(show_spinner=False)
def people():
    return playable()


# ---------------------------------------------------------------- page: play
def lines_md(text):
    """Keep a numbered list of options as separate lines, numbered as written (0 = none of these)."""
    import re as _re
    return "  \n".join(_re.sub(r"^(\d+)\. ", r"\1\\. ", ln) for ln in (text or "").split("\n"))


def say_worker(g, text, speaker="Assistant"):
    g.events.append({"who": "worker", "text": f"**{speaker}:** {text}"})


def show_events(g):
    for e in g.events:
        if e["who"] == "you":
            with st.chat_message("user", avatar=":material/person:"):
                st.markdown(e["text"])
        elif e["who"] == "worker":
            with st.chat_message("assistant", avatar=":material/call:"):
                st.markdown(lines_md(e["text"]) if "0. None of these" in e["text"] else e["text"])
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
        with st.spinner(f"{g.llm.label} is thinking..."):
            st.session_state[key] = g.claude_step(h)
    out = st.session_state[key]
    if out is None:
        return False                       # Claude failed: fall back to keyword mode
    for who, text in g.chat:
        with st.chat_message("user" if who == "entrepreneur" else "assistant",
                             avatar=":material/person:" if who == "entrepreneur" else ":material/call:"):
            st.markdown(lines_md(text))
    if out.get("reasoning"):
        st.caption(f"Worker's reasoning: {plain_words(out['reasoning'])}")
    if out.get("action") == "finish":
        with st.chat_message("assistant", avatar=":material/call:"):
            st.markdown(lines_md(out.get("say", "")))
        if st.button("Continue", type="primary"):
            for who, text in g.chat:
                g.events.append({"who": "you" if who == "entrepreneur" else "worker", "text": text})
            say_worker(g, lines_md(out.get("say", "")))
            del st.session_state[key]
            with st.spinner("The worker is carrying on..."):
                g.claude_finish(h, out)
            st.rerun()
        return True
    reply = free_text_form(f"claude_form_{h['id']}_{len(g.chat)}", f"Answer as {g.me}")
    if reply:
        with st.spinner(f"{g.llm.label} is thinking..."):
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
        lines = "\n".join(f"- {u['label']}  \n  *COM-B: {trail.comb_words(u['comb'])}, meaning {trail.COMB[u['comb']][2]}*" for u in ctx["understood"])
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
        question = g.clarify_lead(ctx)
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
        choice = st.radio("Your answer", ["Answer in my own words", "Approve", "Approve with my own wording", "Decline"],
                          horizontal=True, key=f"r_{h['id']}")
        with st.form(f"f_{h['id']}_{len(g.events)}"):
            extra = ""
            if choice == "Answer in my own words":
                extra = st.text_input("Your reply (for example: yes / no, because ... / send it, but say ...)")
                st.caption(f"Read by {g.reader_name()}. Only a clear yes lets anything go out.")
            elif choice == "Approve with my own wording":
                extra = st.text_area("Type the message you want to send instead")
            elif choice == "Decline":
                extra = st.text_input("Why not? (one line)")
            sent = st.form_submit_button("Send answer", type="primary")
        if sent and choice == "Answer in my own words" and not extra.strip():
            st.warning("Please type a reply, even a short one.")
        elif sent:
            say_worker(g, body)
            if choice == "Answer in my own words":
                with st.spinner("Reading your reply..."):
                    g.reply_to_approval(extra)
            elif choice == "Approve":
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
        text = st.text_area(f"Answer as {me}", height=90, key=f"mt_{h['id']}")
        working = st.radio("Is it helping so far?", ["Yes", "No"], horizontal=True, key=f"mw_{h['id']}")
        pick = None
        opts = ctx.get("options") or []
        if working == "No" and opts:
            # 14 Dec 2026: offline too, "not helping" brings the 2-3 numbered options that fit this person.
            with st.chat_message("assistant", avatar=":material/call:"):
                st.markdown("**Assistant:** Thank you for telling me. Would one of these suit you better?")
            labels = {str(i): f"{i}. {o['label']}" for i, o in enumerate(opts, 1)} | {"0": "0. None of these"}
            pick = st.radio("Say or press the number of the one you want", list(labels), index=None,
                            format_func=labels.get, key=f"mp_{h['id']}",
                            help="Leave it empty and the worker chooses for you.")
        if st.button("Send", type="primary", key=f"ms_{h['id']}"):
            say_worker(g, f"Week-4 follow-up. {ctx['progress']} {question}")
            g.answer_midpoint(text, working == "Yes", pick)
            st.rerun()

    else:
        g.answer({"ack": True})
        st.rerun()


def show_result(g):
    st.divider()
    r = g.result()
    st.markdown(f'<div class="eko-done"><span class="eko-dot"></span>The worker ran all {r["weeks"]} simulated '
                'weeks, checked progress at weeks 2, 4 and 6, and answered the Eko team and the other 29 entrepreneurs '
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


def html_block(markup):
    st.markdown(markup, unsafe_allow_html=True)


def show_activity(g):
    """The worker's side of the game, read from its memory after every step. All simulated.
    14 Dec 2026: four tabs. Why (the decision trail), What it did (each action labelled with who acted),
    Memory (what it stored and recalled), Safety checks (permission guard, approvals, handoffs)."""
    a = g.activity()
    st.markdown('<span class="eko-chip"><span class="eko-dot"></span>Live · simulated</span>', unsafe_allow_html=True)
    st.markdown("### The worker's side")
    st.caption(f"Simulated week {a['week']} of 8. Nothing real is sent: every 'sent' action is written to a "
               "local outbox file, and the Eko team's answers come from simulated people.")
    why, did, mem, safe = st.tabs(["Why", f"Actions ({len(a['actions'])})", "Memory", f"Checks ({len(a['checks'])})"])
    with why:
        st.caption("How the worker got from your numbers to its plan: what it saw, why it thinks it is happening "
                   "(COM-B), what it chose and why that targets the barrier, and what it checked later.")
        html_block(render.trail_html(a["trail"], a["modes"]))
    with did:
        html_block(render.legend(a["modes"], compact=True))
        html_block(render.actions_html(a["actions"], a["modes"]))
        if a["plan_note"]:
            st.caption(f"Note: {a['plan_note']}")
    with mem:
        html_block(render.memory_html(a["memory"]))
    with safe:
        st.caption("Every action goes through the permission guard first. Low-risk tools run on their own, "
                   "anything that reaches customers needs your OK, and forbidden tools (credit, prices, "
                   "rewards, exporting contacts) are always blocked.")
        rows = "".join(
            f'<div class="eko-row"><span class="eko-badge eko-{html.escape(c["outcome"])}">{html.escape(c["outcome"])}</span>'
            f'<div>{html.escape(c["tool"])}<br><small>{html.escape(c["reason"])} · permission level '
            f'{html.escape(c["tier"].replace("_", " ").lower())}</small></div></div>' for c in a["checks"])
        html_block(rows or '<p class="k-muted">None yet.</p>')
        st.markdown("**Approval requests**")
        if not a["approvals"]:
            st.caption("None yet.")
        for x in a["approvals"]:
            ans = x["answer"] if x["status"] == "answered" else "waiting for an answer"
            st.markdown(f"- {x['question']}  \n  *asked: {x['who']} · answer: {ans}*")
        st.markdown("**Handoffs to the Eko team**")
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
        ps = people()
        label = {p["id"]: f"{p['id']}  {p['name']}: {p['business']} ({p['path']})" for p in ps}
        ids = [p["id"] for p in ps]
        eid = st.selectbox("Who do you want to play?", ids, index=ids.index("P09") if "P09" in ids else 0,
                           format_func=lambda k: label[k])
        readers = ["mock"] + (["claude-cli"] if claude_cli_available() else []) + \
            (["gemini"] if gemini_owner_key() else [])
        want = setting("EKO_LLM", "gemini" if gemini_owner_key() and not claude_cli_available()
                       else "claude-cli").replace("_", "-")
        reader = st.radio("Who reads your answers?", readers, index=readers.index(want) if want in readers else 0,
                          format_func=READERS.get,
                          help="Claude through Claude Code needs the `claude` command installed and signed in on the "
                               "computer running this app (run `claude` once in a terminal to sign in). It does not "
                               "work on a hosted site. If Claude cannot answer, the offline stand-in answers "
                               "and the page says so.")
        if not gemini_owner_key() and not owner_key() and "claude-cli" not in readers:
            st.warning("Offline mode: Gemini is not switched on for this site yet (the owner has not added "
                       "GEMINI_API_KEY to the app's secrets). The built-in stand-in reads your answers, not a real "
                       "language model, so expect a multiple-choice question when it is not sure.")
        elif "claude-cli" not in readers and "gemini" not in readers:
            st.caption("Claude Code is not installed on the computer running this app, so the offline stand-in "
                       "reads your answers. On your own laptop: install Claude Code, run `claude` once to sign "
                       "in, then restart this app.")
        use_claude = False
        if owner_key() or reader in ("claude-cli", "gemini"):
            who = "Gemini" if reader == "gemini" else "Claude"
            use_claude = st.toggle(f"Let {who} run the whole conversation", value=reader == "gemini",
                                   help=f"{who} decides what to ask next, codes your reasons and words the help, "
                                        "using everything you said earlier. A reviewer step checks the help fits "
                                        "you. The rules still decide what is allowed. Slower: each turn takes a "
                                        "few seconds.")
        if st.button("Start the check-in", type="primary"):
            with st.spinner("The worker is reading everyone's records..."):
                st.session_state.game = Game(eid, make_brain(reader) if use_claude else None, reader=make_reader(reader))
            st.rerun()
        return

    with st.container(border=True):
        st.markdown(g.intro["who"])
        st.markdown(f"**What the worker saw in your last 12 weeks:** {g.intro['saw']}  \n"
                    f"**So it put you on:** {g.intro['path']}")
        st.caption(f"The worker's goal: {g.intro['goal']}")
        if g.llm is not None:
            st.caption(f"{g.llm.label} mode on ({g.llm.model}). The rules still decide what is allowed.")
        st.caption(f"Your answers are read by {g.reader_name()}.")
        if g.reader.provider == "claude-cli":
            u, fb = g.reader.usage, getattr(g.reader, "fallbacks", 0)
            if not fb and not u["calls"]:
                st.info("Claude check: nothing read yet. After your first answer, this box shows whether Claude "
                        "really answered (green) or the offline stand-in had to (orange).")
            elif fb and not u["calls"]:
                st.warning(f"Claude has not answered yet: the offline stand-in answered {fb} time(s). Reason: "
                           f"{g.reader.last_error[:160]}. Run `python check_claude.py` to see what to fix.")
            else:
                st.success(f"Claude check: Claude answered {u['calls']} time(s) so far"
                           + (f"; the offline stand-in answered {fb} time(s)." if fb else "; the stand-in was not needed."))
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


def page_results():
    theme.hero("Results of the automatic runs",
               "Saved results produced by run_all.sh on synthetic data. The worker runs on its own, simulated "
               "people answer its questions, and its effect is measured against a holdout group of 6 people "
               "picked at random.", chip="Reproducible · synthetic data")

    mw = load("many_worlds.json")
    if mw:
        b = mw["base"]
        st.header(f"Across {b['worlds']} simulated worlds")
        st.caption("Same people and same worker; only the chance in the simulated world changes.")
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Sales target met", f"{b['share_goal_sales']:.0%}", help=f"Mean lift {b['sales_did_mean_pct']}% (target 5%)")
        c2.metric("Repeat target met", f"{b['share_goal_repeat']:.0%}", help=f"Mean lift {b['repeat_did_mean_pp']} points (target 5)")
        c3.metric("Re-adoption target met", f"{b['share_goal_readoption']:.0%}",
                  help=f"Mean {b['readoption_treated_mean']:.0%} treated vs {b['readoption_holdout_mean']:.0%} holdout (target 35%)")
        c4.metric("Pooled test significant", f"{b['share_pooled_significant']:.0%}")
        st.caption("Share of worlds in which each target was met.")

    md = load("many_worlds.md")
    if md:
        with st.expander("Sensitivity sweeps (how the results change with the assumed effect sizes)"):
            st.markdown(md.split("\n", 1)[1] if md.startswith("#") else md)

    sr = load("scenario_results.md")
    if sr:
        st.header("One normal run and three adverse scenarios")
        st.markdown(sr.split("\n", 1)[1] if sr.startswith("#") else sr)

    ab = load("ablation.json")
    if ab:
        st.header("Ablation: which parts of the worker matter")
        st.caption("Five versions of the worker, 30 simulated worlds each.")
        df = pd.DataFrame(ab).T.rename(columns={
            "repeat_lift_pp": "Repeat lift (points)", "sales_lift_pct": "Sales lift (%)",
            "readoption_treated": "Re-adoption (treated)", "worlds_meeting_all_three": "Worlds meeting all 3",
            "pooled_significant": "Pooled test significant", "match_rate_mean": "Help matching a true reason"})
        st.dataframe(df, width="stretch")

    mc = load("model_comparison.json")
    if mc:
        st.header("Reading reasons from interview text: methods compared")
        rows = [{k: v for k, v in m.items() if k != "errors"} for m in mc]
        st.dataframe(pd.DataFrame(rows).set_index("approach"), width="stretch")


# ---------------------------------------------------------------- page: the whole group (14 Dec 2026)
def page_group():
    g = load("group_view.json")
    theme.hero("How the worker handled all 30",
               "One normal run of the worker over the 30 synthetic entrepreneurs (the same run as the scenario "
               "results). Each card shows the path the data put the person on, the main barrier the worker "
               "found and its COM-B component, the help it chose, who acted, and the person's own result after "
               "8 weeks. Pick anyone below to see the full decision trail and the worker's memory.",
               chip="Whole group · simulated run")
    if not g:
        st.warning("outputs/group_view.json is missing. Run `python scenarios/group_view.py`.")
        return
    html_block(render.group_summary_html(g))
    html_block(render.legend(g["modes"]))
    paths = {"all": "All paths", **g["paths"]}
    pick = st.radio("Show", list(paths), format_func=paths.get, horizontal=True, key="grp_path")
    only = None if pick == "all" else {r["id"] for r in g["rows"] if r["path"] == pick}
    html_block(render.group_tiles_html(g, only=only))
    with st.expander("Table view of all 30"):
        html_block(render.group_table_html(g))
    st.markdown("### One person's decision trail")
    label = {r["id"]: f"{r['id']}  {r['name']}: {r['business']} ({r['status']})" for r in g["rows"]}
    eid = st.selectbox("Whose reasoning do you want to see?", list(label), format_func=label.get,
                       index=list(label).index("P19") if "P19" in label else 0, key="grp_who")
    person = g["people"][eid]
    left, right = st.columns([3, 2], gap="large")
    with left:
        html_block(render.trail_html(person["trail"], g["modes"]))
    with right:
        with st.container(border=True):
            st.markdown("#### Memory")
            html_block(render.memory_html(person["memory"]))


def page_about():
    theme.hero("About the prototype", "How the Eko Growth Worker is built, how to run it, and what it found.",
               chip="Prototype · version 2")
    readme = os.path.join(HERE, "README.md")
    text = open(readme, encoding="utf-8").read()
    st.markdown(text.split("\n", 1)[1] if text.startswith("# ") else text)


pages = {"Try a check-in": page_play, "All 30 entrepreneurs": page_group, "Results": page_results,
         "About the prototype": page_about}
with st.sidebar:
    st.markdown('<div class="eko-brand">Eko<span>Growth Worker</span></div>', unsafe_allow_html=True)
    st.caption("A prototype AI worker for 30 synthetic micro-entrepreneurs. All data is synthetic.")
    choice = st.radio("Go to", list(pages), label_visibility="collapsed")
pages[choice]()
