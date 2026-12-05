# Cloud evidence 2026-12-05T14:11:17+00:00

- Region: `us-east-1`
- Bucket: `fincloud-mlops-risk-975049908408` (versioning Enabled, encryption AES256)
- Lambda alias `risk-score:live` -> version 3

## Athena

| Query | Query ID | State | Result rows |
|---|---|---|---|
| row_count_and_default_rate | `f4f8f74a-290f-406c-a6ea-3139b4135617` | SUCCEEDED | 1 |
| default_rate_by_latest_repayment_status | `86b81157-1c5a-4bd2-89b3-c634ecb47ba0` | SUCCEEDED | 11 |

## S3 paths

- `s3://fincloud-mlops-risk-975049908408/curated/features/features.csv`
- `s3://fincloud-mlops-risk-975049908408/processed/applications/applications.csv`
- `s3://fincloud-mlops-risk-975049908408/raw/applications/uci_credit_card.csv`
- `s3://fincloud-mlops-risk-975049908408/releases/risk-score/live/20261204T162433Z-gbm-7e7666aca28d/manifest.json`
- `s3://fincloud-mlops-risk-975049908408/releases/risk-score/live/20261204T162510Z-logistic-7fe4aab73910/manifest.json`
- `s3://fincloud-mlops-risk-975049908408/releases/risk-score/live/20261205T141027Z-lgbm-c74ffe3c326d/manifest.json`

## Scoring and officer review

```json
{
  "score": {
    "model_version": "v20261205140812-lgbm",
    "model_type": "lgbm",
    "pd": 0.7395,
    "recommendation": "RECOMMEND_ENHANCED_REVIEW",
    "review_status": "PENDING_OFFICER_REVIEW",
    "final_decision": null,
    "explanation_method": "tree_shap",
    "top_factors": [
      "wsum_delay",
      "pay_0",
      "sum_delay"
    ],
    "factor_contributions": [
      {
        "feature": "wsum_delay",
        "value": 2.0,
        "log_odds": 0.686,
        "direction": "increases_risk"
      },
      {
        "feature": "pay_0",
        "value": 2.0,
        "log_odds": 0.3763,
        "direction": "increases_risk"
      },
      {
        "feature": "sum_delay",
        "value": 12.0,
        "log_odds": 0.2133,
        "direction": "increases_risk"
      }
    ],
    "request_id": "213ee286-f37c-4481-9e2c-d3e52349964e",
    "release_id": "20261205T141027Z-lgbm-c74ffe3c326d",
    "lambda_version": "3"
  },
  "officer_review": {
    "response": {
      "request_id": "213ee286-f37c-4481-9e2c-d3e52349964e",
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
