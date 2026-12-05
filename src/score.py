"""Pure-Python logistic / numeric GBM scorer, shared by local demo and Lambda.

The scorer returns a *recommendation* only. Every result starts as
PENDING_OFFICER_REVIEW and has no final decision until a credit officer
confirms or overrides it (human-in-the-loop, see ``validate_review``).

Explanations are local (per application), never a global feature ranking:
- logistic: exact linear SHAP values, coef * (x - mean) / scale, in log-odds;
- gbm / lgbm: exact path-dependent TreeSHAP (Lundberg et al., 2018, Algorithm 2)
  using the training sample counts stored in each tree node.

The LightGBM model ("lgbm") first derives 61 behavioural features from the 19
inputs (features.py); its factors can therefore name derived features such as
``n_late`` or ``util_max`` as well as raw inputs.
"""
import math

try:  # flat module layout inside the Lambda package
    from features import engineer, ENGINEERED
except ImportError:  # repository layout (tests, training)
    from src.features import engineer, ENGINEERED

RECOMMENDATIONS = ("RECOMMEND_APPROVE", "RECOMMEND_STANDARD_REVIEW", "RECOMMEND_ENHANCED_REVIEW")
FINAL_DECISIONS = ("APPROVE", "DECLINE", "REQUEST_MORE_INFO")
PENDING = "PENDING_OFFICER_REVIEW"
TOP_N = 3


def _values(model, app):
    missing = [f for f in model["features"] if f not in app or app[f] is None]
    if missing:
        raise ValueError(f"Missing model features: {missing}")
    values = [float(app[f]) for f in model["features"]]
    if not all(math.isfinite(v) for v in values):
        raise ValueError("Model features must be finite numbers")
    return values


def _sigmoid(z):
    return 1 / (1 + math.exp(-z)) if z >= 0 else math.exp(z) / (1 + math.exp(z))


def _leaf(tree, values):
    node = tree[0]
    while not node["leaf"]:
        node = tree[node["left"] if values[node["feature"]] <= node["threshold"] else node["right"]]
    # sklearn's exported leaf values already include the learning rate.
    return node["value"]


# ---- TreeSHAP (path-dependent), Lundberg, Erion & Lee (2018), Algorithm 2 ----
def _extend(path, zero, one, feature):
    path = [list(p) for p in path]
    depth = len(path)
    path.append([feature, zero, one, 1.0 if depth == 0 else 0.0])
    for i in range(depth - 1, -1, -1):
        path[i + 1][3] += one * path[i][3] * (i + 1) / (depth + 1)
        path[i][3] = zero * path[i][3] * (depth - i) / (depth + 1)
    return path


def _unwind(path, index):
    path = [list(p) for p in path]
    depth = len(path) - 1
    one, zero = path[index][2], path[index][1]
    carry = path[depth][3]
    for i in range(depth - 1, -1, -1):
        if one != 0:
            weight = path[i][3]
            path[i][3] = carry * (depth + 1) / ((i + 1) * one)
            carry = weight - path[i][3] * zero * (depth - i) / (depth + 1)
        else:
            path[i][3] = path[i][3] * (depth + 1) / (zero * (depth - i))
    for i in range(index, depth):
        path[i][0], path[i][1], path[i][2] = path[i + 1][0], path[i + 1][1], path[i + 1][2]
    return path[:-1]


def _unwound_sum(path, index):
    depth = len(path) - 1
    one, zero = path[index][2], path[index][1]
    carry, total = path[depth][3], 0.0
    for i in range(depth - 1, -1, -1):
        if one != 0:
            weight = carry * (depth + 1) / ((i + 1) * one)
            total += weight
            carry = path[i][3] - weight * zero * (depth - i) / (depth + 1)
        else:
            total += path[i][3] / (zero * (depth - i) / (depth + 1))
    return total


def tree_shap(tree, values, phi):
    """Add one tree's exact SHAP values (log-odds) for ``values`` into ``phi``."""
    def recurse(j, path, zero, one, feature):
        path = _extend(path, zero, one, feature)
        node = tree[j]
        if node["leaf"]:
            for i in range(1, len(path)):
                weight = _unwound_sum(path, i)
                phi[path[i][0]] += weight * (path[i][2] - path[i][1]) * node["value"]
            return
        d = node["feature"]
        hot, cold = (node["left"], node["right"]) if values[d] <= node["threshold"] else (node["right"], node["left"])
        incoming_zero = incoming_one = 1.0
        for k in range(1, len(path)):
            if path[k][0] == d:
                incoming_zero, incoming_one = path[k][1], path[k][2]
                path = _unwind(path, k)
                break
        count = node["count"]
        recurse(hot, path, incoming_zero * tree[hot]["count"] / count, incoming_one, d)
        recurse(cold, path, incoming_zero * tree[cold]["count"] / count, 0.0, d)
    recurse(0, [], 1.0, 1.0, -1)


