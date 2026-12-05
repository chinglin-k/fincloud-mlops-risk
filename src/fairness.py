"""Fairness monitoring (US9) on the held-out test set.

Sensitive attributes never enter the model. They are stored separately in
data/curated/fairness_attrs.csv and joined here by pseudonymous token, only to
measure group outcomes for both the champion and the challenger.

Metrics per group:
- approve_recommendation_rate: share with PD below the approve band (demographic parity);
- default_capture_rate: share of actual defaulters routed to officer review (equal opportunity).
A gap above 5 percentage points between groups raises an ALERT (US9 acceptance).
"""
import json
from pathlib import Path
import pandas as pd
from src.clean import TARGET
from src.score import thresholds

GAP_ALERT = 0.05
SEX = {1: "male", 2: "female"}
KINDS = ("logistic", "gbm", "lgbm")
AGE_BINS, AGE_LABELS = [0, 29, 39, 49, 200], ["<30", "30-39", "40-49", "50+"]


def group_metrics(frame, pd_col, approve_below, attribute):
    approve = frame[pd_col] < approve_below
    rows = {}
    for group, part in frame.groupby(attribute, observed=True):
        defaulters = part[part[TARGET] == 1]
        rows[str(group)] = {
            "n": int(len(part)), "defaulters": int(len(defaulters)),
            "approve_recommendation_rate": round(float(approve[part.index].mean()), 4),
            "default_capture_rate": round(float((~approve[defaulters.index]).mean()), 4) if len(defaulters) else None,
        }
    gaps = {}
    for metric in ["approve_recommendation_rate", "default_capture_rate"]:
        values = [g[metric] for g in rows.values() if g[metric] is not None]
        gap = round(max(values) - min(values), 4)
        gaps[metric] = {"gap": gap, "status": "ALERT" if gap > GAP_ALERT else "OK"}
    return {"groups": rows, "gaps": gaps}


def report(pred_csv="data/curated/test_predictions.csv", attrs_csv="data/curated/fairness_attrs.csv",
           models="models", out="reports/fairness.json"):
    frame = pd.read_csv(pred_csv).merge(pd.read_csv(attrs_csv), on="customer_token", how="inner", validate="one_to_one")
    frame["sex"] = frame["sex"].map(SEX).fillna("other")
    frame["age_band"] = pd.cut(frame["age"], AGE_BINS, labels=AGE_LABELS)
    result = {"population": "held-out test set", "n": int(len(frame)), "gap_alert_threshold": GAP_ALERT,
              "note": "Sensitive attributes are used only for monitoring, never as model inputs.", "models": {}}
    for kind in (k for k in KINDS if f"pd_{k}" in frame):
        approve_below, _ = thresholds(json.loads(Path(models, f"{kind}_model.json").read_text()))
        per_attr = {a: group_metrics(frame, f"pd_{kind}", approve_below, a) for a in ["sex", "age_band"]}
        alerts = [f"{a}.{m}" for a, r in per_attr.items() for m, g in r["gaps"].items() if g["status"] == "ALERT"]
        result["models"][kind] = {"attributes": per_attr, "alerts": alerts}
    Path(out).parent.mkdir(exist_ok=True)
    Path(out).write_text(json.dumps(result, indent=2))
    print(json.dumps({k: v["alerts"] for k, v in result["models"].items()}))
    return result


if __name__ == "__main__":
    report()
