"""POST /api/checkin  {"eid": "P09", "answers": [...]}

The browser keeps the whole game as its list of answers and sends it every time; the server
replays it from scratch (see webapp/replay.py) and returns what to show next. Keyword mode only.
"""
import os
import sys
from http.server import BaseHTTPRequestHandler

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from webapp.vercel_http import read_json, send_json   # noqa: E402
from webapp.replay import ReplayError, play            # noqa: E402


class handler(BaseHTTPRequestHandler):
    def do_POST(self):
        try:
            req = read_json(self)
            send_json(self, 200, play(str(req.get("eid", "")), req.get("answers", [])))
        except (ReplayError, ValueError) as e:
            send_json(self, 400, {"error": str(e)[:300], "restart": True})
        except Exception as e:
            send_json(self, 500, {"error": f"The worker hit an error: {str(e)[:200]}"})
