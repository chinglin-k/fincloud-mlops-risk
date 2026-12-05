"""Train the three candidate models, evaluate them on the held-out split, append to models/registry.json.

- logistic: StandardScaler + logistic regression on the 19 UCI features (first champion, decision D3);
- gbm: sklearn HistGradientBoosting on the 19 UCI features;
- lgbm: LightGBM on 61 behavioural features (src/features.py), hyperparameters from
  config/lgbm_params.json (offline Optuna search on the training split, src/tune_lgbm.py).

All models are exported as JSON so the Lambda scorer needs no scikit-learn or LightGBM.
Out-of-fold (OOF) predictions on the training split choose every threshold, so the test
split is used only once, for evaluation. Approve thresholds of non-champion models are
re-validated against the champion's risk appetite (see revalidate_thresholds)."""
import json, pickle, hashlib, datetime as dt
from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.base import clone
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import (accuracy_score, brier_score_loss, f1_score, precision_recall_curve,
                             roc_auc_score, roc_curve)
from sklearn.model_selection import StratifiedKFold, train_test_split
from src.clean import FEATURES, TARGET
from src.export_gbm import export_gbm
from src.export_lgbm import export_lgbm
from src.features import ENGINEERED, engineer
from src.score import evaluate

MODEL_FEATURES = FEATURES
KINDS = ("logistic", "gbm", "lgbm")
ROOT = Path(__file__).resolve().parents[1]
LGBM_CONFIG = ROOT / "config" / "lgbm_params.json"
OOF_SEED = 2026          # different folds from the tuning folds (seed 42)
DEFAULT_THRESHOLDS = {"recommend_approve_below": 0.10, "enhanced_review_from": 0.35}
APPROVE_GRID = [round(0.05 + 0.005 * i, 3) for i in range(11)]  # 0.050 ... 0.100
MAX_PARITY_ERROR = 1e-12


def ks_stat(y, p):
    fpr, tpr, _ = roc_curve(y, p)
    return float(np.max(tpr - fpr))


def lgbm_classifier(config, seed=42):
    import lightgbm as lgb
    p = config["params"]
    # One thread + deterministic mode: identical trees on a laptop, CI and CloudShell.
    return lgb.LGBMClassifier(
        n_estimators=config["n_estimators"], learning_rate=p["learning_rate"], num_leaves=p["num_leaves"],
        min_child_samples=p["min_child_samples"], colsample_bytree=p["feature_fraction"],
        subsample=p["bagging_fraction"], subsample_freq=1, reg_alpha=p["lambda_l1"], reg_lambda=p["lambda_l2"],
        min_split_gain=p["min_gain_to_split"], random_state=seed, n_jobs=1, deterministic=True,
        force_row_wise=True, verbose=-1)


def out_of_fold(estimator, X, y, seed=OOF_SEED):
    oof = np.zeros(len(y))
    for fit_idx, pred_idx in StratifiedKFold(5, shuffle=True, random_state=seed).split(X, y):
        oof[pred_idx] = clone(estimator).fit(X.iloc[fit_idx], y[fit_idx]).predict_proba(X.iloc[pred_idx])[:, 1]
    return oof


def best_f1_threshold(y, p):
    precision, recall, cut = precision_recall_curve(y, p)
    f1 = 2 * precision * recall / np.maximum(precision + recall, 1e-12)
    return float(cut[int(np.argmax(f1[:-1]))])


def best_accuracy_threshold(y, p):
    cuts = np.unique(np.quantile(p, np.linspace(0.5, 0.995, 400)))
    return float(cuts[int(np.argmax([((p >= c) == y).mean() for c in cuts]))])


def band_stats(y, p, recommend_approve_below, enhanced_review_from):
    approve_below, enhanced_from = recommend_approve_below, enhanced_review_from
    approve, enhanced = p < approve_below, p >= enhanced_from
    return {"approve_share": round(float(approve.mean()), 4),
            "approve_default_rate": round(float(y[approve].mean()), 4) if approve.any() else None,
            "enhanced_share": round(float(enhanced.mean()), 4),
            "enhanced_default_rate": round(float(y[enhanced].mean()), 4) if enhanced.any() else None}