def tree_expected_value(tree):
    total = tree[0]["count"]
    return sum(n["value"] * n["count"] / total for n in tree if n["leaf"])


def _tree_model_values(model, app):
    values = _values(model, app)
    if model["model_type"] == "lgbm":
        if model.get("engineered_features") != ENGINEERED:
            raise ValueError("Model was trained on a different feature definition")
        return model["engineered_features"], engineer(values)
    return model["features"], values


def margin(model, app):
    """Raw tree-ensemble log-odds (used for export parity checks)."""
    _, values = _tree_model_values(model, app)
    return model["baseline"] + sum(_leaf(tree, values) for tree in model["trees"])


def evaluate(model, app, explain=True):
    """Return (PD, per-feature log-odds contributions, feature values used)."""
    kind = model.get("model_type", "logistic")
    contributions = {}
    if kind in ("gbm", "lgbm"):
        if model.get("format_version") not in ((1, 2) if kind == "gbm" else (2,)):
            raise ValueError("Unsupported tree model format version")
        names, values = _tree_model_values(model, app)
        z = model["baseline"] + sum(_leaf(tree, values) for tree in model["trees"])
        if explain and model["format_version"] == 2:
            phi = [0.0] * len(values)
            for tree in model["trees"]:
                tree_shap(tree, values, phi)
            contributions = dict(zip(names, phi))
        return _sigmoid(z), contributions, dict(zip(names, values))
    if kind == "logistic":
        values = _values(model, app)
        z = model["intercept"]
        for i, f in enumerate(model["features"]):
            v = values[i]
            if f in model.get("log_features", []):
                v = math.log(max(v, 1.0))
            contributions[f] = model["coef"][i] * (v - model["scaler_mean"][i]) / model["scaler_scale"][i]
            z += contributions[f]
        return _sigmoid(z), contributions, dict(zip(model["features"], values))
    raise ValueError(f"Unsupported model type: {kind}")


def probability(model, app):
    """Return (PD, per-feature log-odds contributions for this application)."""
    pd, contributions, _ = evaluate(model, app)
    return pd, contributions


def thresholds(model):
    t = model["thresholds"]
    # Older artifacts used the key name auto_approve_below; the meaning is unchanged.
    approve = t.get("recommend_approve_below", t.get("auto_approve_below"))
    review = t.get("enhanced_review_from", t.get("manual_review_below"))
    return approve, review


def recommend(model, pd):
    approve, review = thresholds(model)
    if pd < approve:
        return "RECOMMEND_APPROVE"
    if pd < review:
        return "RECOMMEND_STANDARD_REVIEW"
    return "RECOMMEND_ENHANCED_REVIEW"


def score(model, app):
    pd, contributions, used = evaluate(model, app)
    ranked = sorted(contributions, key=lambda f: -abs(contributions[f]))[:TOP_N]
    method = {"logistic": "linear_shap", "gbm": "tree_shap", "lgbm": "tree_shap"}.get(model.get("model_type", "logistic"))
    if not contributions:
        method = None  # legacy GBM artifact without node counts: no attribution is invented
    return {"model_version": model["version"], "model_type": model.get("model_type", "logistic"),
            "pd": round(pd, 4), "recommendation": recommend(model, pd),
            "review_status": PENDING, "final_decision": None,
            "explanation_method": method,
            "top_factors": ranked,
            "factor_contributions": [
                {"feature": f, "value": round(used[f], 6), "log_odds": round(contributions[f], 4),
                 "direction": "increases_risk" if contributions[f] > 0 else "decreases_risk"}
                for f in ranked]}


def validate_review(review):
    """Validate a credit officer's confirmation/override of a pending recommendation."""
    required = ["request_id", "officer_id", "final_decision", "reason"]
    missing = [k for k in required if not str(review.get(k, "")).strip()]
    if missing:
        raise ValueError(f"Missing review fields: {missing}")
    if review["final_decision"] not in FINAL_DECISIONS:
        raise ValueError(f"final_decision must be one of {FINAL_DECISIONS}")
    return {k: str(review[k]).strip() for k in required}


def review_outcome(recommendation, final_decision):
    """CONFIRMED when the officer agrees with the recommendation, else OVERRIDDEN."""
    agrees = {"RECOMMEND_APPROVE": "APPROVE"}.get(recommendation)
    return "CONFIRMED" if agrees == final_decision else "OVERRIDDEN" if agrees else "DECIDED_AFTER_REVIEW"
