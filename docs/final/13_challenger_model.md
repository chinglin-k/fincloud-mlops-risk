# 13. Challenger model: LightGBM on behavioural features

**Status: promoted to champion on 2026-12-05** by `src/promote.py` (all 6 gates passed).
GBM (HistGradientBoosting) stays registered as the rollback target.
Numbers: `reports/metrics.json`, `reports/promotion.json`, `reports/threshold_validation.json`,
`reports/fairness.json`, `reports/kpi.json` (model version `v20261205114348`).

## Results on the held-out set (7,500 applicants, 1,659 defaulters)

| Metric | Logistic | GBM (previous champion) | **LightGBM (champion)** |
|---|---|---|---|
| AUC | 0.7142 | 0.7773 | **0.7824** |
| KS | 0.3760 | 0.4241 | **0.4306** |
| Brier score (lower is better) | 0.1461 | 0.1353 | **0.1343** |
| F1 (threshold chosen on training OOF) | 0.5075 | 0.5388 | **0.5472** |
| Accuracy (threshold chosen on training OOF) | 0.8157 | 0.8179 | **0.8193** |
| Approve band: share / default rate | 5.3% / 8.3% (PD < 0.05) | 26.2% / 6.45% | **30.4% / 6.75%** |
| Age-band approval gap (alert > 5 pp) | 4.6 pp | 11.0 pp | **9.9 pp** |
| Sex approval gap | 0.5 pp | 1.7 pp | **1.1 pp** |

- **AUC uplift +0.0050, paired bootstrap 95% CI [0.0004, 0.0096]**: small but not noise.
- Accuracy cannot move much: predicting "no default" for everyone already gives 0.779,
  and published results on this dataset top out near AUC 0.78
  (CatBoost 0.7799, [arXiv 2508.07495](https://arxiv.org/abs/2508.07495), different split).
- More applicants get an approve recommendation (+4.2 pp) at almost the same default
  rate inside the band (+0.3 pp, within one standard error), and officers review fewer
  cases in depth: 5,219 / 7,500 (69.6%) instead of 5,532 (73.8%).

## Design

| Choice | What we did | Why |
|---|---|---|
| Features | 19 UCI inputs + 42 derived features (`src/features.py`): delinquency counts and recency, utilisation level and trend, payment-to-bill ratios, minimum-payment shortfalls, estimated new spending | The six-month history matters more than any single month; cross-validated AUC 0.7858 (19 raw) → 0.7905 (61) with the same LightGBM settings |
| Sensitive attributes | Still excluded | Adding sex, education, marriage and age raised test AUC by only 0.0006 in the study |
| Algorithm | LightGBM, binary log-loss | Gradient-boosted trees are the strongest family on mid-sized tabular credit data; XGBoost and CatBoost reached the same AUC within noise |
| Hyperparameters | Optuna TPE, 79 trials, 5-fold CV on the 22,500 training records only; trees by early stopping (`config/lgbm_params.json`, `make tune`) | The test split is used once, for the final evaluation |
| Ensembles | Not used | A weighted ensemble of LightGBM, XGBoost, CatBoost and an MLP was only +0.0005 AUC (CI includes 0) and would be much harder to explain and deploy |
| Calibration | Raw LightGBM probabilities | On training OOF predictions a Platt fit had slope 1.03 and intercept 0.05 (already calibrated); isotonic calibration did not improve the Brier score (0.1344 vs 0.1343) and created ties that lowered AUC by 0.0003 |
| Class imbalance | No resampling or class weights | Both distort predicted probabilities, which the approve band relies on |
| Serving | Trees exported to JSON; the same pure-Python scorer runs locally and in Lambda; exact TreeSHAP factors | No LightGBM, numpy or scikit-learn in the Lambda package; JSON vs LightGBM max error 9.7e-16 |

## Threshold re-validation

A new model's PD scale differs, so the approve band (PD < 0.10) cannot be reused blindly.
`revalidate_thresholds` in `src/train.py` uses training OOF predictions only:

1. Risk appetite = default rate inside the champion's approve band on OOF predictions:
   **6.38%** (GBM, PD < 0.10).
2. For every other model, pick the highest approve threshold on a 0.050–0.100 grid whose
   OOF approve-band default rate does not exceed it.
3. LightGBM keeps **0.10** (OOF approve-band default rate 6.19%). Logistic never meets the
   appetite, so it falls back to 0.05 and is flagged `meets_risk_appetite: false`.
4. The enhanced-review threshold (PD ≥ 0.35) is kept; LightGBM routes 19.7% of applicants
   there, 56.3% of whom default.

The promotion gate then checks the held-out set: the challenger's approve-band default
rate may not exceed the champion's by more than 0.5 pp (6.75% vs 6.45%: passed).

## Promotion gates (`reports/promotion.json`)

| Gate | Rule | LightGBM vs GBM | Result |
|---|---|---|---|
| AUC uplift significant | paired bootstrap (1,000×) 95% CI lower bound > 0 | +0.0050 [0.0004, 0.0096] | pass |
| KS not lower | challenger KS ≥ champion KS | +0.0065 | pass |
| Approve-band default rate | ≤ champion + 0.5 pp | 6.75% vs 6.45% | pass |
| Fairness non-regression | no gap more than 1 pp above the champion's | none | pass |
| Per-case explanation | challenger returns factors | 3 factors | pass |
| JSON export parity | ≤ 1e-12 | 9.7e-16 | pass |

The AUC gate used to be a fixed "uplift ≥ 0.01". It was replaced on 2026-12-05 (decided
by the product owner) because the dataset's ceiling makes 0.01 unreachable for any real
improvement, while a lucky split could pass it. The confidence interval measures the
uplift against its own sampling error and applies to every future challenger.

## Open issues

- **Age-band approval gap 9.9 pp** is better than GBM (11.0 pp) but still above 5 pp, so
  deployment needs the model risk owner's sign-off, given on 2026-12-05 ([10](10_compliance.md)).
- **Explanations name derived features** (for example `wsum_delay`, the recency-weighted
  months of delay). Credit officers need a glossary; the definitions are in `src/features.py`.
- **Explanation cost**: TreeSHAP over 658 trees takes about 0.25 s per application on one
  vCPU, so the Lambda now uses 1,024 MB (more CPU) and a 30 s timeout.
- **Cloud release**: deployed to Learner Lab on 2026-12-05 as Lambda version 3
  (`20261205T141027Z-lgbm-c74ffe3c326d`, 30 s end to end); a warm score with TreeSHAP took
  about 0.84 s, slower than the 0.25 s measured locally ([8](08_cloud_evidence.md)).

## Reproduce

```bash
make all             # trains logistic, GBM and LightGBM, then runs the gates
python -m src.kpi    # KPIs (explanation locality on a seeded sample of 500)
make tune            # optional: repeat the Optuna search (pip install optuna)
```

The full model study (XGBoost, CatBoost, MLP, ensembles, bootstrap comparisons) was run
outside the repository on the same split; its summary is above.