def revalidate_thresholds(y_oof, oof, champion):
    """Keep each model's approve band within the champion's risk appetite, using OOF predictions only.

    Risk appetite = default rate inside the champion's approve band (PD < 0.10) on the
    training OOF predictions. Each other model gets the highest approve threshold on
    APPROVE_GRID (never above the current 0.10) whose OOF approve-band default rate
    does not exceed it. The enhanced-review threshold (0.35) is kept and reported.
    """
    base = DEFAULT_THRESHOLDS["recommend_approve_below"]
    appetite = float(y_oof[oof[champion] < base].mean())
    result = {"reference_model": champion, "population": "training split, 5-fold OOF",
              "risk_appetite_approve_default_rate": round(appetite, 4), "grid": APPROVE_GRID, "models": {}}
    for kind, p in oof.items():
        if kind == champion:
            chosen, ok = base, [base]
        else:
            ok = [t for t in APPROVE_GRID if (p < t).any() and y_oof[p < t].mean() <= appetite]
            chosen = max(ok) if ok else min(APPROVE_GRID)  # most conservative band if none qualifies
        result["models"][kind] = {"recommend_approve_below": chosen, "meets_risk_appetite": bool(ok),
                                  "enhanced_review_from": DEFAULT_THRESHOLDS["enhanced_review_from"],
                                  "oof_bands": band_stats(y_oof, p, chosen, DEFAULT_THRESHOLDS["enhanced_review_from"])}
    return result


def prep(df):
    X = df[MODEL_FEATURES].astype(float).copy()
    return X


