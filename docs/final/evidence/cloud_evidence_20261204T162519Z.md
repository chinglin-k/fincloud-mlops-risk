# Cloud evidence 2026-12-04T16:25:19+00:00

- Region: `us-east-1`
- Bucket: `fincloud-mlops-risk-975049908408` (versioning Enabled, encryption AES256)
- Lambda alias `risk-score:live` -> version 1

## Athena

| Query | Query ID | State | Result rows |
|---|---|---|---|
| row_count_and_default_rate | `bec8b007-d408-4c6d-a8ef-6d09714a9906` | SUCCEEDED | 1 |
| default_rate_by_latest_repayment_status | `32eef22f-d6ad-42f6-95f5-7f5e6a200acb` | SUCCEEDED | 11 |

## S3 paths

- `s3://fincloud-mlops-risk-975049908408/curated/features/features.csv`
- `s3://fincloud-mlops-risk-975049908408/processed/applications/applications.csv`
- `s3://fincloud-mlops-risk-975049908408/raw/applications/uci_credit_card.csv`
- `s3://fincloud-mlops-risk-975049908408/releases/risk-score/live/20261204T162433Z-gbm-7e7666aca28d/manifest.json`
- `s3://fincloud-mlops-risk-975049908408/releases/risk-score/live/20261204T162510Z-logistic-7fe4aab73910/manifest.json`

## Scoring and officer review

```json
{
  "score": {
    "model_version": "v20261204162143-gbm",
    "model_type": "gbm",
    "pd": 0.7848,
    "recommendation": "RECOMMEND_ENHANCED_REVIEW",
    "review_status": "PENDING_OFFICER_REVIEW",
    "final_decision": null,
    "explanation_method": "tree_shap",
    "top_factors": [
      "pay_0",
      "pay_6",
      "pay_5"
    ],
    "factor_contributions": [
      {
        "feature": "pay_0",
        "value": 2.0,
        "log_odds": 1.4831,
        "direction": "increases_risk"
      },
      {
        "feature": "pay_6",
        "value": 2.0,
        "log_odds": 0.2234,
        "direction": "increases_risk"
      },
      {
        "feature": "pay_5",
        "value": 2.0,
        "log_odds": 0.219,
        "direction": "increases_risk"
      }
    ],
    "request_id": "1b908e71-e29d-4ff3-9a46-ac983c505f12",
    "release_id": "20261204T162433Z-gbm-7e7666aca28d",
    "lambda_version": "1"
  },
  "officer_review": {
    "response": {
      "request_id": "1b908e71-e29d-4ff3-9a46-ac983c505f12",
      "review_status": "REVIEWED",
      "final_decision": "DECLINE",
      "review_outcome": "DECIDED_AFTER_REVIEW"
    },
    "audit_before": {
      "review_status": "PENDING_OFFICER_REVIEW",
      "recommendation": "RECOMMEND_ENHANCED_REVIEW",
      "final_decision": null
    },
    "audit_after": {
      "review_status": "REVIEWED",
      "recommendation": "RECOMMEND_ENHANCED_REVIEW",
      "final_decision": "DECLINE",
      "officer_id": "officer-demo",
      "review_outcome": "DECIDED_AFTER_REVIEW"
    }
  }
}
```
