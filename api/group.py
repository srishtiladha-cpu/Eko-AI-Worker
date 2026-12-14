"""GET /api/group: how the worker handled all 30 (outputs/group_view.json, from scenarios/group_view.py),
as HTML made by webapp/render.py, the same renderer the Streamlit app uses.
GET /api/group?eid=P19: one person's decision trail and memory."""
import json
import os
import re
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


def _num(text):
    m = re.search(r"[-+]?\d+(?:\.\d+)?", str(text))
    return float(m.group()) if m else None


def overview(g):
    """Plain numbers for the Vercel overview page (added 14 Dec 2026): same sources as render.group_summary_html."""
    rows, res = g["rows"], g["results"]
    treated = [r for r in rows if not r["holdout"]]
    n = lambda f: sum(1 for r in rows if f(r))
    paths = []
    for x in res["paths"]:
        v, t = _num(x["value"]), _num(x["target"])
        share = max(0.0, min(1.0, v / t)) if v is not None and t else None
        paths.append({**x, "share": share})
    return {
        "pooled": res["pooled"], "design": res["design"], "paths": paths,
        "counts": {"helped": len(treated), "holdout": n(lambda r: r["holdout"]),
                   "routed": n(lambda r: r["status"].startswith("Routed")),
                   "exit": n(lambda r: r["status"].startswith("Reasoned")),
                   "no_consent": n(lambda r: r["status"].startswith("Not contacted")),
                   "replanned": n(lambda r: r["replanned"]), "escalated": n(lambda r: r["escalated"])},
        "actions": [{"mode": m, "label": g["modes"][m]["label"], "means": g["modes"][m]["means"],
                     "n": sum(r["actions"][m] for r in treated)} for m in g["modes"]],
    }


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
            send_json(self, 200, {"overview": overview(g), "summary": render.group_summary_html(g), "legend": render.legend(g["modes"]),
                                  "tiles": render.group_tiles_html(g, link=True), "table": render.group_table_html(g),
                                  "paths": g["paths"], "about": g["about"],
                                  "people": [{"id": r["id"], "name": r["name"], "path": r["path"]} for r in g["rows"]]})
        except Exception as e:                       # pragma: no cover
            send_json(self, 500, {"error": f"Could not read the group view: {str(e)[:200]}"})
