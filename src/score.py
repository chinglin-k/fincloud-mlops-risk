"""Pure-Python scorer (no sklearn), shared by local demo and AWS Lambda."""
import math


def score(model: dict, app: dict) -> dict:
    missing = [f for f in model["features"] if f not in app or app[f] is None]
    if missing:
        raise ValueError(f"Missing model features: {missing}")
    z = model["intercept"]
    contrib = {}
    for i, f in enumerate(model["features"]):
        v = float(app.get(f, 0) or 0)
        if f in model["log_features"]:
            v = math.log(max(v, 1.0))
        if not math.isfinite(v):
            raise ValueError(f"Non-finite model feature: {f}")
        contrib[f] = model["coef"][i] * (v - model["scaler_mean"][i]) / model["scaler_scale"][i]
        z += contrib[f]
    pd_ = 1 / (1 + math.exp(-z)) if z >= 0 else math.exp(z) / (1 + math.exp(z))
    t = model["thresholds"]
    if pd_ < t["auto_approve_below"]:
        decision = "AUTO_APPROVE"
    elif pd_ < t["manual_review_below"]:
        decision = "MANUAL_REVIEW"
    else:
        decision = "MANUAL_REVIEW_HIGH_RISK"  # high risk always goes to a human; the model never auto-rejects
    top = sorted(contrib, key=lambda k: -abs(contrib[k]))[:3]
    return {"model_version": model["version"], "pd": round(pd_, 4), "decision": decision, "top_factors": top}
