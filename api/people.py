"""GET /api/people: the synthetic entrepreneurs a visitor can play, and whether Gemini is switched on
(the key itself is never sent to the browser)."""
import os
import sys
from http.server import BaseHTTPRequestHandler

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from webapp.vercel_http import send_json   # noqa: E402
from webapp.replay import gemini_available, gemini_model, people   # noqa: E402


class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        try:
            send_json(self, 200, {"people": people(), "gemini": gemini_available(), "model": gemini_model()})
        except Exception as e:                       # pragma: no cover
            send_json(self, 500, {"error": f"Could not list people: {str(e)[:200]}"})
