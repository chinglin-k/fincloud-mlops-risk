"""Pure-Python logistic / numeric GBM scorer, shared by local demo and Lambda."""
import math


def probability(model, app):
    missing = [f for f in model["features"] if f not in app or app[f] is None]
    if missing:
        raise ValueError(f"Missing model features: {missing}")
    values = [float(app[f]) for f in model["features"]]
    if not all(math.isfinite(v) for v in values):
        raise ValueError("Model features must be finite numbers")
    kind = model.get("model_type", "logistic")
    contributions = {}
    if kind == "gbm":
        if model.get("format_version") != 1:
            raise ValueError("Unsupported GBM format version")
        z = model["baseline"]
        for tree in model["trees"]:
            node = tree[0]
            while not node["leaf"]:
                branch = "left" if values[node["feature"]] <= node["threshold"] else "right"
                node = tree[node[branch]]
            # sklearn's exported leaf values already include the learning rate.
            z += node["value"]
    elif kind == "logistic":
        z = model["intercept"]
        for i, f in enumerate(model["features"]):
            v = values[i]
            if f in model["log_features"]:
                v = math.log(max(v, 1.0))
            contributions[f] = model["coef"][i] * (v - model["scaler_mean"][i]) / model["scaler_scale"][i]
            z += contributions[f]
    else:
        raise ValueError(f"Unsupported model type: {kind}")
    pd = 1 / (1 + math.exp(-z)) if z >= 0 else math.exp(z) / (1 + math.exp(z))
    return pd, contributions


def score(model, app):
    pd, contributions = probability(model, app)
    thresholds = model["thresholds"]
    if pd < thresholds["auto_approve_below"]:
        decision = "AUTO_APPROVE"
    elif pd < thresholds["manual_review_below"]:
        decision = "MANUAL_REVIEW"
    else:
        decision = "MANUAL_REVIEW_HIGH_RISK"
    # GBM has no per-request attribution implementation; do not invent factors.
    top = sorted(contributions, key=lambda f: -abs(contributions[f]))[:3]
    return {"model_version": model["version"], "model_type": model.get("model_type", "logistic"),
            "pd": round(pd, 4), "decision": decision, "top_factors": top}
