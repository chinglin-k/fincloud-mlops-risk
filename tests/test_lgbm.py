"""LightGBM model: shared feature builder, JSON export parity, TreeSHAP and threshold re-validation."""
import json

import lightgbm as lgb
import numpy as np
import pytest

from src.clean import FEATURES, SENSITIVE
from src.export_lgbm import export_lgbm
from src.features import BASE, DERIVED, ENGINEERED, engineer
from src.score import evaluate, margin, score
from src.train import revalidate_thresholds

THRESHOLDS = {"recommend_approve_below": 0.1, "enhanced_review_from": 0.35}
SAMPLE = json.loads(open("aws/sample_request.json").read())


def test_feature_list_is_the_training_schema_without_sensitive_attributes():
    assert BASE == FEATURES and len(ENGINEERED) == 61 and len(set(ENGINEERED)) == 61
    assert not set(ENGINEERED) & set(SENSITIVE)


def test_engineered_values_by_hand():
    app = {"limit_bal": 10000, "pay_0": 2, "pay_2": 1, "pay_3": 0, "pay_4": -1, "pay_5": -2, "pay_6": 0,
           "bill_amt1": 5000, "bill_amt2": 4000, "bill_amt3": 3000, "bill_amt4": 0, "bill_amt5": -100, "bill_amt6": 2000,
           "pay_amt1": 0, "pay_amt2": 1000, "pay_amt3": 3000, "pay_amt4": 0, "pay_amt5": 0, "pay_amt6": 500}
    x = dict(zip(ENGINEERED, engineer(app)))
    assert x["n_late"] == 2 and x["max_delay"] == 2 and x["late_streak_recent"] == 2 and x["months_since_late"] == 0
    assert x["util1"] == 0.5 and x["util_max"] == 0.5 and x["n_credit_bal"] == 1
    assert x["pay_ratio1"] == 0.0  # nothing paid against the 4,000 August statement
    assert x["sum_delay"] == 3 and x["wsum_delay"] == pytest.approx((2 * 6 + 1 * 5) / 21)
    assert x["n_paid_duly"] == 1 and x["n_no_use"] == 1 and x["n_revolving"] == 2
    assert x["n_below_minpay"] == 2 and x["n_below_minpay_recent2"] == 1
    assert engineer([app[f] for f in BASE]) == engineer(app)


def test_engineer_rejects_bad_input():
    with pytest.raises(ValueError):
        engineer({**SAMPLE, "limit_bal": 0})
    with pytest.raises(ValueError):
        engineer([1.0] * 18)


@pytest.fixture(scope="module")
def trained():
    rng = np.random.default_rng(7)
    n = 3000
    base = np.column_stack([rng.integers(1, 50, n) * 10000.0] + [rng.integers(-2, 4, n).astype(float) for _ in range(6)]
                           + [rng.normal(30000, 20000, n) for _ in range(6)] + [rng.exponential(3000, n) for _ in range(6)])
    X = np.array([engineer(row) for row in base.tolist()])
    logit = 0.6 * X[:, ENGINEERED.index("sum_delay")] - 1.5 * X[:, ENGINEERED.index("pay_ratio_mean")] - 1.2
    y = (rng.random(n) < 1 / (1 + np.exp(-logit))).astype(int)
    data = lgb.Dataset(X, y, feature_name=ENGINEERED, params={"verbosity": -1})
    booster = lgb.train({"objective": "binary", "num_leaves": 15, "learning_rate": 0.1, "min_data_in_leaf": 20,
                         "bagging_fraction": 0.7, "bagging_freq": 1, "seed": 1, "verbosity": -1}, data, 40)
    artifact = json.loads(json.dumps(export_lgbm(booster, BASE, ENGINEERED, "t-lgbm", THRESHOLDS, {"num_leaves": 15})))
    apps = [dict(zip(BASE, row)) for row in base[:40].tolist()]
    return booster, artifact, apps, X[:40]


def test_json_scores_match_lightgbm(trained):
    booster, artifact, apps, X = trained
    raw = booster.predict(X, raw_score=True)
    assert max(abs(margin(artifact, a) - r) for a, r in zip(apps, raw)) < 1e-12
    pd_lgb = booster.predict(X)
    assert max(abs(evaluate(artifact, a, explain=False)[0] - p) for a, p in zip(apps, pd_lgb)) < 1e-12


