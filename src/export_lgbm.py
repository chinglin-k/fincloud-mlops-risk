"""Export a binary LightGBM booster for dependency-free scoring.

The trees use the same node layout as the HistGradientBoosting export (format 2):
value, training sample count, feature index, threshold, children, leaf flag. Node
counts let the scorer run exact path-dependent TreeSHAP. Only numerical "<=" splits
without missing-value routing are supported; anything else is rejected so that the
JSON scorer can never silently disagree with LightGBM.
"""
import lightgbm


def _flatten(structure, total):
    nodes = []

    def visit(node):
        index = len(nodes)
        nodes.append(None)
        if "split_index" not in node:
            nodes[index] = {"value": float(node["leaf_value"]), "count": int(node.get("leaf_count", total)),
                            "feature": -1, "threshold": 0.0, "left": -1, "right": -1, "leaf": True}
            return index
        if node["decision_type"] != "<=":
            raise ValueError(f"Unsupported split type: {node['decision_type']}")
        if node.get("missing_type", "None") != "None":
            raise ValueError("Missing-value routing is not supported by this JSON format")
        left, right = visit(node["left_child"]), visit(node["right_child"])
        nodes[index] = {"value": float(node["internal_value"]), "count": int(node["internal_count"]),
                        "feature": int(node["split_feature"]), "threshold": float(node["threshold"]),
                        "left": left, "right": right, "leaf": False}
        return index

    visit(structure)
    return nodes


def export_lgbm(booster, base_features, engineered, version, thresholds, params):
    dump = booster.dump_model()
    if dump.get("num_class", 1) != 1 or dump.get("objective", "").split()[0] != "binary":
        raise ValueError("Only binary LightGBM models are supported")
    if dump["feature_names"] != list(engineered):
        raise ValueError("Booster features do not match the engineered feature list")
    total = int(dump["tree_info"][0]["tree_structure"].get("internal_count", 0)) or None
    trees = [_flatten(t["tree_structure"], total) for t in dump["tree_info"]]
    return {"model_type": "lgbm", "format_version": 2, "version": version,
            "dataset": "UCI 350", "target": "default_next_month",
            "features": list(base_features), "engineered_features": list(engineered),
            "lightgbm_version": lightgbm.__version__, "params": dict(params),
            "baseline": 0.0,  # LightGBM folds the initial score into the first tree
            "trees": trees,
            "thresholds": dict(thresholds)}
