"""The look of the web app: a clear, printed-bulletin style that stays readable.

Restyled 14 Dec 2026 (reviewer feedback: make the UI stand out, keep it readable). White paper, near-black
ink, one deep teal for the worker and its decisions, an amber reserved for "waiting for an OK".
Shared design tokens (public/style.css uses the same ones; public/trail.css styles the decision trail,
action labels, memory and group views for both apps):
  paper  #FFFFFF, panel #F2F5F5, rule #D9DDE0
  ink    #14161A (about 18:1 on white), muted #555B63 (about 7:1)
  teal   #0B5D63 accent (white text on it about 7.6:1), deep #084A4F, tint #E3EFF0
  amber  #FDF3DC / #6E4800, only for "suggested, waiting for an OK" and "behind"
  type   Libre Caslon Text (headings), Inter (everything else)
  who acted (one legend in both apps): done by the worker = filled teal; done after an OK = teal outline;
         passed to a person = slate; suggested and waiting = amber; not done = grey. Always icon + words.
"""
import os

import streamlit as st

CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Libre+Caslon+Text:wght@400;700&family=Inter:wght@400;500;600;700&display=swap');

:root {
  --bg: #FFFFFF; --panel: #F2F5F5; --rule: #D9DDE0; --ink: #14161A; --muted: #555B63;
  --accent: #0B5D63; --deep: #084A4F; --tint: #E3EFF0;
}
html, body, [class*="css"], .stMarkdown, .stText, p, li, label, input, textarea, button, select, td, th {
  font-family: 'Inter', system-ui, -apple-system, 'Segoe UI', sans-serif !important;
}
.stMarkdown p, .stMarkdown li, label, textarea { font-size: 1rem; line-height: 1.6; }
h1, h2, h3, [data-testid="stHeading"] h1, [data-testid="stHeading"] h2, [data-testid="stHeading"] h3, .eko-hero h1 {
  font-family: 'Libre Caslon Text', Georgia, 'Times New Roman', serif !important; font-weight: 700 !important;
  color: var(--ink); letter-spacing: 0; line-height: 1.12; }
h4, h5 { font-family: 'Inter', system-ui, sans-serif !important; font-weight: 700 !important; color: var(--ink); }
h1 { font-size: 2.6rem !important; } h2 { font-size: 1.9rem !important; } h3 { font-size: 1.4rem !important; } h4 { font-size: 1.1rem !important; }
em, i { font-style: normal; font-weight: 600; color: var(--deep); }
code { background: var(--panel); color: var(--deep); }
a { color: var(--accent); }

[data-testid="stAppViewContainer"] { background: var(--bg); }
[data-testid="stHeader"] { background: transparent; }
[data-testid="stAppDeployButton"] { display: none; }
.block-container { padding-top: 2rem; max-width: 1280px; }