def test_tree_shap_matches_lightgbm_contributions(trained):
    booster, artifact, apps, X = trained
    expected = booster.predict(X[:10], pred_contrib=True)
    for app, row in zip(apps[:10], expected):
        _, contributions, _ = evaluate(artifact, app)
        assert max(abs(contributions[f] - row[i]) for i, f in enumerate(ENGINEERED)) < 1e-9
        # Contributions plus the expected value add up to the raw log-odds.
        assert sum(contributions.values()) + row[-1] == pytest.approx(margin(artifact, app), abs=1e-9)


def test_score_reports_derived_feature_values(trained):
    _, artifact, apps, _ = trained
    result = score(artifact, apps[0])
    assert result["model_type"] == "lgbm" and result["explanation_method"] == "tree_shap"
    assert result["final_decision"] is None and len(result["factor_contributions"]) == 3
    used = dict(zip(ENGINEERED, engineer(apps[0])))
    for factor in result["factor_contributions"]:
        assert factor["value"] == pytest.approx(used[factor["feature"]], abs=1e-6)


def test_export_rejects_a_different_feature_definition(trained):
    booster, artifact, apps, _ = trained
    with pytest.raises(ValueError):
        export_lgbm(booster, BASE, list(reversed(ENGINEERED)), "x", THRESHOLDS, {})
    stale = {**artifact, "engineered_features": ENGINEERED[:-1] + ["old_feature"]}
    with pytest.raises(ValueError):
        score(stale, apps[0])


def test_derived_features_are_named_in_every_tree_split(trained):
    _, artifact, _, _ = trained
    used = {n["feature"] for t in artifact["trees"] for n in t if not n["leaf"]}
    assert used <= set(range(len(ENGINEERED))) and any(i >= len(BASE) for i in used)
    assert set(DERIVED) <= set(artifact["engineered_features"])


def test_threshold_revalidation_keeps_the_champion_risk_appetite():
    # Rows 0-999: champion PD 0.05 (its approve band); challenger PD 0.06 for rows 0-599
    # and 0.095 for rows 600-1199. Everyone else has PD 0.5 under both models.
    n = 5000
    champion, challenger = np.full(n, 0.5), np.full(n, 0.5)
    champion[:1000] = 0.05
    challenger[:600], challenger[600:1200] = 0.06, 0.095
    y = np.zeros(n, int)
    y[0:18] = 1        # 18 defaults in the challenger's PD-0.06 group (3%)
    y[600:690] = 1     # 90 defaults in its PD-0.095 group (15%)
    # Champion approve band (rows 0-999): 18 + 90 = 108 defaults = 10.8%.
    # Challenger below 0.10 (rows 0-1199): 108 / 1200 = 9% <= 10.8%, so 0.10 would be kept;
    # make it riskier by adding defaults that only the challenger approves.
    y[1000:1100] = 1   # challenger below 0.10: 208 / 1200 = 17.3%
    result = revalidate_thresholds(y, {"gbm": champion, "lgbm": challenger}, "gbm")
    assert result["risk_appetite_approve_default_rate"] == 0.108
    assert result["models"]["gbm"]["recommend_approve_below"] == 0.10
    chosen = result["models"]["lgbm"]
    # Below 0.095 only the PD-0.06 group is approved (3% defaults).
    assert chosen["meets_risk_appetite"] and chosen["recommend_approve_below"] == 0.095
    assert chosen["oof_bands"]["approve_default_rate"] == 0.03


def test_threshold_revalidation_flags_a_model_that_never_meets_the_appetite():
    y = np.array([0] * 90 + [1] * 10 + [0] * 100)
    champion = np.array([0.05] * 100 + [0.5] * 100)          # 10% defaults in its approve band
    challenger = np.array([0.5] * 90 + [0.01] * 10 + [0.5] * 100)  # approves only defaulters
    chosen = revalidate_thresholds(y, {"gbm": champion, "lgbm": challenger}, "gbm")["models"]["lgbm"]
    assert not chosen["meets_risk_appetite"] and chosen["recommend_approve_below"] == 0.05
