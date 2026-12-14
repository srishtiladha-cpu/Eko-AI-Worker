"""The look of the web app: warm, calm and coherent.

One colour family only: cream paper with a muted terracotta accent and tints of that same hue.
Shared design tokens (the Vercel version should use the same ones in public/style.css):
  paper       #FBF6EF (background), card #FFFDF9, line #E6D9CC
  ink         #3D2E28 (text, about 12:1 on paper), muted #6B5A51 (about 6:1)
  terracotta  #A8644C accent (white text on it about 4.6:1), deep #7E4634
  tints       #F6ECE4, #EED9CC, #DDBBA8 (same hue, lighter)
  shape       corner radius 4px (cards 6px), square-ish buttons, thin 1px lines, no glows
  type        Cormorant Garamond (headings), EB Garamond (body)
  states      allowed = filled terracotta with a tick; held = terracotta outline with a pause sign;
              blocked = dark ink with a cross; declined / skipped = plain tint
"""
import os

import streamlit as st

CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Cormorant+Garamond:wght@500;600;700&family=EB+Garamond:ital,wght@0,400;0,500;0,600;1,400&display=swap');

:root {
  --eko-paper: #FBF6EF; --eko-card: #FFFDF9; --eko-line: #E6D9CC;
  --eko-ink: #3D2E28; --eko-muted: #6B5A51;
  --eko-accent: #A8644C; --eko-deep: #7E4634;
  --eko-tint-1: #F6ECE4; --eko-tint-2: #EED9CC; --eko-tint-3: #DDBBA8;
}

html, body, [class*="css"], .stMarkdown, .stText, p, li, label, input, textarea, button, select {
  font-family: 'EB Garamond', Garamond, Georgia, serif !important;
}
.stMarkdown p, .stMarkdown li, label, textarea { font-size: 1.2rem; }
[data-testid="stCaptionContainer"], [data-testid="stCaptionContainer"] p { font-size: 1.08rem !important; }
/* no italics: italic Garamond is hard to read; emphasis is upright, in the deeper terracotta */
em, i, .stMarkdown em { font-style: normal !important; color: var(--eko-deep); font-weight: 500; }
.eko-row, .eko-row *, .eko-done, .eko-hero, .eko-hero * { font-family: 'EB Garamond', Garamond, Georgia, serif !important; }
.eko-hero h1 { font-family: 'Cormorant Garamond', 'EB Garamond', serif !important; }
[data-testid="stSidebar"] [role="radiogroup"] label p, [data-baseweb="select"] *, .stButton > button p,
[data-testid="stFormSubmitButton"] > button p, [data-testid="stWidgetLabel"] p { font-size: 1.16rem !important; }
[data-testid="stChatMessageAvatarCustom"], [data-testid="stChatMessage"] [data-testid*="Avatar"] {
  background: var(--eko-tint-1) !important; color: var(--eko-accent) !important; border-radius: 4px !important; }
p, li { line-height: 1.6; }
h1 { font-size: 2.9rem !important; } h2 { font-size: 2.3rem !important; } h3 { font-size: 1.85rem !important; } h4 { font-size: 1.5rem !important; }
h1, h2, h3, h4, [data-testid="stHeading"] * {
  font-family: 'Cormorant Garamond', 'EB Garamond', Garamond, serif !important; font-weight: 600 !important;
  color: var(--eko-ink); letter-spacing: 0;
}
code { font-size: .9em; background: var(--eko-tint-1); color: var(--eko-deep); }

[data-testid="stAppViewContainer"] { background: var(--eko-paper); }
[data-testid="stHeader"] { background: transparent; }
.block-container { padding-top: 2.2rem; max-width: 1240px; }

/* sidebar */
[data-testid="stSidebar"] { background: var(--eko-tint-1); border-right: 1px solid var(--eko-line); }
[data-testid="stSidebar"] [role="radiogroup"] label { border-radius: 4px; padding: .3rem .6rem; }
[data-testid="stSidebar"] [role="radiogroup"] label:hover { background: var(--eko-tint-2); }

