"""Side-by-side: keyword rules vs naive Bayes vs a language model, on four sets of text (added 11 Dec 2026).

  python scenarios/compare_classifiers.py                  # offline: rules, naive Bayes, the offline model stand-in
  python scenarios/compare_classifiers.py --llm claude     # also Claude Haiku 5.5 (needs a key; costs a little)
  python scenarios/compare_classifiers.py --llm openai     # also gpt-4.1-mini (needs a key; costs a little)
  python scenarios/compare_classifiers.py --llm gemini     # also Google Gemini (free key in GEMINI_API_KEY;
                                                           # about 100 calls, roughly 7 minutes on the free tier)
  python scenarios/compare_classifiers.py --llm gemini --all-sets   # also the 185-sentence training set

Test sets
  paraphrases    40 re-worded sentences written 11 Dec where the keywords mostly fail (data/barrier_paraphrases.jsonl).
                 Written by the same author as the offline stand-in: its score here is optimistic.
  interviews     the 30 check-in notes the worker reads in the batch runs (truth: hidden gt_barriers).
  personas       the 30 third-person problem descriptions from the persona spreadsheet (written before this
                 work, never used to write any rule). Truth: one main reason each.
  training       the 185 labelled snippets naive Bayes learns from: naive Bayes is tested on its own training
                 data here, so its score on this set is not a fair test.

Writes outputs/classifier_comparison.json and .md
"""
import csv, json, os, sys, time

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
from worker.classifiers import (FallbackClassifier, LiveRulesClassifier, ModelClassifier,  # noqa: E402
                                NaiveBayesClassifier, RulesClassifier)

DATA, OUT = os.path.join(ROOT, "data"), os.path.join(ROOT, "outputs")


def load_sets():
    gt = {r["entrepreneur_id"]: set(r["gt_barriers"].split("|")) for r in csv.DictReader(open(os.path.join(DATA, "entrepreneurs.csv")))}
    sets = {}
    sets["paraphrases"] = [(r["id"], r["text"], set(r["labels"])) for r in map(json.loads, open(os.path.join(DATA, "barrier_paraphrases.jsonl")))]
    sets["interviews"] = [(n["entrepreneur_id"], n["text"], gt[n["entrepreneur_id"]])
                          for n in map(json.loads, open(os.path.join(DATA, "interviews.jsonl")))]
    sets["personas"] = [(r["persona_id"], r["hidden_barrier"], gt[r["persona_id"]])
                        for r in csv.DictReader(open(os.path.join(DATA, "personas.csv")))]
    sets["training"] = [(str(i), r["text"], set() if r["label"] == "none" else {r["label"]})
                        for i, r in enumerate(map(json.loads, open(os.path.join(DATA, "barrier_train.jsonl"))))]
    return sets


def score(clf, items, threshold=0.4):
    tp = fp = fn = exact = found = with_label = false_alarm = empty_items = 0
    errors = []
    t0 = time.perf_counter()
    for iid, text, true in items:
        pred = {k for k, v in clf.predict(text).items() if v >= threshold}
        tp += len(pred & true); fp += len(pred - true); fn += len(true - pred)
        exact += pred == true
        if true:
            with_label += 1; found += bool(pred & true)
        else:
            empty_items += 1; false_alarm += bool(pred)
        if pred != true and len(errors) < 6:
            errors.append({"id": iid, "text": text[:120], "truth": sorted(true), "read": sorted(pred)})
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    return {"precision": round(p, 2), "recall": round(r, 2), "f1": round(2 * p * r / (p + r), 2) if p + r else 0.0,
            "exact": f"{exact}/{len(items)}", "found_a_true_reason": f"{found}/{with_label}",
            "false_alarms_on_no_reason": f"{false_alarm}/{empty_items}" if empty_items else "-",
            "ms_per_text": round(1000 * (time.perf_counter() - t0) / len(items), 2), "errors": errors}


class SafeClassifier:
    """A real model's failed call (rate limit after all retries, network) counts as 'read nothing'."""

    def __init__(self, c):
        self.c, self.name, self.llm, self.failures = c, c.name, c.llm, 0

    def predict(self, text):
        try:
            return self.c.predict(text)
        except Exception as e:
            self.failures += 1
            print(f"   ({self.llm.provider} failed on one text: {str(e)[:120]})", file=sys.stderr)
            return {}