[data-testid="stSidebar"] { background: var(--ink); }
[data-testid="stSidebar"] * { color: #E8ECEE !important; }
[data-testid="stSidebar"] [role="radiogroup"] label { border-radius: 8px; padding: .45rem .7rem; margin-bottom: 2px; }
[data-testid="stSidebar"] [role="radiogroup"] label > div > div:not([data-testid="stMarkdownContainer"]) { display: none; }
[data-testid="stSidebar"] [role="radiogroup"] label:hover { background: #262A30; }
[data-testid="stSidebar"] [role="radiogroup"] label:has(input:checked), [data-testid="stSidebar"] [role="radiogroup"] label[data-selected="true"] { background: var(--accent); }
.eko-brand { font-family: 'Libre Caslon Text', Georgia, serif !important; font-size: 1.9rem; font-weight: 700; color: #fff !important; line-height: 1; }
.eko-brand span { display: block; font-family: 'Inter', sans-serif !important; font-size: .95rem; font-weight: 500; color: #9FD3D6 !important; margin-top: 6px; }

.eko-hero { background: var(--accent); color: #fff; border-radius: 14px; padding: 1.7rem 2rem 1.6rem; margin-bottom: 1.4rem; }
.eko-hero h1 { color: #fff !important; margin: .5rem 0 .5rem; font-size: 2.5rem; }
.eko-hero p { color: #E3F1F2; margin: 0; max-width: 70ch; font-size: 1.05rem; line-height: 1.6; }
.eko-chip { display: inline-flex; align-items: center; gap: .45rem; font-size: .82rem; font-weight: 600; color: #fff;
  padding: .25rem .65rem; border-radius: 999px; background: rgba(255,255,255,.14); border: 1px solid rgba(255,255,255,.3); }
.eko-dot { width: 7px; height: 7px; border-radius: 50%; background: #9FD3D6; flex: none; }
.st-key-activity .eko-chip { color: var(--accent); background: var(--tint); border-color: #BFDADC; }
.st-key-activity .eko-dot { background: var(--accent); }

[data-testid="stVerticalBlockBorderWrapper"], [data-testid="stForm"], [data-testid="stMetric"] {
  background: #fff !important; border: 1px solid var(--rule) !important; border-radius: 12px !important; }
[data-testid="stExpander"] details { background: #fff !important; border: 1px solid var(--rule) !important; border-radius: 10px !important; }
[data-testid="stExpander"] summary p { font-weight: 600; }
[data-testid="stMetric"] { padding: .9rem 1rem; border-top: 4px solid var(--accent) !important; }
[data-testid="stMetricValue"] { font-family: 'Libre Caslon Text', Georgia, serif; font-weight: 700; color: var(--accent); }

[data-testid="stChatMessage"] { background: var(--panel); border: 0; border-radius: 12px; padding: .8rem 1rem; margin-bottom: .55rem; }
[data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]),
[data-testid="stChatMessage"]:has([aria-label="Chat message from user"]) { background: #fff; border: 1px solid var(--rule); }
[data-testid="stChatMessageAvatarCustom"], [data-testid="stChatMessage"] [data-testid*="Avatar"] {
  background: var(--accent) !important; color: #fff !important; border-radius: 8px !important; }

.stButton > button, [data-testid="stFormSubmitButton"] > button, .stDownloadButton > button {
  border-radius: 8px; border: 1px solid #B8C0C6; color: var(--ink); background: #fff; font-weight: 600; min-height: 44px; }
[data-testid="stBaseButton-primary"], [data-testid="stBaseButton-primaryFormSubmit"] {
  background: var(--accent) !important; color: #fff !important; border: 1px solid var(--accent) !important; }
.stButton > button:hover, [data-testid="stFormSubmitButton"] > button:hover { border-color: var(--accent); color: var(--accent); }
[data-testid="stBaseButton-primary"]:hover, [data-testid="stBaseButton-primaryFormSubmit"]:hover {
  background: var(--deep) !important; border-color: var(--deep) !important; color: #fff !important; }
textarea, input, [data-baseweb="select"] > div { border-radius: 8px !important; background: #fff !important; font-size: 1rem !important; }
textarea:focus, input:focus { box-shadow: 0 0 0 2px var(--tint) !important; }
[data-testid="stAlert"] { border-radius: 10px; }
.stTabs [data-baseweb="tab-list"] { gap: 4px; border-bottom: 1px solid var(--rule); }
.stTabs [data-baseweb="tab"] { font-weight: 600; padding: .5rem .8rem; }
.stTabs [aria-selected="true"] { color: var(--accent) !important; }
.stTabs [data-baseweb="tab-highlight"] { background: var(--accent) !important; }

.eko-done { display: flex; gap: .6rem; align-items: center; padding: .9rem 1.1rem; border-radius: 10px; background: var(--tint);
  color: var(--ink); font-size: 1rem; }
.stMarkdown table { border-collapse: collapse; background: #fff; font-size: .95rem; }
.stMarkdown th { background: var(--panel); font-weight: 600; }
.stMarkdown td, .stMarkdown th { border: 0 !important; border-bottom: 1px solid var(--rule) !important; padding: .45rem .7rem; }
.st-key-activity h3 { font-size: 1.5rem !important; margin-bottom: 0; }
.eko-row { display: flex; gap: .65rem; align-items: flex-start; padding: .5rem 0; border-bottom: 1px solid #ECEFF1; }
.eko-row:last-child { border-bottom: none; }
.eko-row small { color: var(--muted); }
.eko-badge { flex: none; min-width: 5.4rem; text-align: center; font-size: .75rem; font-weight: 600; padding: .25rem .5rem; border-radius: 999px; }
.eko-allowed { background: var(--accent); color: #fff; } .eko-allowed:before { content: "✓ "; }
.eko-held { background: #FDF3DC; color: #6E4800; border: 1px solid #D9A640; } .eko-held:before { content: "‖ "; }
.eko-blocked { background: var(--ink); color: #fff; } .eko-blocked:before { content: "✕ "; }
.eko-declined, .eko-skipped { background: #EEF0F2; color: #4B5057; }
@media (prefers-reduced-motion: reduce) { * { animation: none !important; transition: none !important; } }
@media (max-width: 640px) { .block-container { padding: 1.2rem .9rem 3rem; } .eko-hero { padding: 1.2rem 1.1rem; } .eko-hero h1 { font-size: 1.9rem; } }
</style>
"""


TRAIL_CSS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "public", "trail.css")


def apply():
    with open(TRAIL_CSS, encoding="utf-8") as f:
        trail_css = f.read()
    st.markdown(CSS.replace("</style>", trail_css + "\n</style>"), unsafe_allow_html=True)


def hero(title, text, chip="Synthetic data · nothing real is contacted"):
    st.markdown(f'<div class="eko-hero"><span class="eko-chip"><span class="eko-dot"></span>{chip}</span>'
                f'<h1>{title}</h1><p>{text}</p></div>', unsafe_allow_html=True)


CHART_COLORS = ["#0B5D63", "#9AA3AB"]