/* hero */
.eko-hero { padding: 1.6rem 1.8rem 1.5rem; margin-bottom: 1.4rem; border-radius: 6px; background: var(--eko-card);
  border: 1px solid var(--eko-line); border-top: 3px solid var(--eko-accent); animation: eko-rise .4s ease both; }
.eko-hero h1 { margin: .35rem 0 .5rem 0; font-size: 2.9rem; line-height: 1.1; color: var(--eko-ink); }
.eko-hero p { color: var(--eko-muted); margin: 0; max-width: 66ch; font-size: 1.24rem; }
.eko-chip { display: inline-flex; align-items: center; gap: .45rem; font-size: .95rem;
  color: var(--eko-deep); padding: .15rem .55rem; border-radius: 3px; background: var(--eko-tint-1);
  border: 1px solid var(--eko-tint-2); }
.eko-dot { width: 6px; height: 6px; border-radius: 50%; background: var(--eko-accent); }

/* cards */
[data-testid="stVerticalBlockBorderWrapper"], [data-testid="stExpander"] details, [data-testid="stForm"],
[data-testid="stMetric"] {
  background: var(--eko-card) !important; border: 1px solid var(--eko-line) !important; border-radius: 6px !important;
}
[data-testid="stExpander"] details { background: var(--eko-paper) !important; }
[data-testid="stExpander"] summary { border-radius: 4px; }
[data-testid="stExpander"] summary p { font-weight: 600; }
[data-testid="stMetric"] { padding: .9rem 1rem; border-top: 3px solid var(--eko-accent) !important; }
[data-testid="stMetricLabel"] p { font-size: 1.08rem !important; }
[data-testid="stMetricValue"] { font-family: 'Cormorant Garamond', serif; font-weight: 600; color: var(--eko-deep); }

/* chat */
[data-testid="stChatMessage"] {
  background: var(--eko-card); border: 1px solid var(--eko-line); border-radius: 6px;
  padding: .8rem 1rem; margin-bottom: .55rem; animation: eko-rise .3s ease both;
}
[data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]),
[data-testid="stChatMessage"]:has([aria-label="Chat message from user"]) {
  background: var(--eko-tint-1); border-color: var(--eko-tint-2); border-left: 3px solid var(--eko-accent);
}
[data-testid="stChatMessageAvatarUser"], [data-testid="stChatMessageAvatarAssistant"],
[data-testid="stChatMessage"] img { border-radius: 4px !important; }

/* buttons */
.stButton > button, [data-testid="stFormSubmitButton"] > button, .stDownloadButton > button {
  border-radius: 4px; border: 1px solid var(--eko-tint-3); color: var(--eko-deep); background: var(--eko-card);
  font-weight: 600; letter-spacing: .01em; transition: background .15s ease, border-color .15s ease;
}
.stButton > button[kind="primary"], [data-testid="stFormSubmitButton"] > button[kind="primaryFormSubmit"],
[data-testid="stBaseButton-primary"], [data-testid="stBaseButton-primaryFormSubmit"] {
  background: var(--eko-accent) !important; color: #FFFFFF !important; border: 1px solid var(--eko-accent) !important;
}
.stButton > button:hover, [data-testid="stFormSubmitButton"] > button:hover { border-color: var(--eko-accent); background: var(--eko-tint-1); }
[data-testid="stBaseButton-primary"]:hover, [data-testid="stBaseButton-primaryFormSubmit"]:hover {
  background: var(--eko-deep) !important; border-color: var(--eko-deep) !important; }

/* inputs */
textarea, input, [data-baseweb="select"] > div { border-radius: 4px !important; background: var(--eko-card) !important; }
textarea:focus, input:focus { box-shadow: 0 0 0 2px var(--eko-tint-2) !important; }

/* notices */
[data-testid="stAlert"] { border-radius: 4px; }
.eko-done { display: flex; gap: .6rem; align-items: center; padding: .9rem 1.1rem; border-radius: 6px;
  background: var(--eko-tint-1); border: 1px solid var(--eko-tint-2); border-left: 3px solid var(--eko-accent);
  color: var(--eko-ink); font-size: 1.18rem; animation: eko-rise .4s ease both; }
