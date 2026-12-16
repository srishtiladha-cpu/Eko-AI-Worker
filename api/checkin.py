"""POST /api/checkin  {"eid": "P09", "answers": [...], "mode": "gemini" | "offline", "tape": [...]}

The browser keeps the whole game as its list of answers (and, in Gemini mode, the tape of model
answers) and sends it every time; the server replays it from scratch (see webapp/replay.py) and
returns what to show next. Gemini mode needs GEMINI_API_KEY in the Vercel project's environment
variables; without it the game runs offline and the page says so. The answer is made in webapp/routes.py.
"""
import os
import sys
from http.server import BaseHTTPRequestHandler

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from webapp.vercel_http import read_json, send_json   # noqa: E402
from webapp.routes import route                       # noqa: E402


class handler(BaseHTTPRequestHandler):
    def do_POST(self):
        try:
            req = read_json(self)
        except ValueError as e:
            return send_json(self, 400, {"error": str(e)[:300], "restart": True})
        send_json(self, *route("/api/checkin", req))
