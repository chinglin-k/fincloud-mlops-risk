"""Champion / challenger promotion gate.

The challenger is the newest model in MODEL_ORDER that is not the champion
(today: LightGBM "lgbm" against the HistGradientBoosting "gbm" champion).
It replaces the champion only if every gate passes:
1. performance: the AUC uplift is statistically significant on the held-out
   set (paired bootstrap, 95% confidence interval lower bound > 0) and KS is
   not lower than the champion's;
2. risk appetite: the default rate inside the challenger's approve band is not
   more than APPROVE_BAND_TOLERANCE above the champion's (thresholds are
   re-validated during training, see src/train.py);
3. fairness non-regression: no monitored gap is more than FAIRNESS_TOLERANCE
   above the champion's gap (reports/fairness.json);
4. explainability: the challenger returns per-application factors;
5. export parity: the JSON tree model matches the trained model (checked during training).

The significance gate replaced a fixed "AUC uplift >= 0.01" rule (2026-12-05).
On this dataset the published AUC ceiling is about 0.78, so a fixed 0.01 margin
rejected even a well-tuned model whose uplift is clearly not noise, while a
lucky split could pass it. A confidence interval measures the uplift against
its own sampling error on the 7,500 held-out applications.

An absolute fairness ALERT (gap > 5 pp) does not block by itself, because it can
be shared by both models; it is listed under "requires_sign_off" so the model
risk owner must accept it when triggering the deployment workflow.
The result is written to reports/promotion.json and the latest registry entry.
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from score import score, thresholds  # noqa: E402

MODEL_ORDER = ("logistic", "gbm", "lgbm")  # oldest -> newest
TARGET = "default_next_month"
BOOTSTRAP_SAMPLES = 1000
BOOTSTRAP_SEED = 42
FAIRNESS_TOLERANCE = 0.01
# About one standard error of an approve-band default rate (~6.5%, ~2,000 approvals).
APPROVE_BAND_TOLERANCE = 0.005
MAX_PARITY_ERROR = 1e-12
PREDICTIONS = ROOT / "data/curated/test_predictions.csv"


def default_challenger(champion, available=MODEL_ORDER):
    """Newest model, among those that were evaluated, that is not the champion."""
    return next(k for k in reversed(MODEL_ORDER) if k != champion and k in available)


def auc_uplift_ci(y, champion_pd, challenger_pd, samples=BOOTSTRAP_SAMPLES, seed=BOOTSTRAP_SEED):
    """Paired bootstrap of AUC(challenger) - AUC(champion): point estimate and 95% interval."""
    y, a, b = np.asarray(y), np.asarray(champion_pd), np.asarray(challenger_pd)
    rng = np.random.default_rng(seed)
    deltas = []
    for _ in range(samples):
        i = rng.integers(0, len(y), len(y))
        if y[i].min() == y[i].max():
            continue
        deltas.append(roc_auc_score(y[i], b[i]) - roc_auc_score(y[i], a[i]))
    low, high = np.percentile(deltas, [2.5, 97.5])
    return round(roc_auc_score(y, b) - roc_auc_score(y, a), 4), round(float(low), 4), round(float(high), 4)


def approve_default_rate(y, pd_values, model):
    approve = np.asarray(pd_values) < thresholds(model)[0]
    return round(float(np.asarray(y)[approve].mean()), 4) if approve.any() else 0.0


def gaps(fairness, kind):
    attrs = fairness["models"][kind]["attributes"]
    return {f"{a}.{m}": g["gap"] for a, r in attrs.items() for m, g in r["gaps"].items()}


def decide(metrics, fairness, champion, models_dir=ROOT / "models", sample=None, predictions=None, challenger=None):
    challenger = challenger or default_challenger(champion, fairness["models"])
    predictions = pd.read_csv(PREDICTIONS) if predictions is None else predictions
    y = predictions[TARGET].values
    models = {k: json.loads(Path(models_dir, f"{k}_model.json").read_text()) for k in (champion, challenger)}
    gates = []
    uplift, low, high = auc_uplift_ci(y, predictions[f"pd_{champion}"], predictions[f"pd_{challenger}"])
    gates.append({"gate": "auc_uplift_significant", "value": {"uplift": uplift, "ci95": [low, high]},
                  "required": f"paired bootstrap ({BOOTSTRAP_SAMPLES}x) 95% CI lower bound > 0", "passed": low > 0})
    ks_delta = round(metrics[challenger]["ks"] - metrics[champion]["ks"], 4)
    gates.append({"gate": "ks_not_lower", "value": ks_delta, "required": ">= 0", "passed": ks_delta >= 0})
    champ_dr = approve_default_rate(y, predictions[f"pd_{champion}"], models[champion])
    chall_dr = approve_default_rate(y, predictions[f"pd_{challenger}"], models[challenger])
    gates.append({"gate": "approve_band_default_rate", "value": {"champion": champ_dr, "challenger": chall_dr},
                  "required": f"challenger <= champion + {APPROVE_BAND_TOLERANCE}",
                  "passed": chall_dr <= champ_dr + APPROVE_BAND_TOLERANCE})
    champ_gaps, chall_gaps = gaps(fairness, champion), gaps(fairness, challenger)
    worse = {k: round(chall_gaps[k] - champ_gaps[k], 4) for k in chall_gaps if chall_gaps[k] - champ_gaps[k] > FAIRNESS_TOLERANCE}
    gates.append({"gate": "fairness_non_regression", "value": worse or "none",
                  "required": f"no gap more than {FAIRNESS_TOLERANCE} above champion", "passed": not worse})
    sample = sample or json.loads((ROOT / "aws/sample_request.json").read_text())
    factors = score(models[challenger], sample)["factor_contributions"]
    gates.append({"gate": "per_case_explanation", "value": len(factors), "required": ">= 1 factor", "passed": bool(factors)})
    if challenger in ("gbm", "lgbm"):
        parity = metrics.get(f"{challenger}_json_max_absolute_error", float("inf"))
        gates.append({"gate": "json_export_parity", "value": parity, "required": f"<= {MAX_PARITY_ERROR}",
                      "passed": parity <= MAX_PARITY_ERROR})
    promoted = all(g["passed"] for g in gates)
    new_champion = challenger if promoted else champion
    return {"previous_champion": champion, "challenger": challenger, "promoted": promoted,
            "champion": new_champion, "gates": gates,
            "requires_sign_off": fairness["models"][new_champion]["alerts"],
            "next_step": "Model risk owner triggers the deploy workflow; it deploys the champion and keeps rollback."}


def main(models_dir=ROOT / "models", reports_dir=ROOT / "reports", incumbent=None, challenger=None):
    metrics = json.loads(Path(reports_dir, "metrics.json").read_text())
    fairness = json.loads(Path(reports_dir, "fairness.json").read_text())
    reg_path = Path(models_dir, "registry.json")
    registry = json.loads(reg_path.read_text())
    latest = registry[-1]
    # --incumbent replays the gate from a chosen champion (e.g. to demo the switch again).
    result = decide(metrics, fairness, incumbent or latest.get("champion", "logistic"), models_dir, challenger=challenger)
    result["model_version"] = latest["version"]
    latest.update(champion=result["champion"], promotion=result,
                  status="champion_selected" if latest.get("status") != "rejected" else "rejected")
    reg_path.write_text(json.dumps(registry, indent=2))
    Path(reports_dir, "promotion.json").write_text(json.dumps(result, indent=2))
    print(json.dumps({k: result[k] for k in ["previous_champion", "challenger", "promoted", "champion", "requires_sign_off"]}))
    return result


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--incumbent", choices=MODEL_ORDER, help="Evaluate as if this model were the champion")
    parser.add_argument("--challenger", choices=MODEL_ORDER, help="Default: newest model that is not the champion")
    args = parser.parse_args()
    main(incumbent=args.incumbent, challenger=args.challenger)