def main():
    train = os.path.join(DATA, "barrier_train.jsonl")
    clfs = [RulesClassifier(), LiveRulesClassifier(), NaiveBayesClassifier(train), ModelClassifier(provider="mock"),
            FallbackClassifier(ModelClassifier(provider="mock"), LiveRulesClassifier())]
    sets = load_sets()
    real = None
    if "--llm" in sys.argv:
        prov = sys.argv[sys.argv.index("--llm") + 1]
        from worker.llm_tasks import make_llm
        # No silent fallback to the stand-in here: a failed call counts as "read nothing", so the numbers are
        # the real model's own. The same answers (cached) feed the "+ keyword fallback" row: no extra calls.
        real = ModelClassifier(make_llm(prov, fallback=False), cache=True)
        clfs += [real, FallbackClassifier(real, LiveRulesClassifier())]
        if "--all-sets" not in sys.argv:
            sets.pop("training", None)       # 185 more calls, and not a fair test for naive Bayes anyway
        clfs = [SafeClassifier(c) if c is real else c for c in clfs]
    res = {"note": ("E_model_mock is the OFFLINE STAND-IN for a language model, not a real model. Its scores show "
                    "the pipeline works; they are not a measurement of Claude, GPT or Gemini. Run with --llm gemini "
                    "(free key), --llm claude or --llm openai for real numbers."), "results": {}}
    for c in clfs:
        res["results"][c.name] = {s: score(c, items) for s, items in sets.items()}
        if getattr(c, "llm", None) is not None and c.llm.provider != "mock":
            res["results"][c.name]["cost_usd"] = round(c.llm.cost_usd(), 4)
            res["results"][c.name]["failed_calls"] = getattr(c, "failures", 0)
    os.makedirs(OUT, exist_ok=True)
    json.dump(res, open(os.path.join(OUT, "classifier_comparison.json"), "w"), indent=2, ensure_ascii=False)

    nice = {"A_rules": "Keyword rules (batch)", "A2_live_rules": "Wider keyword rules (game)",
            "B_naive_bayes": "Naive Bayes", "E_model_mock": "Offline model stand-in",
            "E_model_mock+fallback_A2_live_rules": "Stand-in, keyword fallback"}
    if real is not None:
        nice[real.name] = f"{real.llm.provider.title()} ({real.llm.model})"
        nice[f"{real.name}+fallback_A2_live_rules"] = f"{real.llm.provider.title()}, keyword fallback"
    lines = ["# Reading reasons from text: side by side", "",
             "Generated by `python scenarios/compare_classifiers.py`. F1 balances catching real reasons against "
             "false alarms (1.0 is perfect). 'Found' = texts where at least one true reason was read.", "",
             "**Read this first.** The 'offline model stand-in' is not a language model. It is a hand-written "
             "reader that looks for ideas (care duties, fear, contacting customers...) together in one sentence and "
             "skips negated ones. It lets the demo run with no API key. Its numbers are not Claude's or GPT's numbers, "
             "and on the paraphrase set they are optimistic because the same author wrote the set and the reader. "
             "For real numbers run `python scenarios/compare_classifiers.py --llm gemini` (free key), or "
             "`--llm claude` / `--llm openai`.", ""]
    for s in sets:
        lines += [f"## {s} ({len(sets[s])} texts)", "", "| Approach | Precision | Recall | F1 | Exact | Found | False alarms |",
                  "|---|---|---|---|---|---|---|"]
        for name, r in res["results"].items():
            x = r[s]
            lines.append(f"| {nice.get(name, name)} | {x['precision']} | {x['recall']} | {x['f1']} | {x['exact']} | "
                         f"{x['found_a_true_reason']} | {x['false_alarms_on_no_reason']} |")
        lines.append("")
    lines += ["Naive Bayes on the 'training' set is tested on the sentences it learned from, so that row is not a fair test.", ""]
    open(os.path.join(OUT, "classifier_comparison.md"), "w").write("\n".join(lines))
    for s in sets:
        print(f"\n{s}")
        for name, r in res["results"].items():
            x = r[s]
            print(f"  {nice.get(name, name):<28} F1 {x['f1']:<5} exact {x['exact']:<8} found {x['found_a_true_reason']:<8} false alarms {x['false_alarms_on_no_reason']}")
    print("\nwritten outputs/classifier_comparison.json and .md")


if __name__ == "__main__":
    main()
