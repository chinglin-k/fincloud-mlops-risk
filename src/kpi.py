"""Measured KPIs and pain-point numbers for the final report, with denominators.

Uses the held-out test predictions written by src/train.py (7,500 applicants)
and the champion chosen by src/promote.py. Writes reports/kpi.json.
"""
import json
import sys
from collections import Counter
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from score import probability, thresholds  # noqa: E402
from clean import FEATURES, TARGET  # noqa: E402


def rate(numerator, denominator):
    return {"numerator": int(numerator), "denominator": int(denominator), "rate": round(numerator / denominator, 4)}


EXPLANATION_SAMPLE = 500  # pure-Python TreeSHAP on 658 trees takes ~0.25 s per applicant


def explanation_locality(model, frame, sample=EXPLANATION_SAMPLE, seed=42):
    """Compare each applicant's own top factors with one global ranking (mean |contribution|).

    Uses a seeded random sample of the held-out applicants; denominators are reported."""
    if len(frame) > sample:
        frame = frame.sample(sample, random_state=seed)
    local = [probability(model, row)[1] for row in frame[FEATURES].to_dict("records")]
    totals = Counter()
    for c in local:
        totals.update({f: abs(v) for f, v in c.items()})
    global_top = [f for f, _ in totals.most_common(3)]
    tops = [sorted(c, key=lambda f: -abs(c[f]))[:3] for c in local]
    n = len(tops)
    return {"global_top3": global_top,
            "top1_differs_from_global": rate(sum(t[0] != global_top[0] for t in tops), n),
            "top3_set_differs_from_global": rate(sum(set(t) != set(global_top) for t in tops), n),
            "distinct_top3_sets": len({tuple(sorted(t)) for t in tops})}


def main(reports=ROOT / "reports", models=ROOT / "models", data=ROOT / "data/curated"):
    promotion = json.loads(Path(reports, "promotion.json").read_text())
    metrics = json.loads(Path(reports, "metrics.json").read_text())
    champion = promotion["champion"]
    model = json.loads(Path(models, f"{champion}_model.json").read_text())
    approve_below, enhanced_from = thresholds(model)
    preds = pd.read_csv(Path(data, "test_predictions.csv"))
    features = pd.read_csv(Path(data, "features.csv")).set_index("customer_token")
    test = features.loc[preds["customer_token"]].reset_index()
    pd_col = f"pd_{champion}"
    y = preds[TARGET]
    approve = preds[pd_col] < approve_below
    defaulters = y == 1
    out = {
        "population": "UCI 350 held-out test set (stratified 25%, seed 42)",
        "champion": champion, "model_version": promotion["model_version"],
        "kpi_auc": {"value": metrics[champion]["auc"], "n_test": metrics["n_test"], "defaulters": int(defaulters.sum())},
        "kpi_default_capture": rate((defaulters & ~approve).sum(), defaulters.sum()),
        "kpi_missed_defaults_among_approve_recommendations": rate((defaulters & approve).sum(), approve.sum()),
        "officer_review_workload": rate((~approve).sum(), len(preds)),
        "enhanced_review_share": rate((preds[pd_col] >= enhanced_from).sum(), len(preds)),
        "explanation_locality": explanation_locality(model, test),
    }
    Path(reports, "kpi.json").write_text(json.dumps(out, indent=2) + "\n")
    print(json.dumps(out, indent=2))
    return out


if __name__ == "__main__":
    main()
