"""The simulated WORLD. It knows the hidden ground truth (gt_* columns); the worker does not.

It turns 'which interventions reached whom, by which channel, in which week' into weekly
metrics, using the effect sizes in config.EFFECTS (sourced where a source exists, labelled
ASSUMPTION where not). This stands in for weeks of real field time.

  Path 1  repeat rate (points)  matched fix: +6 x movability, ramps in over 3 weeks
  Path 2  weekly sales (Rs)     matched fix: +11% x movability, ramps in over 3 weeks
  Path 3  re-adoption           matched fix live: chance of coming back by week 7 = p x movability

Every effect is multiplied by 'reach': 1.0 for voice or an in-person visit, lower for a text SMS
to someone with low literacy (config.SMS_REACH). So a channel failure now changes outcomes.
"""
import random

from . import config as C
from .personalize import fits, profile_tags


def weekly_hazard(p_by_week7):
    p = max(0.0, min(0.999, p_by_week7))
    return 1 - (1 - p) ** (1 / 7)


# Logging a barrier for the Eko team or recording an exit changes nothing for the entrepreneur this period.
NO_EFFECT = {"structural_referral", "reasoned_exit"}


class World:
    def __init__(self, profiles, baseline, seed=7, effects=None, frictions=None):
        self.seed = seed
        # Added 11 Dec 2026. ASSUMPTIONS, no source:
        #  * a fix that does not suit the person (a market-day alert for a tailor who works from home) works
        #    like a fix for the wrong reason: almost no effect;
        #  * frictions: {eid: {intervention: what they would say}} - fixes this person cannot use in practice
        #    (for example the phone is with someone else all day). They have no effect. Only scenarios set them.
        self.tags = {p["entrepreneur_id"]: profile_tags(p) for p in profiles}
        self.frictions = {e: set(v) for e, v in (frictions or {}).items()}
        self.E = {**C.EFFECTS, **(effects or {})}
        rng = random.Random(seed)
        self.gt = {p["entrepreneur_id"]: {"segment": p["gt_segment"], "barriers": set(p["gt_barriers"].split("|")),
                                          "movability": float(p["gt_movability"])} for p in profiles}
        self.base_rate, self.base_sales = {}, {}
        for eid in self.gt:
            rows = [r for r in baseline if r["entrepreneur_id"] == eid]
            last4 = rows[-4:]
            self.base_rate[eid] = 100 * sum(r["repeat_customers"] / r["customers"] for r in last4) / len(last4)
            self.base_sales[eid] = sum(r["sales_inr"] for r in rows) / len(rows)
        self.declined = {eid for eid in self.gt if rng.random() < C.DECLINE_PROB}

    def week(self, w, active, reactivated):
        """active: {eid: [(intervention_id, weeks_active, reach), ...]} -> ({eid: metrics}, reactivated).
        Seeded by week, so a paused or resumed run gives identical numbers."""
        rng = random.Random(self.seed * 1000 + w)
        E = self.E
        reactivated = set(reactivated)
        out = {}
        for eid, g in self.gt.items():
            mov = g["movability"]
            rep_up, sales_up, p_readopt = 0.0, 0.0, E["readopt_p_none"]
            for iv, n_weeks, reach in active.get(eid, []):
                if eid in self.declined or iv in NO_EFFECT or iv in self.frictions.get(eid, ()):
                    continue
                matched = bool(set(C.INTERVENTIONS[iv]["targets"]) & g["barriers"]) and fits(iv, self.tags[eid])[0]
                ramp = min(n_weeks, 3) / 3
                if matched:
                    rep_up += ramp * E["repeat_pp_matched"] * mov * reach
                    sales_up += ramp * E["sales_pct_matched"] * mov * reach
                    p_readopt = max(p_readopt, E["readopt_p_matched"] * mov * reach)
                else:
                    rep_up += ramp * E["repeat_pp_mismatched"] * reach
                    sales_up += ramp * E["sales_pct_mismatched"] * reach
                    p_readopt = max(p_readopt, E["readopt_p_mismatched"] * reach)
            rep_up = min(rep_up, E["repeat_pp_cap"])
            sales_up = min(sales_up, E["sales_pct_cap"])
            # base_rate is the mean of baseline weeks 9-12 (centre 10.5); intervention week w is week 12 + w
            drift = C.NATURAL_DRIFT_PP[g["segment"]] * (w + 1.5)
            rate = max(3.0, self.base_rate[eid] + drift + rep_up + rng.gauss(0, C.NOISE_PP))
            sales = self.base_sales[eid] * (1 + sales_up / 100 + rng.gauss(0, C.SALES_NOISE_PCT / 100))
            if g["segment"] == "DISENGAGED":
                if eid not in reactivated and rng.random() < weekly_hazard(p_readopt):
                    reactivated.add(eid)
                svc = rng.randint(1, 3) if eid in reactivated else 0
            else:
                svc = rng.randint(2, 6)
            out[eid] = {"repeat_rate": round(rate, 2), "sales_inr": round(sales), "service_uses": svc}
        return out, sorted(reactivated)