.eko-done .eko-dot { flex: none; }

/* tables */
.stMarkdown table, .stMarkdown td, .stMarkdown th, [data-testid="stMetricLabel"] * { font-family: 'EB Garamond', Garamond, Georgia, serif !important; }
.stMarkdown table { border-collapse: collapse; border: 1px solid var(--eko-line); background: var(--eko-card); font-size: 1.1rem; }
.stMarkdown th { background: var(--eko-tint-1); color: var(--eko-ink); font-weight: 600; }
.stMarkdown td, .stMarkdown th { border: 1px solid var(--eko-line) !important; padding: .45rem .7rem; }

/* activity panel */
.st-key-activity p, .st-key-activity li, .st-key-activity summary { font-size: 1.1rem; }
.st-key-activity h3 { font-size: 1.9rem; }
.eko-row { display: flex; gap: .65rem; align-items: flex-start; padding: .5rem 0; border-bottom: 1px solid var(--eko-line);
  animation: eko-rise .3s ease both; }
.eko-row > div { font-size: 1.12rem; line-height: 1.45; }
.stSelectbox div, [data-baseweb="popover"] li, [data-baseweb="popover"] li * { font-size: 1.14rem !important;
  font-family: 'EB Garamond', Garamond, Georgia, serif !important; }
.eko-row:last-child { border-bottom: none; }
.eko-badge { flex: none; min-width: 5.6rem; text-align: center; font-size: .86rem; font-weight: 600;
  letter-spacing: .04em; text-transform: uppercase; padding: .12rem .45rem; border-radius: 3px; margin-top: .15rem; }
.eko-allowed { background: var(--eko-accent); color: #FFFFFF; border: 1px solid var(--eko-accent); }
.eko-allowed:before { content: "✓ "; }
.eko-held { background: var(--eko-card); color: var(--eko-deep); border: 1px solid var(--eko-accent); }
.eko-held:before { content: "‖ "; }
.eko-blocked { background: var(--eko-ink); color: var(--eko-paper); border: 1px solid var(--eko-ink); }
.eko-blocked:before { content: "✕ "; }
.eko-declined, .eko-skipped { background: var(--eko-tint-1); color: var(--eko-muted); border: 1px solid var(--eko-tint-2); }
.eko-row small { color: var(--eko-muted); font-size: 1rem; }

@keyframes eko-rise { from { opacity: 0; transform: translateY(4px); } to { opacity: 1; transform: none; } }
@media (prefers-reduced-motion: reduce) { * { animation: none !important; transition: none !important; } }

@media (max-width: 640px) {
  .block-container { padding: 1.2rem .8rem 3rem; }
  .eko-hero { padding: 1.2rem 1.1rem; }
  .eko-hero h1 { font-size: 2.2rem; }
}
/* 14 Dec 2026: the worker panel's tabs, in the same warm style */
.stTabs [data-baseweb="tab-list"] { gap: 2px; border-bottom: 1px solid var(--eko-line); }
.stTabs [data-baseweb="tab"] p { font-size: 1.1rem !important; font-weight: 600; }
.stTabs [aria-selected="true"] p { color: var(--eko-deep) !important; }
.stTabs [data-baseweb="tab-highlight"] { background: var(--eko-accent) !important; }
</style>
"""


TRAIL_CSS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "public", "trail.css")


def apply():
    # public/trail.css styles the decision trail, who-acted labels, memory and the all-30 page in both apps
    with open(TRAIL_CSS, encoding="utf-8") as f:
        trail_css = f.read()
    st.markdown(CSS.replace("</style>", trail_css + "\n</style>"), unsafe_allow_html=True)


def hero(title, text, chip="Synthetic data · nothing real is contacted"):
    st.markdown(f'<div class="eko-hero"><span class="eko-chip"><span class="eko-dot"></span>{chip}</span>'
                f'<h1>{title}</h1><p>{text}</p></div>', unsafe_allow_html=True)


CHART_COLORS = ["#A8644C", "#CDB6A6"]
