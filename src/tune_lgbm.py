"""Offline hyperparameter search for the LightGBM model (not part of `make all` or CI).

Optuna TPE (multivariate, 20 random start-up trials, seed 42) over the search
space below, scored by 5-fold stratified CV AUC on the training split only. The
number of trees is set by early stopping (200 rounds). The test split is never
touched. Writes config/lgbm_params.json, which src/train.py reads.

    pip install optuna
    python -m src.tune_lgbm --minutes 15          # about 80 trials on 4 cores
"""
import argparse
import datetime as dt
import json
from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd
from sklearn.model_selection import StratifiedKFold, train_test_split

from src.clean import FEATURES, TARGET
from src.features import ENGINEERED, engineer


def objective(trial, data, folds):
    params = dict(objective="binary", metric="auc", verbosity=-1, seed=42, bagging_freq=1,
                  learning_rate=trial.suggest_float("learning_rate", 0.005, 0.1, log=True),
                  num_leaves=trial.suggest_int("num_leaves", 4, 128, log=True),
                  min_child_samples=trial.suggest_int("min_child_samples", 5, 400, log=True),
                  feature_fraction=trial.suggest_float("feature_fraction", 0.2, 1.0),
                  bagging_fraction=trial.suggest_float("bagging_fraction", 0.4, 1.0),
                  lambda_l1=trial.suggest_float("lambda_l1", 1e-3, 30, log=True),
                  lambda_l2=trial.suggest_float("lambda_l2", 1e-3, 30, log=True),
                  min_gain_to_split=trial.suggest_float("min_gain_to_split", 0.0, 2.0))
    result = lgb.cv(params, data, num_boost_round=5000, folds=folds,
                    callbacks=[lgb.early_stopping(200, verbose=False)])
    curve = np.asarray(result[next(k for k in result if k.endswith("auc-mean"))])
    trial.set_user_attr("n_estimators", int(np.argmax(curve) + 1))
    return float(curve.max())


def main(curated="data/curated/features.csv", out="config/lgbm_params.json", minutes=15, trials=400, seed=42):
    import optuna
    df = pd.read_csv(curated)
    X = pd.DataFrame([engineer(r) for r in df[FEATURES].values.tolist()], columns=ENGINEERED)
    y = df[TARGET].values
    Xtr, _, ytr, _ = train_test_split(X, y, test_size=0.25, stratify=y, random_state=seed)
    folds = list(StratifiedKFold(5, shuffle=True, random_state=seed).split(Xtr, ytr))
    # feature_pre_filter=False lets trials change min_child_samples on the same Dataset.
    data = lgb.Dataset(Xtr, ytr, free_raw_data=False, params={"feature_pre_filter": False})
    optuna.logging.set_verbosity(optuna.logging.WARNING)
    study = optuna.create_study(direction="maximize",
                                sampler=optuna.samplers.TPESampler(seed=seed, n_startup_trials=20, multivariate=True))
    study.optimize(lambda t: objective(t, data, folds), n_trials=trials, timeout=minutes * 60)
    best = study.best_trial
    config = {"source": f"Optuna TPE search, {len(study.trials)} trials, 5-fold CV on the "
                        f"{len(ytr):,} training records only (seed {seed}); test set not used",
              "search_date": dt.date.today().isoformat(), "cv_auc": round(best.value, 4),
              "n_estimators": best.user_attrs["n_estimators"],
              "n_estimators_note": "chosen by early stopping (200 rounds) inside the cross-validation",
              "params": best.params}
    Path(out).write_text(json.dumps(config, indent=2) + "\n")
    print(json.dumps(config, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--minutes", type=float, default=15)
    parser.add_argument("--trials", type=int, default=400)
    args = parser.parse_args()
    main(minutes=args.minutes, trials=args.trials)
