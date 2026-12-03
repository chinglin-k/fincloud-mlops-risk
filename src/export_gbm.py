"""Export binary, numeric HistGradientBoosting trees for dependency-free scoring.

Uses sklearn's internal tree representation. Every export must pass prediction
parity before it can be deployed; categorical splits are deliberately rejected.
Format 2 adds each node's training sample count, which TreeSHAP needs for
per-application attribution.
"""
import numpy as np
import sklearn


def export_gbm(estimator, features, version, thresholds):
    if list(estimator.classes_) != [0, 1]:
        raise ValueError("Only binary classifiers with classes [0, 1] are supported")
    trees = []
    for predictors in estimator._predictors:
        if len(predictors) != 1:
            raise ValueError("Only one tree per binary boosting iteration is supported")
        nodes = predictors[0].nodes
        if np.any(nodes["is_categorical"]):
            raise ValueError("Categorical splits are not supported by this JSON format")
        trees.append([
            {"value": float(n["value"]), "count": int(n["count"]), "feature": int(n["feature_idx"]),
             "threshold": float(n["num_threshold"]), "left": int(n["left"]),
             "right": int(n["right"]), "leaf": bool(n["is_leaf"])}
            for n in nodes
        ])
    return {"model_type": "gbm", "format_version": 2, "version": version,
            "dataset": "UCI 350", "target": "default_next_month", "features": list(features),
            "sklearn_version": sklearn.__version__,
            "baseline": float(estimator._baseline_prediction[0, 0]),
            "trees": trees, "thresholds": dict(thresholds)}
