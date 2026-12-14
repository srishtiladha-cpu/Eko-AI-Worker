"""Does understanding the entrepreneur actually move the Goal metrics? Ablation over 30 simulated worlds.

  python scenarios/ablation.py

Variants (same data, same humans, different worker capabilities):
  V0_segment_only      ignores interviews; picks interventions from the segment alone
  V1_rules_no_clarify  extracts barriers from interviews, never asks the entrepreneur
  V2_full              V1 + asks a 1-question keypad clarification on her path when unsure + progress reviews  (the worker)
  V3_full_no_adapt     V2 without the progress reviews (no re-planning)
  V4_oracle            perfect knowledge of true barriers (evaluation-only upper bound)
  V5_no_personalise    V2 without the profile check (fixes chosen by reason only, as on 6 Dec)     added 11 Dec 2026
  V6_keyword_reading   V2 reading reasons with keyword rules only, no language-model layer         added 11 Dec 2026
  V7_phone_trouble     V2 in a harder world: people who share a phone or have only a keypad phone cannot use
                       phone-based help (sending drafts, voice-set lists), and say so only when asked   (ASSUMPTION)
  V8_phone_trouble_no_reviews   the same harder world, without progress reviews

Since 11 Dec the default worker reads reasons with the language-model layer (offline stand-in, keyword
fallback), checks each fix against the person's profile, and re-plans when someone is behind at two
progress reviews in a row. V1 and V0 keep their old meaning but now also use the language-model layer.
"""
import json, os, statistics, sys
os.environ.setdefault("EKO_FAST_DB", "1")
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT); sys.path.insert(0, HERE)
from run_scenarios import drive, evaluate  # noqa: E402

VARIANTS = {"V0_segment_only": {"barriers_off": True},
            "V1_rules_no_clarify": {"no_clarify": True},
            "V2_full": {},
            "V3_full_no_adapt": {"no_adapt": True},
            "V4_oracle": {"oracle_barriers": True},
            "V5_no_personalise": {"no_personalize": True},
            "V6_keyword_reading": {"classifier": "rules"},
            "V7_phone_trouble": {"phone_trouble": True},
            "V8_phone_trouble_no_reviews": {"phone_trouble": True, "no_adapt": True}}


def phone_frictions():
    """V7/V8: phone-based fixes do not work for people whose records show a shared or keypad phone."""
    import csv
    from worker import config as C
    from worker.personalize import profile_tags
    say = {"shared": "The phone is not with me during the day, so I could not send anything.",
           "feature": "On my small keypad phone I could not do these phone things."}
    out = {}
    for r in csv.DictReader(open(os.path.join(ROOT, "data", "entrepreneurs.csv"))):
        ph = profile_tags(r)["phone"]
        if ph in say:
            out[r["entrepreneur_id"]] = {iv: say[ph] for iv, v in C.INTERVENTIONS.items() if v.get("needs_phone")}
    return out
SEEDS = range(1, 31)


def main():
    import run_scenarios as rs
    out = {}
    for v, opt in VARIANTS.items():
        rows, matches = [], []
        from worker import humans
        humans.SCENARIO_FRICTIONS.clear()
        if opt.pop("phone_trouble", False):
            fr = phone_frictions()
            humans.SCENARIO_FRICTIONS.update(fr)
            opt = {**opt, "frictions": fr}
        for seed in SEEDS:
            name = f"abl_{v}_{seed}"
            rs.SCENARIOS[name] = {"about": v, "options": {**opt, "world_seed": seed}}
            w, c, cy = drive(name, rs.SCENARIOS[name])
            r = evaluate(name, w, c, cy)
            rows.append(r["results"]); matches.append(r["match_rate"] or 0)
            import shutil; w.m.db.close(); shutil.rmtree(w.out, ignore_errors=True)
        m = lambda k: round(statistics.mean(x[k] for x in rows), 2)
        out[v] = {"repeat_lift_pp": m("path1_repeat_did_pp"), "sales_lift_pct": m("path2_sales_did_pct"),
                  "readoption_treated": m("path3_readoption_treated"),
                  "worlds_meeting_all_three": f"{sum(x['goal_met_repeat'] and x['goal_met_sales'] and x['goal_met_readoption'] for x in rows)}/{len(rows)}",
                  "pooled_significant": f"{sum(x['pooled_significant'] for x in rows)}/{len(rows)}",
                  "match_rate_mean": round(statistics.mean(matches), 2)}
        print(f"{v:<22} repeat {out[v]['repeat_lift_pp']:>5}  sales {out[v]['sales_lift_pct']:>5}%  "
              f"readopt {out[v]['readoption_treated']:<5} pooled sig {out[v]['pooled_significant']:<6} "
              f"match {out[v]['match_rate_mean']}")
    json.dump(out, open(os.path.join(ROOT, "outputs", "ablation.json"), "w"), indent=2)


if __name__ == "__main__":
    main()
