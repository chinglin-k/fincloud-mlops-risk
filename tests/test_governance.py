"""Fairness monitoring and champion/challenger promotion gates."""
import json

import pandas as pd
import pytest

from src.fairness import group_metrics, report
from src.promote import decide

SAMPLE = {"x": 1.0}


def frame():
    # Group A: 4 applicants, 2 approved (PD < 0.1), 2 defaulters both routed to review.
    # Group B: 4 applicants, 0 approved, 2 defaulters both routed to review.
    return pd.DataFrame({"pd": [0.05, 0.05, 0.5, 0.6, 0.2, 0.2, 0.5, 0.6],
                         "default_next_month": [0, 0, 1, 1, 0, 0, 1, 1],
                         "group": list("AAAABBBB")})


def test_group_gaps_and_alert():
    result = group_metrics(frame(), "pd", 0.1, "group")
    assert result["groups"]["A"]["approve_recommendation_rate"] == 0.5
    assert result["groups"]["B"]["approve_recommendation_rate"] == 0.0
    assert result["gaps"]["approve_recommendation_rate"] == {"gap": 0.5, "status": "ALERT"}
    assert result["gaps"]["default_capture_rate"] == {"gap": 0.0, "status": "OK"}


def test_report_joins_by_token_and_never_needs_model_inputs(tmp_path):
    tokens = [f"t{i}" for i in range(8)]
    preds = pd.DataFrame({"customer_token": tokens, "default_next_month": [0, 1] * 4,
                          "pd_logistic": [0.05, 0.5] * 4, "pd_gbm": [0.05, 0.5] * 4})
    attrs = pd.DataFrame({"customer_token": tokens, "sex": [1, 2] * 4, "education": 1, "marriage": 1,
                          "age": [25, 35, 45, 55] * 2})
    preds.to_csv(tmp_path / "p.csv", index=False)
    attrs.to_csv(tmp_path / "a.csv", index=False)
    model = {"thresholds": {"recommend_approve_below": 0.1, "enhanced_review_from": 0.35}}
    for kind in ["logistic", "gbm"]:
        (tmp_path / f"{kind}_model.json").write_text(json.dumps(model))
    out = report(tmp_path / "p.csv", tmp_path / "a.csv", tmp_path, tmp_path / "f.json")
    assert out["n"] == 8
    assert set(out["models"]["gbm"]["attributes"]) == {"sex", "age_band"}


def fairness(champion_gap, challenger_gap):
    def model(gap):
        gaps = {"approve_recommendation_rate": {"gap": gap, "status": "ALERT" if gap > 0.05 else "OK"},
                "default_capture_rate": {"gap": 0.01, "status": "OK"}}
        return {"attributes": {"age_band": {"gaps": gaps}},
                "alerts": ["age_band.approve_recommendation_rate"] if gap > 0.05 else []}
    return {"models": {"logistic": model(champion_gap), "gbm": model(challenger_gap)}}


@pytest.fixture
def models(tmp_path):
    logistic = {"model_type": "logistic", "version": "l", "features": ["x"], "scaler_mean": [0.0], "scaler_scale": [1.0],
                "coef": [1.0], "intercept": 0.0, "thresholds": {"recommend_approve_below": 0.1, "enhanced_review_from": 0.35}}
    gbm = {"model_type": "gbm", "format_version": 2, "version": "g", "features": ["x"], "baseline": 0.0,
           "thresholds": logistic["thresholds"],
           "trees": [[{"value": 0, "count": 10, "feature": 0, "threshold": 0.0, "left": 1, "right": 2, "leaf": False},
                      {"value": -1.0, "count": 5, "feature": 0, "threshold": 0, "left": 0, "right": 0, "leaf": True},
                      {"value": 1.0, "count": 5, "feature": 0, "threshold": 0, "left": 0, "right": 0, "leaf": True}]]}
    for name, m in {"logistic": logistic, "gbm": gbm}.items():
        (tmp_path / f"{name}_model.json").write_text(json.dumps(m))
    return tmp_path


METRICS = {"logistic": {"auc": 0.71, "ks": 0.37}, "gbm": {"auc": 0.78, "ks": 0.42}, "gbm_json_max_absolute_error": 1e-16}


def test_better_and_no_less_fair_challenger_is_promoted(models):
    result = decide(METRICS, fairness(0.11, 0.11), "logistic", models, SAMPLE)
    assert result["promoted"] and result["champion"] == "gbm"
    # A shared absolute alert is escalated for human sign-off, not silently accepted.
    assert result["requires_sign_off"] == ["age_band.approve_recommendation_rate"]


def test_fairness_regression_blocks_promotion(models):
    result = decide(METRICS, fairness(0.02, 0.08), "logistic", models, SAMPLE)
    assert not result["promoted"] and result["champion"] == "logistic"
    assert next(g for g in result["gates"] if g["gate"] == "fairness_non_regression")["passed"] is False


def test_small_uplift_or_parity_failure_blocks_promotion(models):
    small = {**METRICS, "gbm": {"auc": 0.715, "ks": 0.42}}
    assert not decide(small, fairness(0.02, 0.02), "logistic", models, SAMPLE)["promoted"]
    broken = {**METRICS, "gbm_json_max_absolute_error": 1e-6}
    assert not decide(broken, fairness(0.02, 0.02), "logistic", models, SAMPLE)["promoted"]


def test_champion_can_switch_back(models):
    reverse = {"logistic": {"auc": 0.80, "ks": 0.45}, "gbm": {"auc": 0.78, "ks": 0.42}}
    result = decide(reverse, fairness(0.02, 0.02), "gbm", models, SAMPLE)
    assert result["challenger"] == "logistic" and result["promoted"]
