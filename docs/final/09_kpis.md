# 9. KPIs with measured results and denominators

Population: UCI 350 held-out test set (stratified 25%, seed 42): **7,500** applicants,
**1,659** actual defaulters. Champion: GBM `v20261203185839`. Source: `reports/kpi.json`
(`python -m src.kpi`), `reports/metrics.json`.

| KPI | Target | Result | Numerator / denominator | Status |
|---|---|---|---|---|
| K1 Discrimination (AUC) of the deployed champion | ≥ 0.70 | **0.7773** | ranked on 7,500 applicants (1,659 defaulters) | Met |
| K2 Default capture: actual defaulters routed to officer review (PD ≥ 0.10) | ≥ 90% | **92.3%** | 1,532 / 1,659 | Met |
| K3 Missed defaults among approve recommendations | ≤ 10% | **6.5%** | 127 / 1,968 | Met |
| K4 Applications with per-case factors | 100% | **100%** | 7,500 / 7,500 | Met |
| K5 Final decisions made by the model | 0 | **0** | 0 / 7,500 (all pending officer review) | Met |
| K6 Automated test pass rate on `main` | 100% | **100%** | 35 / 35 | Met |

Targets K2 and K3 were added in Sprint 4 (after the midterm); the team should confirm them with the credit risk owner.

Secondary measurements:

- KS: GBM 0.4241 vs logistic 0.3760 (same 7,500 applicants).
- Officer workload: 5,532 / 7,500 (73.8%) recommended for standard or enhanced review; 1,301 / 7,500 (17.3%) enhanced.
- Fairness: age-band approval-recommendation gap 11.0 pp (GBM) and 11.2 pp (logistic) vs 5 pp threshold, so **not met**; sign-off required (`reports/fairness.json`).
- Deployment lead time in Learner Lab (2026-12-05 run): first full deploy of the champion (S3 layers, Athena, DynamoDB, Lambda release, smoke test) **46 s** measured with `date`; challenger switch plus rollback finished within **9 s** of the challenger manifest timestamp (16:25:10 to 16:25:19 UTC, see `docs/final/08_cloud_evidence.md`). Midterm run on 2026-11-04 took about 3 minutes end to end.

## Validation checks (not performance results)

These prove a mechanism works. They are not reported as KPIs (midterm feedback F3).

| Check | Result |
|---|---|
| PSI detector flags a known injected shift (mean +1 SD) and not an unshifted sample | passes (`tests/test_pipeline.py::test_psi_detects_drift`) |
| PSI between random reference/comparison splits of UCI 350 | all 19 features < 0.003, status OK (`reports/drift.json`); not a temporal drift study |
| GBM JSON vs sklearn predictions | max absolute error 3.9e-16 on 7,500 applicants |
| TreeSHAP vs brute-force Shapley values | equal within 1e-10 (`tests/test_explanations.py`) |
