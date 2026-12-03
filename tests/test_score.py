import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
from score import score

M = {"version": "t", "features": ["debt_ratio"], "log_features": [], "scaler_mean": [0.3], "scaler_scale": [0.1],
     "coef": [1.0], "intercept": -2.0, "thresholds": {"auto_approve_below": 0.1, "manual_review_below": 0.35}}


def test_high_risk_goes_to_human():
    assert score(M, {"debt_ratio": 0.9})["decision"] == "MANUAL_REVIEW_HIGH_RISK"


def test_low_risk_auto():
    assert score(M, {"debt_ratio": 0.1})["decision"] == "AUTO_APPROVE"


def test_missing_and_nonfinite_features_rejected():
    import pytest
    for app in [{}, {"debt_ratio": None}, {"debt_ratio": float("nan")}]:
        with pytest.raises(ValueError):
            score(M, app)


def test_exported_score_matches_training_predictions():
    import numpy as np
    from sklearn.linear_model import LogisticRegression
    from sklearn.preprocessing import StandardScaler
    from src.clean import FEATURES, TARGET
    from src.train import prep
    import pandas as pd
    rng = np.random.default_rng(42)
    frame = pd.DataFrame(rng.normal(size=(100, len(FEATURES))), columns=FEATURES)
    frame[TARGET] = (frame["pay_0"] > 0).astype(int)
    x = prep(frame)
    scaler = StandardScaler().fit(x)
    lr = LogisticRegression().fit(scaler.transform(x), frame[TARGET])
    model = {**M, "features": FEATURES, "log_features": [], "coef": lr.coef_[0].tolist(),
             "intercept": float(lr.intercept_[0]), "scaler_mean": scaler.mean_.tolist(),
             "scaler_scale": scaler.scale_.tolist()}
    expected = lr.predict_proba(scaler.transform(x))[:, 1]
    actual = [score(model, row)["pd"] for row in frame.to_dict("records")]
    assert np.allclose(actual, expected, atol=0.00005)


def test_gbm_json_matches_sklearn_and_split_boundaries():
    import json
    import numpy as np
    from sklearn.ensemble import HistGradientBoostingClassifier
    from src.export_gbm import export_gbm
    from src.score import probability
    rng = np.random.default_rng(8)
    x = rng.normal(size=(300, 3))
    y = ((x[:, 0] * x[:, 1] + x[:, 2]) > 0).astype(int)
    estimator = HistGradientBoostingClassifier(max_iter=20, max_depth=3, random_state=42).fit(x, y)
    artifact = json.loads(json.dumps(export_gbm(estimator, ["a", "b", "c"], "test-gbm", M["thresholds"])))
    probes = list(rng.normal(size=(100, 3)))
    for tree in artifact["trees"]:
        for node in tree:
            if not node["leaf"]:
                for value in [node["threshold"], np.nextafter(node["threshold"], np.inf)]:
                    point = np.zeros(3)
                    point[node["feature"]] = value
                    probes.append(point)
    expected = estimator.predict_proba(np.array(probes))[:, 1]
    actual = [probability(artifact, dict(zip(artifact["features"], point)))[0] for point in probes]
    assert np.allclose(actual, expected, atol=1e-12, rtol=0)
    result = score(artifact, {"a": 0, "b": 0, "c": 0})
    assert result["model_type"] == "gbm"
    assert result["top_factors"] == []
