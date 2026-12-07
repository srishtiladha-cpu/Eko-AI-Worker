"""The look of the web app: warm and futuristic.

Shared design tokens (the Vercel version uses the same ones in public/style.css):
  background  #17100C deep espresso, with a soft amber glow at the top
  surface     #22170F cards, borders rgba(244,162,89,.16), radius 18px
  text        #F6EBDD cream, muted #CDB8A5
  amber       #F4A259 (primary), terracotta #E0673F, blush #F2C1A0, sage #9FBF9A (success)
  gradient    linear-gradient(120deg, #F7B267, #E0673F)
  type        Space Grotesk (headings), Inter (body)
Text contrast: cream on espresso is about 15:1; dark text on the amber buttons is about 9:1.
"""
import streamlit as st

CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600&family=Space+Grotesk:wght@500;600;700&display=swap');

:root {
  --eko-bg: #17100C; --eko-surface: #22170F; --eko-surface-2: #2B1D13;
  --eko-line: rgba(244,162,89,.16); --eko-text: #F6EBDD; --eko-muted: #CDB8A5;
  --eko-amber: #F4A259; --eko-terra: #E0673F; --eko-blush: #F2C1A0; --eko-sage: #9FBF9A;
  --eko-grad: linear-gradient(120deg, #F7B267 0%, #E0673F 100%);
  --eko-glow: 0 0 0 1px rgba(244,162,89,.18), 0 10px 40px -12px rgba(224,103,63,.35);
}

html, body, [class*="css"], .stMarkdown, .stText, p, li, label, input, textarea {
  font-family: 'Inter', system-ui, sans-serif !important;
}
h1, h2, h3, h4, [data-testid="stHeading"] * {
  font-family: 'Space Grotesk', 'Inter', sans-serif !important; letter-spacing: -0.01em;
}

/* background: deep espresso with a warm aurora at the top */
[data-testid="stAppViewContainer"] {
  background:
    radial-gradient(1200px 500px at 15% -10%, rgba(244,162,89,.16), transparent 60%),
    radial-gradient(900px 420px at 95% 0%, rgba(224,103,63,.12), transparent 60%),
    var(--eko-bg);
}
[data-testid="stHeader"] { background: transparent; }
.block-container { padding-top: 2.2rem; max-width: 1280px; }

/* sidebar */
[data-testid="stSidebar"] {
  background: linear-gradient(180deg, #20150E 0%, #17100C 100%);
  border-right: 1px solid var(--eko-line);
}
[data-testid="stSidebar"] [role="radiogroup"] label {
  border-radius: 12px; padding: .35rem .6rem; transition: background .2s ease;
}
[data-testid="stSidebar"] [role="radiogroup"] label:hover { background: rgba(244,162,89,.08); }

/* hero */
.eko-hero { position: relative; padding: 1.6rem 1.8rem; margin-bottom: 1.2rem; border-radius: 24px;
  background: linear-gradient(135deg, rgba(247,178,103,.12), rgba(224,103,63,.06) 60%, rgba(34,23,15,.4));
  border: 1px solid var(--eko-line); box-shadow: var(--eko-glow); overflow: hidden; animation: eko-rise .6s ease both; }
.eko-hero:after { content: ""; position: absolute; right: -60px; top: -60px; width: 220px; height: 220px;
  border-radius: 50%; background: radial-gradient(circle, rgba(247,178,103,.35), transparent 70%); filter: blur(8px);
  animation: eko-breathe 6s ease-in-out infinite; }
.eko-hero h1 { margin: .2rem 0 .4rem 0; font-size: 2.3rem; line-height: 1.1;
  background: var(--eko-grad); -webkit-background-clip: text; background-clip: text; color: transparent; }
.eko-hero p { color: var(--eko-muted); margin: 0; max-width: 62ch; font-size: 1.02rem; line-height: 1.55; }
.eko-chip { display: inline-flex; align-items: center; gap: .45rem; font-size: .78rem; font-weight: 600;
  letter-spacing: .06em; text-transform: uppercase; color: var(--eko-blush); padding: .28rem .7rem;
  border-radius: 999px; border: 1px solid var(--eko-line); background: rgba(244,162,89,.07); }
.eko-dot { width: 8px; height: 8px; border-radius: 50%; background: var(--eko-amber);
  box-shadow: 0 0 10px var(--eko-amber); animation: eko-pulse 2.4s ease-in-out infinite; }

/* cards: bordered containers, expanders, forms, metrics */
[data-testid="stVerticalBlockBorderWrapper"], [data-testid="stExpander"] details, [data-testid="stForm"],
[data-testid="stMetric"] {
  background: rgba(34,23,15,.72) !important; border: 1px solid var(--eko-line) !important;
  border-radius: 18px !important; backdrop-filter: blur(6px);
}
[data-testid="stMetric"] { padding: 1rem 1.1rem; box-shadow: var(--eko-glow); }
[data-testid="stMetricValue"] { font-family: 'Space Grotesk', sans-serif; color: var(--eko-amber); }
[data-testid="stExpander"] summary { border-radius: 18px; }
[data-testid="stExpander"] summary:hover { color: var(--eko-amber); }

/* chat */
[data-testid="stChatMessage"] {
  background: rgba(43,29,19,.75); border: 1px solid var(--eko-line); border-radius: 18px;
  padding: .85rem 1rem; margin-bottom: .6rem; animation: eko-rise .35s ease both;
}
[data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]),
[data-testid="stChatMessage"]:has([aria-label="Chat message from user"]) {
  background: linear-gradient(135deg, rgba(247,178,103,.16), rgba(224,103,63,.10));
  border-color: rgba(247,178,103,.35);
}

/* buttons */
.stButton > button, [data-testid="stFormSubmitButton"] > button, .stDownloadButton > button {
  border-radius: 14px; border: 1px solid var(--eko-line); font-weight: 600; transition: all .2s ease;
}
.stButton > button[kind="primary"], [data-testid="stFormSubmitButton"] > button[kind="primaryFormSubmit"],
[data-testid="stBaseButton-primary"], [data-testid="stBaseButton-primaryFormSubmit"] {
  background: var(--eko-grad) !important; color: #1A0F08 !important; border: none !important;
  box-shadow: 0 6px 24px -8px rgba(224,103,63,.6);
}
.stButton > button:hover, [data-testid="stFormSubmitButton"] > button:hover {
  transform: translateY(-1px); box-shadow: 0 10px 30px -10px rgba(244,162,89,.7);
}

/* inputs */
textarea, input, [data-baseweb="select"] > div {
  border-radius: 14px !important; background: rgba(23,16,12,.85) !important;
}
textarea:focus, input:focus { box-shadow: 0 0 0 2px rgba(244,162,89,.45) !important; }

/* tables */
[data-testid="stTable"] table, .stMarkdown table { border-collapse: separate; border-spacing: 0;
  border: 1px solid var(--eko-line); border-radius: 14px; overflow: hidden; font-size: .9rem; }
.stMarkdown th { background: rgba(244,162,89,.10); color: var(--eko-blush); }
.stMarkdown td, .stMarkdown th { border-color: var(--eko-line) !important; padding: .45rem .7rem; }

/* notices */
[data-testid="stAlert"] { border-radius: 16px; border: 1px solid var(--eko-line);
  background: rgba(244,162,89,.08) !important; }
[data-testid="stAlert"] * { color: var(--eko-text) !important; }
[data-testid="stAlertContentSuccess"], [data-testid="stAlert"]:has([data-testid="stAlertContentSuccess"]) {
  background: rgba(159,191,154,.12) !important; }

.eko-done { display: flex; gap: .7rem; align-items: center; padding: 1rem 1.2rem; border-radius: 16px;
  border: 1px solid rgba(159,191,154,.35); background: linear-gradient(135deg, rgba(159,191,154,.14), rgba(244,162,89,.06));
  color: var(--eko-text); animation: eko-rise .4s ease both; }
.eko-done .eko-dot { background: var(--eko-sage); box-shadow: 0 0 10px var(--eko-sage); flex: none; }

/* activity panel: denser text */
.st-key-activity p, .st-key-activity li, .st-key-activity summary { font-size: .92rem; }
.st-key-activity h3 { font-size: 1.45rem; }

/* activity panel rows */
.eko-row { display: flex; gap: .6rem; align-items: flex-start; padding: .45rem 0;
  border-bottom: 1px dashed rgba(244,162,89,.12); animation: eko-rise .3s ease both; }
.eko-row:last-child { border-bottom: none; }
.eko-badge { flex: none; font-size: .7rem; font-weight: 700; letter-spacing: .05em; text-transform: uppercase;
  padding: .18rem .5rem; border-radius: 999px; margin-top: .1rem; }
.eko-allowed { background: rgba(159,191,154,.16); color: #BFDDB9; }
.eko-held { background: rgba(244,162,89,.16); color: #F7C08A; }
.eko-blocked { background: rgba(224,103,63,.2); color: #F4A58A; }
.eko-declined, .eko-skipped { background: rgba(205,184,165,.14); color: var(--eko-muted); }
.eko-row small { color: var(--eko-muted); }

@keyframes eko-rise { from { opacity: 0; transform: translateY(6px); } to { opacity: 1; transform: none; } }
@keyframes eko-pulse { 0%,100% { opacity: 1; } 50% { opacity: .35; } }
@keyframes eko-breathe { 0%,100% { transform: scale(1); opacity: .9; } 50% { transform: scale(1.12); opacity: .6; } }
@media (prefers-reduced-motion: reduce) { * { animation: none !important; transition: none !important; } }

/* phones */
@media (max-width: 640px) {
  .block-container { padding: 1.2rem .8rem 3rem; }
  .eko-hero { padding: 1.2rem 1.1rem; border-radius: 18px; }
  .eko-hero h1 { font-size: 1.7rem; }
}
</style>
"""


def apply():
    st.markdown(CSS, unsafe_allow_html=True)


def hero(title, text, chip="Synthetic data · nothing real is contacted"):
    st.markdown(f'<div class="eko-hero"><span class="eko-chip"><span class="eko-dot"></span>{chip}</span>'
                f'<h1>{title}</h1><p>{text}</p></div>', unsafe_allow_html=True)


CHART_COLORS = ["#F4A259", "#8F7A68"]
