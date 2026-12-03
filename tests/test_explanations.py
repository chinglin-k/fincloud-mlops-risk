"""Per-application explanations must be exact local attributions, not a global ranking."""
import itertools
import json
import math

import numpy as np
import pytest
from sklearn.ensemble import HistGradientBoostingClassifier

from src.export_gbm import export_gbm
from src.score import probability, score, tree_expected_value, validate_review, review_outcome

THRESHOLDS = {"recommend_approve_below": 0.1, "enhanced_review_from": 0.35}


def conditional_expectation(tree, x, known, j=0):
    """Algorithm 1 of Lundberg et al. (2018): E[f(x) | x_S] using node sample counts."""
    node = tree[j]
    if node["leaf"]:
        return node["value"]
    if node["feature"] in known:
        return conditional_expectation(tree, x, known, node["left"] if x[node["feature"]] <= node["threshold"] else node["right"])
    left, right = tree[node["left"]], tree[node["right"]]
    return (left["count"] * conditional_expectation(tree, x, known, node["left"])
            + right["count"] * conditional_expectation(tree, x, known, node["right"])) / node["count"]


def brute_force_shapley(trees, x, m):
    phi = [0.0] * m
    for i in range(m):
        others = [k for k in range(m) if k != i]
        for r in range(m):
            for subset in itertools.combinations(others, r):
                weight = math.factorial(r) * math.factorial(m - r - 1) / math.factorial(m)
                with_i = set(subset) | {i}
                phi[i] += weight * sum(conditional_expectation(t, x, with_i) - conditional_expectation(t, x, set(subset))
                                       for t in trees)
    return phi


@pytest.fixture(scope="module")
def gbm():
    rng = np.random.default_rng(3)
    x = rng.normal(size=(400, 4))
    y = ((x[:, 0] * x[:, 1] + x[:, 2] - 0.5 * x[:, 3]) > 0).astype(int)
    estimator = HistGradientBoostingClassifier(max_iter=15, max_depth=4, random_state=0).fit(x, y)
    return json.loads(json.dumps(export_gbm(estimator, list("abcd"), "t", THRESHOLDS))), rng


def test_tree_shap_equals_brute_force_shapley_values(gbm):
    artifact, rng = gbm
    for x in rng.normal(size=(10, 4)):
        _, contributions = probability(artifact, dict(zip("abcd", x)))
        expected = brute_force_shapley(artifact["trees"], x, 4)
        assert np.allclose([contributions[f] for f in "abcd"], expected, atol=1e-10)


def test_tree_shap_is_additive_to_the_score(gbm):
    artifact, rng = gbm
    base = artifact["baseline"] + sum(tree_expected_value(t) for t in artifact["trees"])
    for x in rng.normal(size=(50, 4)):
        pd, contributions = probability(artifact, dict(zip("abcd", x)))
        assert math.isclose(base + sum(contributions.values()), math.log(pd / (1 - pd)), abs_tol=1e-9)


def test_top_factors_differ_between_applicants(gbm):
    """A global ranking would give every applicant the same top factors."""
    artifact, rng = gbm
    tops = {tuple(score(artifact, dict(zip("abcd", x)))["top_factors"]) for x in rng.normal(size=(40, 4))}
    assert len(tops) > 1


def test_logistic_contributions_are_local_linear_shap():
    model = {"version": "t", "features": ["a", "b"], "log_features": [], "scaler_mean": [1.0, 2.0],
             "scaler_scale": [2.0, 4.0], "coef": [0.5, -1.0], "intercept": -1.0, "thresholds": THRESHOLDS}
    result = score(model, {"a": 5.0, "b": 2.0})
    assert result["explanation_method"] == "linear_shap"
    first = result["factor_contributions"][0]
    assert first == {"feature": "a", "value": 5.0, "log_odds": 1.0, "direction": "increases_risk"}
    assert score(model, {"a": 1.0, "b": 10.0})["top_factors"][0] == "b"


def test_legacy_gbm_format_does_not_invent_factors(gbm):
    artifact, _ = gbm
    legacy = {**artifact, "format_version": 1}
    result = score(legacy, {"a": 0, "b": 0, "c": 0, "d": 0})
    assert result["top_factors"] == [] and result["explanation_method"] is None


def test_officer_review_validation():
    ok = validate_review({"request_id": "r1", "officer_id": "officer-7", "final_decision": "DECLINE", "reason": "income proof missing"})
    assert ok["final_decision"] == "DECLINE"
    for bad in [{}, {"request_id": "r1", "officer_id": "o", "final_decision": "AUTO", "reason": "x"},
                {"request_id": "r1", "officer_id": "o", "final_decision": "APPROVE", "reason": " "}]:
        with pytest.raises(ValueError):
            validate_review(bad)
    assert review_outcome("RECOMMEND_APPROVE", "APPROVE") == "CONFIRMED"
    assert review_outcome("RECOMMEND_APPROVE", "DECLINE") == "OVERRIDDEN"
    assert review_outcome("RECOMMEND_ENHANCED_REVIEW", "DECLINE") == "DECIDED_AFTER_REVIEW"