def train(curated="data/curated/features.csv", out="models", seed=42, lgbm_config=LGBM_CONFIG):
    df = pd.read_csv(curated)
    X, y = prep(df), df[TARGET].values
    Xtr, Xte, ytr, yte = train_test_split(X, y, test_size=0.25, stratify=y, random_state=seed)
    Etr = pd.DataFrame([engineer(r) for r in Xtr.values.tolist()], columns=ENGINEERED, index=Xtr.index)
    Ete = pd.DataFrame([engineer(r) for r in Xte.values.tolist()], columns=ENGINEERED, index=Xte.index)
    config = json.loads(Path(lgbm_config).read_text())
    estimators = {
        "logistic": (make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000)), Xtr, Xte),
        "gbm": (HistGradientBoostingClassifier(max_depth=4, learning_rate=0.05, max_iter=300, random_state=seed), Xtr, Xte),
        "lgbm": (lgbm_classifier(config, seed), Etr, Ete),
    }
    fitted, oof, test = {}, {}, {}
    for kind, (estimator, tr, te) in estimators.items():
        oof[kind] = out_of_fold(estimator, tr, ytr)
        fitted[kind] = clone(estimator).fit(tr, ytr)
        test[kind] = fitted[kind].predict_proba(te)[:, 1]

    reg_path = Path(out, "registry.json")
    reg = json.loads(reg_path.read_text()) if reg_path.exists() else []
    # The champion only changes through src/promote.py (gated, human-approved deploy).
    # Decision D3 made logistic the first champion.
    champion = next((e["champion"] for e in reversed(reg) if e.get("champion")), "logistic")
    validation = revalidate_thresholds(ytr, oof, champion)
    bands = {k: {"recommend_approve_below": v["recommend_approve_below"], "enhanced_review_from": v["enhanced_review_from"]}
             for k, v in validation["models"].items()}

    res = {}
    for kind in KINDS:
        p, t_f1, t_acc = test[kind], best_f1_threshold(ytr, oof[kind]), best_accuracy_threshold(ytr, oof[kind])
        res[kind] = {"auc": round(roc_auc_score(yte, p), 4), "ks": round(ks_stat(yte, p), 4),
                     "brier": round(brier_score_loss(yte, p), 4), "oof_auc": round(roc_auc_score(ytr, oof[kind]), 4),
                     "f1": round(f1_score(yte, p >= t_f1), 4), "f1_threshold_oof": round(t_f1, 4),
                     "accuracy": round(accuracy_score(yte, p >= t_acc), 4), "accuracy_threshold_oof": round(t_acc, 4),
                     "test_bands": band_stats(yte, p, **bands[kind])}
        validation["models"][kind]["test_bands"] = res[kind]["test_bands"]
    res.update({"dataset": "UCI 350", "target": TARGET, "split": f"stratified random, seed {seed}, test 25%",
                "n_train": int(len(ytr)), "n_test": int(len(yte)), "lgbm_n_features": len(ENGINEERED),
                "lgbm_hyperparameters": config["source"]})

    Path(out).mkdir(exist_ok=True)
    version = dt.datetime.now(dt.timezone.utc).strftime("v%Y%m%d%H%M%S")
    sc, lr = fitted["logistic"].named_steps["standardscaler"], fitted["logistic"].named_steps["logisticregression"]
    artifact = {
        "model_type": "logistic", "version": version, "dataset": "UCI 350", "target": TARGET, "features": MODEL_FEATURES, "log_features": [],
        "scaler_mean": sc.mean_.tolist(), "scaler_scale": sc.scale_.tolist(),
        "coef": lr.coef_[0].tolist(), "intercept": float(lr.intercept_[0]),
        # Recommendation bands only; a credit officer makes every final decision.
        "thresholds": bands["logistic"],
    }
    gbm_artifact = export_gbm(fitted["gbm"], MODEL_FEATURES, version + "-gbm", bands["gbm"])
    lgbm_artifact = export_lgbm(fitted["lgbm"].booster_, MODEL_FEATURES, ENGINEERED, version + "-lgbm",
                                bands["lgbm"], {**config["params"], "n_estimators": config["n_estimators"]})
    # Gate both exporters on the entire held-out set before writing anything.
    rows = Xte.to_dict("records")
    for kind, exported_model in [("gbm", gbm_artifact), ("lgbm", lgbm_artifact)]:
        exported = np.array([evaluate(exported_model, row, explain=False)[0] for row in rows])
        parity_error = float(np.max(np.abs(exported - test[kind])))
        if parity_error > MAX_PARITY_ERROR:
            raise ValueError(f"{kind} JSON predictions do not match the trained model: {parity_error}")
        res[f"{kind}_json_max_absolute_error"] = parity_error
    blobs = {"logistic": json.dumps(artifact, indent=2),
             "gbm": json.dumps(gbm_artifact, separators=(",", ":"), allow_nan=False),
             "lgbm": json.dumps(lgbm_artifact, separators=(",", ":"), allow_nan=False)}
    for kind, blob in blobs.items():
        Path(out, f"{kind}_model.json").write_text(blob)
    for kind in ("gbm", "lgbm"):
        with open(Path(out, f"{kind}.pkl"), "wb") as f:
            pickle.dump(fitted[kind], f)
    digest = {k: hashlib.sha256(b.encode()).hexdigest()[:12] for k, b in blobs.items()}
    reg.append({"version": version, "champion": champion, "metrics": res,
                "sha256": digest["logistic"],
                "artifacts": {"logistic": {"key": "models/logistic_model.json", "version": version},
                              "gbm": {"key": "models/gbm_model.json", "version": gbm_artifact["version"], "sha256": digest["gbm"]},
                              "lgbm": {"key": "models/lgbm_model.json", "version": lgbm_artifact["version"], "sha256": digest["lgbm"]}},
                "status": "staging" if res["logistic"]["auc"] >= 0.70 else "rejected"})
    reg_path.write_text(json.dumps(reg, indent=2))
    Path("reports").mkdir(exist_ok=True)
    Path("reports/metrics.json").write_text(json.dumps(res, indent=2))
    Path("reports/threshold_validation.json").write_text(json.dumps(validation, indent=2))
    np.save("reports/test_scores.npy", np.vstack([yte] + [test[k] for k in KINDS]))
    # Row-level held-out scores stay out of Git (data/ is ignored); fairness joins them
    # to the separately stored sensitive attributes by pseudonymous token.
    if "customer_token" in df.columns:
        pd.DataFrame({"customer_token": df.loc[Xte.index, "customer_token"].values, TARGET: yte,
                      **{f"pd_{k}": test[k] for k in KINDS}}).to_csv(Path(curated).with_name("test_predictions.csv"), index=False)
    print(json.dumps({k: res[k] for k in KINDS}))
    return res


if __name__ == "__main__":
    train()
