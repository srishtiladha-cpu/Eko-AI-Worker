"""GET /api/group: how the worker handled all 30 (outputs/group_view.json, from scenarios/group_view.py),
as HTML made by webapp/render.py. GET /api/group?eid=P19: one person's decision trail and memory.
The answer is made in webapp/routes.py."""
import os
import sys
from http.server import BaseHTTPRequestHandler

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from webapp.vercel_http import send_json   # noqa: E402
from webapp.routes import group, overview, route   # noqa: E402,F401  (group is used by the tests)


class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        send_json(self, *route(self.path))
