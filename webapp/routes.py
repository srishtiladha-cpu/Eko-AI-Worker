"""The JSON API behind the web page, as plain functions (16 Dec 2026).

One place answers the page's requests, whichever host serves it:
  * Vercel: the functions in api/ call route() for each HTTP request.
  * Streamlit: streamlit_app.py shows the very same page (public/) and passes each request to route()
    through the page's Streamlit bridge (public/bridge.js), so both sites show the same screens.

    route("/api/people")                      the people you can play, and whether Gemini is on
    route("/api/checkin", {"eid":..., ...})   replay a check-in and return what to show next
    route("/api/group")  /  route("/api/group?eid=P19")
    route("/api/results")

Returns (status, data). Standard library only, so the Vercel functions stay small.
"""
import json
import os
import re
from urllib.parse import parse_qs, urlparse

from . import render
from .replay import ReplayError, gemini_available, gemini_model, people, play

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RESULT_FILES = ["many_worlds.json", "many_worlds.md", "scenario_results.md", "scenario_results.json",
                "ablation.json", "model_comparison.json"]
_G = None


def load(name, folder="outputs"):
    p = os.path.join(ROOT, folder, name) if folder else os.path.join(ROOT, name)
    if not os.path.exists(p):
        return None
    with open(p, encoding="utf-8") as f:
        return json.load(f) if name.endswith(".json") else f.read()


def group():
    global _G
    if _G is None:
        _G = load("group_view.json")
        if _G is None:
            raise FileNotFoundError("outputs/group_view.json is missing. Run python scenarios/group_view.py")
    return _G


def _num(text):
    m = re.search(r"[-+]?\d+(?:\.\d+)?", str(text))
    return float(m.group()) if m else None


def overview(g):
    """Plain numbers for the overview page (added 14 Dec 2026): same sources as render.group_summary_html."""
    rows, res = g["rows"], g["results"]
    treated = [r for r in rows if not r["holdout"]]
    n = lambda f: sum(1 for r in rows if f(r))
    paths = []
    for x in res["paths"]:
        v, t = _num(x["value"]), _num(x["target"])
        share = max(0.0, min(1.0, v / t)) if v is not None and t else None
        # 15 Dec 2026: numbers for the bar with a target mark and the holdout. Paths 1 and 2 are already a
        # change against the holdout (so the holdout sits at 0); path 3 names both ("25% treated vs 0% holdout").
        nums = [float(m) for m in re.findall(r"[-+]?\d+(?:\.\d+)?", str(x["value"]))]
        hold = nums[1] if len(nums) > 1 else 0.0
        unit = "%" if "%" in str(x["target"]) else " points"
        paths.append({**x, "share": share, "num": {"value": v, "holdout": hold, "target": t, "unit": unit,
                                                   "vs_holdout": len(nums) < 2}})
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


def api_people():
    return 200, {"people": people(), "gemini": gemini_available(), "model": gemini_model()}


def api_checkin(req):
    try:
        if not isinstance(req, dict):
            raise ValueError("Missing request body.")
        return 200, play(str(req.get("eid", "")), req.get("answers", []),
                         mode=str(req.get("mode", "offline")), tape=req.get("tape") or [])
    except (ReplayError, ValueError) as e:
        return 400, {"error": str(e)[:300], "restart": True}


def api_group(eid=""):
    g = group()
    if eid:
        if eid not in g["people"]:
            return 404, {"error": "No such person."}
        p = g["people"][eid]
        row = next(r for r in g["rows"] if r["id"] == eid)
        return 200, {"eid": eid, "name": row["name"], "business": row["business"],
                     "trail": render.trail_html(p["trail"], g["modes"]), "memory": render.memory_html(p["memory"])}
    return 200, {"overview": overview(g), "summary": render.group_summary_html(g), "legend": render.legend(g["modes"]),
                 "tiles": render.group_tiles_html(g, link=True), "table": render.group_table_html(g),
                 "paths": g["paths"], "about": g["about"],
                 "people": [{"id": r["id"], "name": r["name"], "path": r["path"]} for r in g["rows"]]}


def api_results():
    data = {name: load(name) for name in RESULT_FILES}
    data["readme"] = load("README.md", folder="")
    return 200, data


ERRORS = {"/api/people": "Could not list people", "/api/checkin": "The worker hit an error",
          "/api/group": "Could not read the group view", "/api/results": "Could not read results"}


def route(path, body=None):
    """(status, data) for one request from the page. Never raises."""
    u = urlparse(str(path or ""))
    try:
        if u.path == "/api/people":
            return api_people()
        if u.path == "/api/checkin":
            return api_checkin(body)
        if u.path == "/api/group":
            return api_group((parse_qs(u.query).get("eid") or [""])[0])
        if u.path == "/api/results":
            return api_results()
        return 404, {"error": "Not found."}
    except Exception as e:                       # pragma: no cover
        return 500, {"error": f"{ERRORS.get(u.path, 'Error')}: {str(e)[:200]}"}
