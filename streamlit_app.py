"""Web version of the Eko Growth Worker prototype, on Streamlit.

    streamlit run streamlit_app.py

Since 16 Dec 2026 this shows exactly the same page as the Vercel site (eko-ai-worker.vercel.app):
the same files in public/ (index.html, app.js and the CSS), drawn inside one Streamlit component that
fills the window. The page asks for its data at /api/...; on Vercel the functions in api/ answer, and
here public/bridge.js passes each request to Python, which answers it with the same code
(webapp/routes.py). So both sites have the same screens, flow, words and look, and a change to public/
or webapp/ shows on both.

Gemini mode: put GEMINI_API_KEY (and optionally EKO_GEMINI_MODEL) in the app's secrets on Streamlit
Community Cloud, as in the Vercel project's environment variables. Without a key the check-in runs in
offline mode and the page says so. Visitors are never asked for a key.
"""
import os

import streamlit as st
import streamlit.components.v1 as components

HERE = os.path.dirname(os.path.abspath(__file__))

st.set_page_config(page_title="Eko Growth Worker", page_icon="🌱", layout="wide",
                   initial_sidebar_state="collapsed")

# The owner's settings from the app's secrets, read the same way as on Vercel (environment variables).
for name in ("GEMINI_API_KEY", "GOOGLE_API_KEY", "EKO_GEMINI_MODEL", "GEMINI_MODEL"):
    if not os.environ.get(name):
        try:
            value = str(st.secrets.get(name, "") or "").strip()
        except Exception:          # no secrets file at all: offline mode
            value = ""
        if value:
            os.environ[name] = value

from webapp.routes import route   # noqa: E402  (after the secrets are in the environment)

# Let the page fill the whole window: no Streamlit header, sidebar or padding around it.
st.markdown("""<style>
  header[data-testid="stHeader"], [data-testid="stSidebar"], [data-testid="stSidebarCollapsedControl"],
  [data-testid="stToolbar"], [data-testid="stDecoration"], footer { display: none !important; }
  html, body, .stApp, [data-testid="stAppViewContainer"], [data-testid="stMain"] { overflow: hidden !important; }
  [data-testid="stMainBlockContainer"], .block-container { padding: 0 !important; max-width: none !important; }
  [data-testid="stVerticalBlock"] { gap: 0 !important; }
  .st-key-eko-page iframe { display: block; width: 100%; height: 100vh !important; height: 100dvh !important; border: 0; }
  .st-key-eko-page [data-testid="stElementContainer"] { margin: 0 !important; }
</style>""", unsafe_allow_html=True)

eko_page = components.declare_component("eko_page", path=os.path.join(HERE, "public"))

# One request from the page at a time: {"id", "path", "body"}. Answer it before drawing the page again,
# so the page gets the answer in this run.
req = st.session_state.get("eko")
if isinstance(req, dict) and req.get("id") and req.get("id") != st.session_state.get("eko_answered"):
    status, data = route(req.get("path"), req.get("body"))
    st.session_state["eko_reply"] = {"id": req["id"], "status": status, "data": data}
    st.session_state["eko_answered"] = req["id"]

with st.container(key="eko-page"):
    eko_page(reply=st.session_state.get("eko_reply"), key="eko", default=None)
