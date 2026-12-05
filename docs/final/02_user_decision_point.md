# 2. Primary user and decision point

## Primary user (one)

**Credit risk model owner** in the bank's credit risk team. They own the default
model's performance, explanation quality and fairness, and answer to model risk
management and auditors for every version that is live.

Other stakeholders are served through this user's decision but are not primary:
credit officers (consume recommendations and make the final credit decision),
compliance / audit (read the audit trail).

## Decision point

> **After a model update, should version N be promoted to `risk-score:live`, held, or rolled back?**

| Input the model owner sees | Source in the repo |
|---|---|
| AUC / KS / F1 / Brier of every model on 7,500 held-out applicants | `reports/metrics.json` |
| Re-validated recommendation thresholds (training OOF) | `reports/threshold_validation.json` |
| Fairness gaps by sex and age band, both models | `reports/fairness.json` |
| Gate results: significant AUC uplift (bootstrap 95% CI), KS, approve-band default rate, fairness non-regression, per-case explanation, JSON parity | `reports/promotion.json` |
| Fairness alerts that need explicit sign-off | `requires_sign_off` in `reports/promotion.json` |
| Smoke test of the candidate Lambda version before the alias moves | `python -m aws.release deploy` output |
| Release and rollback history | `python -m aws.release history` |

| Option | Action |
|---|---|
| Promote | Run `deploy.yml` (model = champion) and tick the sign-off box if alerts are listed |
| Hold | Do nothing; the current alias keeps serving |
| Roll back | `python -m aws.release rollback` (checked before and after the alias switch) |

The model owner never decides an individual credit application. That decision
stays with the credit officer through the review action (see [10](10_compliance.md)).
