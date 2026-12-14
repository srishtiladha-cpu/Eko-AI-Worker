"""GET /api/group: how the worker handled all 30 (outputs/group_view.json, from scenarios/group_view.py),
as HTML made by webapp/render.py, the same renderer the Streamlit app uses.
GET /api/group?eid=P19: one person's decision trail and memory."""
import json
import os
import sys
from http.server import BaseHTTPRequestHandler
from urllib.parse import parse_qs, urlparse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from webapp.vercel_http import send_json   # noqa: E402
from webapp import render                  # noqa: E402

_G = None


def group():
    global _G
    if _G is None:
        with open(os.path.join(ROOT, "outputs", "group_view.json"), encoding="utf-8") as f:
            _G = json.load(f)
    return _G


class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        try:
            g = group()
            eid = (parse_qs(urlparse(self.path).query).get("eid") or [""])[0]
            if eid:
                if eid not in g["people"]:
                    return send_json(self, 404, {"error": "No such person."})
                p = g["people"][eid]
                row = next(r for r in g["rows"] if r["id"] == eid)
                return send_json(self, 200, {"eid": eid, "name": row["name"], "business": row["business"],
                                             "trail": render.trail_html(p["trail"], g["modes"]),
                                             "memory": render.memory_html(p["memory"])})
            send_json(self, 200, {"summary": render.group_summary_html(g), "legend": render.legend(g["modes"]),
                                  "tiles": render.group_tiles_html(g, link=True), "table": render.group_table_html(g),
                                  "paths": g["paths"], "about": g["about"],
                                  "people": [{"id": r["id"], "name": r["name"], "path": r["path"]} for r in g["rows"]]})
        except Exception as e:                       # pragma: no cover
            send_json(self, 500, {"error": f"Could not read the group view: {str(e)[:200]}"})
