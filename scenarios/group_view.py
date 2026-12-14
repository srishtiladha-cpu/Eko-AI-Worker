"""The whole group of 30 at a glance, with each person's decision trail and memory (added 14 Dec 2026).

    python scenarios/group_view.py

Runs the normal scenario (the same options as S1_success in run_scenarios.py, so the numbers match
outputs/scenario_results.md), with simulated people answering, then writes outputs/group_view.json:
one row per entrepreneur (path, main reason and its COM-B component, the help chosen, who acted,
status, escalations, re-plans, own result) plus the treated-versus-holdout results, and for each
person the full decision trail and an inspectable, redacted view of the worker's memory.
Reads the worker's state only: it changes nothing the worker does.
"""
import json
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
from worker.agent import Worker                 # noqa: E402
from worker.humans import answer_all            # noqa: E402
from worker import config as C                  # noqa: E402
from webapp import trail                        # noqa: E402

DATA, OUT = os.path.join(ROOT, "data"), os.path.join(ROOT, "outputs")


def build():
    tmp = tempfile.mkdtemp(prefix="eko-group-")
    try:
        for _ in range(12):
            w = Worker("S1_success", DATA, tmp, options={})
            if w.run() == "DONE":
                break
            answer_all(w.m)
        s = w.state
        ids = sorted(s["profiles"])
        r = s["results"]
        rows = [trail.group_row(w, e) for e in ids]
        people = {e: {"trail": trail.decision_trail(w, e), "memory": trail.memory_view(w, e)} for e in ids}
        return {
            "about": "Normal run (scenario S1), simulated people answering. Same run as in the scenario results.",
            "goal": C.GOAL["statement"],
            "modes": trail.MODES,
            "paths": {k: v["name"] for k, v in C.PATHS.items()},
            "results": {
                "paths": [
                    {"path": C.PATHS["LOSING_REPEAT"]["name"], "n": r["path1_n"], "measure": "repeat-customer rate, change vs holdout",
                     "value": f"{r['path1_repeat_did_pp']:+.1f} points", "target": "+5 points", "met": r["goal_met_repeat"]},
                    {"path": C.PATHS["STAGNANT_SALES"]["name"], "n": r["path2_n"], "measure": "weekly sales, change vs holdout",
                     "value": f"{r['path2_sales_did_pct']:+.1f}%", "target": "+5%", "met": r["goal_met_sales"]},
                    {"path": C.PATHS["DISENGAGED"]["name"], "n": r["path3_n"], "measure": "using the service again",
                     "value": f"{r['path3_readoption_treated']:.0%} treated vs {r['path3_readoption_holdout']:.0%} holdout",
                     "target": "35%", "met": r["goal_met_readoption"]}],
                "pooled": {"treated": r["pooled_met_treated"], "holdout": r["pooled_met_holdout"],
                           "p": r["pooled_fisher_p_one_sided"], "significant": r["pooled_significant"]},
                "design": "Intention to treat: everyone assigned counts, including people who said no or were routed.",
            },
            "rows": rows, "people": people,
        }
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    data = build()
    with open(os.path.join(OUT, "group_view.json"), "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    rs = data["results"]
    print(f"Wrote outputs/group_view.json: {len(data['rows'])} people. Met own target: "
          f"{rs['pooled']['treated']} treated vs {rs['pooled']['holdout']} holdout (p = {rs['pooled']['p']}).")
