# 3. Quantified pain points

All numbers are measured in this repository on the UCI 350 held-out test set
(7,500 applicants, 1,659 actual defaulters, stratified 25%, seed 42) or from the
GitHub Actions history. Reproduce with `make all && python -m src.kpi`.

| # | Pain point (model owner's view) | Measured before the fix | Measured now | Evidence |
|---|---|---|---|---|
| P1 | **Explanations from a global ranking are wrong for most applicants.** One fixed top-3 list (`pay_0`, `limit_bal`, `bill_amt1`) is shown to everyone. | Top factor wrong for **2,420 / 7,500 (32.3%)**; top-3 set wrong for **5,684 / 7,500 (75.8%)**. GBM returned no factors at all (0 / 7,500 explained). | Every applicant gets their own exact TreeSHAP factors: **7,500 / 7,500**; **170** distinct top-3 sets. | `reports/kpi.json` → `explanation_locality`; `tests/test_explanations.py` |
| P2 | **The model could approve without a human.** | Midterm design: every PD < 0.10 was `AUTO_APPROVE` with no officer step. On today's champion that would be **1,968 / 7,500 (26.2%)** applications, including **127** actual defaulters. | **0 / 7,500** final decisions made by the model; all are `PENDING_OFFICER_REVIEW` until an officer decides. | `reports/kpi.json`; `tests/test_releases.py::test_officer_confirms_recommendation_once_through_live_alias` |
| P3 | **Fairness was not monitored.** | No group metric existed. | Age-band approval-recommendation gap measured: logistic **11.2 pp**, GBM **11.0 pp** (alert threshold 5 pp) → sign-off required before deployment. | `reports/fairness.json` |
| P4 | **A better model could not be switched in by rule.** Logistic was champion by fixed choice even with lower AUC. | Champion AUC **0.7142** while challenger had **0.7773** (gap **0.0631**). | Gate promoted GBM after 5 / 5 checks passed. | `reports/promotion.json` |
| P5 | **Each model change needs a manual, repeatable check.** | Midterm CI: 1 gate (logistic AUC ≥ 0.70). | CI: **35** tests + AUC gate + champion gate on every push; 17 / 17 completed CI runs succeeded (2026-11-04 to 2026-12-04, before this report was merged). | GitHub Actions history |

Workload note: with the current demo bands, officers review **5,532 / 7,500 (73.8%)**
of applications in depth (`RECOMMEND_STANDARD_REVIEW` or `ENHANCED_REVIEW`). Calibrating
these bands with the credit team is listed as future work.
