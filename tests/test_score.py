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
