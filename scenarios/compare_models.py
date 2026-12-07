"""Compare barrier-extraction approaches on the 30 simulated interviews.

  python scenarios/compare_models.py            # A rules, A2 wider rules, B naive bayes, D hybrid (all local, free)
  python scenarios/compare_models.py --llm      # also C: Claude Haiku 5.5 (needs `pip install anthropic` + API key)
  python scenarios/compare_models.py --llm --model claude-sonnet-5-5

Ground truth comes from the hidden gt_barriers column, which only this evaluator reads.
"""
import csv, json, os, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
from worker.classifiers import RulesClassifier, NaiveBayesClassifier, HybridClassifier, LiveRulesClassifier  # noqa: E402

DATA = os.path.join(ROOT, "data")


def load():
    gt = {r["entrepreneur_id"]: set(r["gt_barriers"].split("|")) for r in csv.DictReader(open(os.path.join(DATA, "entrepreneurs.csv")))}
    notes = [json.loads(l) for l in open(os.path.join(DATA, "interviews.jsonl"))]
    return gt, notes


def score(clf, gt, notes, threshold=0.4):
    tp = fp = fn = 0
    per_label = {}
    t0 = time.perf_counter()
    errors = []
    for n in notes:
        pred = {k for k, v in clf.predict(n["text"]).items() if v >= threshold}
        true = gt[n["entrepreneur_id"]]
        tp += len(pred & true); fp += len(pred - true); fn += len(true - pred)
        for b in pred | true:
            d = per_label.setdefault(b, [0, 0, 0])
            d[0] += b in pred and b in true; d[1] += b in pred and b not in true; d[2] += b in true and b not in pred
        if pred != true:
            errors.append({"id": n["entrepreneur_id"], "missed": sorted(true - pred), "extra": sorted(pred - true)})
    secs = time.perf_counter() - t0
    p = tp / (tp + fp) if tp + fp else 0
    r = tp / (tp + fn) if tp + fn else 0
    f1 = 2 * p * r / (p + r) if p + r else 0
    exact = sum(1 for n in notes if {k for k, v in clf.predict(n["text"]).items() if v >= threshold} == gt[n["entrepreneur_id"]])
    return {"approach": clf.name, "precision": round(p, 3), "recall": round(r, 3), "f1": round(f1, 3),
            "exact_match": f"{exact}/{len(notes)}", "latency_ms_per_note": round(1000 * secs / len(notes), 3),
            "errors": errors[:8]}


def main():
    gt, notes = load()
    train = os.path.join(DATA, "barrier_train.jsonl")
    # A2 is the wider phrase list used only for typed answers in the interactive version (7 Dec).
    clfs = [RulesClassifier(), LiveRulesClassifier(), NaiveBayesClassifier(train), HybridClassifier(train)]
    results = []
    for c in clfs:
        r = score(c, gt, notes)
        r.update({"cost_usd_30_notes": 0.0, "privacy": "fully local, nothing leaves the device"})
        results.append(r)
    if "--llm" in sys.argv:
        from worker.classifiers import LLMClassifier
        model = sys.argv[sys.argv.index("--model") + 1] if "--model" in sys.argv else "claude-haiku-5-5"
        c = LLMClassifier(model)
        r = score(c, gt, notes)
        # score() calls predict twice per note; halve usage to report one pass
        r["latency_ms_per_note"] = round(1000 * c.usage["seconds"] / c.usage["calls"], 1)
        r["cost_usd_30_notes"] = round(c.cost_usd() / 2, 5)
        r["privacy"] = "text leaves the device; PII redacted first; check data-processing terms"
        r["approach"] = f"C_llm_{model}"
        results.append(r)
    else:
        # Keep a clearly labelled row so the comparison shows the AI model was not measured.
        results.append({"approach": "C_llm_claude-haiku-5-5", "not_run": True, "precision": None, "recall": None,
                        "f1": None, "exact_match": None, "latency_ms_per_note": None, "errors": [],
                        "cost_usd_30_notes": None,
                        "privacy": "text would leave the device (personal numbers removed first)",
                        "note": "not run: no API key was available. Run `python scenarios/compare_models.py --llm` to fill it in"})
    out = os.path.join(ROOT, "outputs", "model_comparison.json")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    json.dump(results, open(out, "w"), indent=2, ensure_ascii=False)
    print(f"{'approach':<28}{'P':>7}{'R':>7}{'F1':>7}{'exact':>8}{'ms/note':>10}{'$/30':>9}")
    for r in results:
        if r.get("not_run"):
            print(f"{r['approach']:<28}  {r['note']}"); continue
        print(f"{r['approach']:<28}{r['precision']:>7}{r['recall']:>7}{r['f1']:>7}{r['exact_match']:>8}"
              f"{r['latency_ms_per_note']:>10}{r['cost_usd_30_notes']:>9}")
    print("written", out)


if __name__ == "__main__":
    main()
