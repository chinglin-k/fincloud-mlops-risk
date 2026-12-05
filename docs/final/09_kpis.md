# 9. KPIs with measured results and denominators

Population: UCI 350 held-out test set (stratified 25%, seed 42): **7,500** applicants,
**1,659** actual defaulters. Champion: LightGBM `v20261205114348-lgbm` (promoted 2026-12-05; previous champion GBM). Source: `reports/kpi.json`
(`python -m src.kpi`), `reports/metrics.json`.

| KPI | Target | Result | Numerator / denominator | Status |
|---|---|---|---|---|
| K1 Discrimination (AUC) of the champion | ≥ 0.70 | **0.7824** (GBM 0.7773) | ranked on 7,500 applicants (1,659 defaulters) | Met |
| K2 Default capture: actual defaulters routed to officer review (PD ≥ 0.10) | ≥ 90% | **90.7%** (GBM 92.3%) | 1,505 / 1,659 | Met |
| K3 Missed defaults among approve recommendations | ≤ 10% | **6.8%** (GBM 6.5%) | 154 / 2,281 | Met |
| K4 Applications with per-case factors | 100% | **100%** | 7,500 / 7,500 | Met |
| K5 Final decisions made by the model | 0 | **0** | 0 / 7,500 (all pending officer review) | Met |
| K6 Automated test pass rate on `main` | 100% | **100%** | 49 / 49 | Met |

Targets K2 and K3 were added in Sprint 4 (after the midterm); the team should confirm them with the credit risk owner.

Secondary measurements:

- KS: LightGBM 0.4306, GBM 0.4241, logistic 0.3760; F1 0.5472 / 0.5388 / 0.5075; Brier 0.1343 / 0.1353 / 0.1461 (same 7,500 applicants).
- Trade-off of the switch: approve recommendations rise from 1,968 to 2,281 (+4.2 pp) while the default rate inside the approve band moves from 6.45% to 6.75% (within the 0.5 pp gate); default capture falls from 92.3% to 90.7%, still above target.
- Officer workload: 5,219 / 7,500 (69.6%) recommended for standard or enhanced review (GBM 73.8%); 1,477 / 7,500 (19.7%) enhanced.
- Fairness: age-band approval-recommendation gap 9.9 pp (LightGBM) and 11.0 pp (GBM) vs 5 pp threshold, so **not met**; sign-off required (`reports/fairness.json`).
- Deployment lead time in Learner Lab (2026-12-05 run): first full deploy of the then-champion GBM (S3 layers, Athena, DynamoDB, Lambda release, smoke test) **46 s** measured with `date`; challenger switch plus rollback finished within **9 s** of the challenger manifest timestamp (16:25:10 to 16:25:19 UTC, see `docs/final/08_cloud_evidence.md`). Midterm run on 2026-11-04 took about 3 minutes end to end. LightGBM champion release (2026-12-05 22:10 Taiwan time): **30 s** for the same script, with the stack already in place.

## Validation checks (not performance results)

These prove a mechanism works. They are not reported as KPIs (midterm feedback F3).

| Check | Result |
|---|---|
| PSI detector flags a known injected shift (mean +1 SD) and not an unshifted sample | passes (`tests/test_pipeline.py::test_psi_detects_drift`) |
| PSI between random reference/comparison splits of UCI 350 | all 19 features < 0.003, status OK (`reports/drift.json`); not a temporal drift study |
| GBM JSON vs sklearn predictions | max absolute error 3.9e-16 on 7,500 applicants |
| LightGBM JSON vs LightGBM predictions | max absolute error 9.7e-16 on 7,500 applicants |
| TreeSHAP vs LightGBM `pred_contrib` | equal within 1e-9 (`tests/test_lgbm.py`) |
| TreeSHAP vs brute-force Shapley values | equal within 1e-10 (`tests/test_explanations.py`) |
