"""GET /api/results: the saved results of the automatic runs, read from outputs/, plus the README."""
import json
import os
import sys
from http.server import BaseHTTPRequestHandler

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from webapp.vercel_http import send_json   # noqa: E402

FILES = ["many_worlds.json", "many_worlds.md", "scenario_results.md", "scenario_results.json", "ablation.json", "model_comparison.json"]


def load(name, folder="outputs"):
    p = os.path.join(ROOT, folder, name) if folder else os.path.join(ROOT, name)
    if not os.path.exists(p):
        return None
    with open(p, encoding="utf-8") as f:
        return json.load(f) if name.endswith(".json") else f.read()


class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        try:
            data = {name: load(name) for name in FILES}
            data["readme"] = load("README.md", folder="")
            send_json(self, 200, data)
        except Exception as e:                       # pragma: no cover
            send_json(self, 500, {"error": f"Could not read results: {str(e)[:200]}"})
