"""GET /api/results: the saved results of the automatic runs, read from outputs/, plus the README.
The answer is made in webapp/routes.py."""
import os
import sys
from http.server import BaseHTTPRequestHandler

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from webapp.vercel_http import send_json   # noqa: E402
from webapp.routes import route            # noqa: E402


class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        send_json(self, *route("/api/results"))
