"""Champion / challenger promotion gate.

The challenger replaces the champion only if every gate passes:
1. performance: AUC uplift >= MIN_AUC_UPLIFT and KS not lower than the champion;
2. fairness non-regression: no monitored gap is more than FAIRNESS_TOLERANCE
   above the champion's gap (reports/fairness.json);
3. explainability: the challenger returns per-application factors;
4. export parity: the JSON model matches sklearn (checked during training).

An absolute fairness ALERT (gap > 5 pp) does not block by itself, because it can
be shared by both models; it is listed under "requires_sign_off" so the model
risk owner must accept it when triggering the deployment workflow.
The result is written to reports/promotion.json and the latest registry entry.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from score import score  # noqa: E402

MIN_AUC_UPLIFT = 0.01
FAIRNESS_TOLERANCE = 0.01
MAX_PARITY_ERROR = 1e-12


def gaps(fairness, kind):
    attrs = fairness["models"][kind]["attributes"]
    return {f"{a}.{m}": g["gap"] for a, r in attrs.items() for m, g in r["gaps"].items()}


def decide(metrics, fairness, champion, models_dir=ROOT / "models", sample=None):
    challenger = "gbm" if champion == "logistic" else "logistic"
    gates = []
    uplift = round(metrics[challenger]["auc"] - metrics[champion]["auc"], 4)
    gates.append({"gate": "auc_uplift", "value": uplift, "required": f">= {MIN_AUC_UPLIFT}", "passed": uplift >= MIN_AUC_UPLIFT})
    ks_delta = round(metrics[challenger]["ks"] - metrics[champion]["ks"], 4)
    gates.append({"gate": "ks_not_lower", "value": ks_delta, "required": ">= 0", "passed": ks_delta >= 0})
    champ_gaps, chall_gaps = gaps(fairness, champion), gaps(fairness, challenger)
    worse = {k: round(chall_gaps[k] - champ_gaps[k], 4) for k in chall_gaps if chall_gaps[k] - champ_gaps[k] > FAIRNESS_TOLERANCE}
    gates.append({"gate": "fairness_non_regression", "value": worse or "none",
                  "required": f"no gap more than {FAIRNESS_TOLERANCE} above champion", "passed": not worse})
    model = json.loads(Path(models_dir, f"{challenger}_model.json").read_text())
    sample = sample or json.loads((ROOT / "aws/sample_request.json").read_text())
    factors = score(model, sample)["factor_contributions"]
    gates.append({"gate": "per_case_explanation", "value": len(factors), "required": ">= 1 factor", "passed": bool(factors)})
    if challenger == "gbm":
        parity = metrics.get("gbm_json_max_absolute_error", float("inf"))
        gates.append({"gate": "json_export_parity", "value": parity, "required": f"<= {MAX_PARITY_ERROR}",
                      "passed": parity <= MAX_PARITY_ERROR})
    promoted = all(g["passed"] for g in gates)
    new_champion = challenger if promoted else champion
    return {"previous_champion": champion, "challenger": challenger, "promoted": promoted,
            "champion": new_champion, "gates": gates,
            "requires_sign_off": fairness["models"][new_champion]["alerts"],
            "next_step": "Model risk owner triggers the deploy workflow; it deploys the champion and keeps rollback."}


def main(models_dir=ROOT / "models", reports_dir=ROOT / "reports", incumbent=None):
    metrics = json.loads(Path(reports_dir, "metrics.json").read_text())
    fairness = json.loads(Path(reports_dir, "fairness.json").read_text())
    reg_path = Path(models_dir, "registry.json")
    registry = json.loads(reg_path.read_text())
    latest = registry[-1]
    # --incumbent replays the gate from a chosen champion (e.g. to demo the switch again).
    result = decide(metrics, fairness, incumbent or latest.get("champion", "logistic"), models_dir)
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
    parser.add_argument("--incumbent", choices=["logistic", "gbm"], help="Evaluate as if this model were the champion")
    main(incumbent=parser.parse_args().incumbent)
