# Using this repo as an MLOps template for the credit risk team

The pipeline is model-agnostic. Replace the parts in the first table; keep the
governance parts in the second table.

## Replace

| Part | File | What to change |
|---|---|---|
| Data source | `data/fetch_data.py` | Load your approved, de-identified extract instead of UCI 350 |
| Schema and layers | `src/clean.py` | `FEATURES`, `SENSITIVE`, `TARGET`, column mapping, quality rules |
| Models | `src/train.py` | Candidate models and hyperparameters; keep the JSON export |
| Recommendation bands | `thresholds` in `src/train.py` | Calibrated bands agreed with credit policy |
| Fairness groups | `src/fairness.py` | Protected attributes and group definitions for your portfolio |
| Gate settings | `src/promote.py` | `MIN_AUC_UPLIFT`, `FAIRNESS_TOLERANCE` |
| Sample request | `aws/sample_request.json` | One valid request for smoke tests |
| Athena DDL | `aws/athena/create_tables.sql` | Curated table schema |

## Keep

| Part | Why |
|---|---|
| `src/score.py` recommendation + `validate_review` | Model never makes the final decision |
| Per-case SHAP (linear / TreeSHAP) | Explanations are about the applicant, not a global ranking |
| `tests/` | Explanation correctness, release safety, governance gates |
| `aws/release.py` | Versioned releases, smoke test, checked promotion and rollback |
| `.github/workflows/` | CI gates and the human-approved deploy |
| `aws/collect_evidence.py` | Audit evidence in one command |

## Checklist for a new model

1. `make all` passes locally and in CI.
2. `reports/promotion.json` shows all gates and any sign-off items.
3. Model owner runs **deploy** with sign-off.
4. `python -m aws.collect_evidence`; commit the evidence.
5. Keep the previous release; rollback is one command.
