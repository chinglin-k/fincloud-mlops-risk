# 8. Cloud evidence

## Final run (UCI data, final code, 2026-12-05 00:21-00:25 Taiwan time)

**Status: collected.** Learner Lab account `975049908408`, us-east-1, run from CloudShell
(Python 3.13) on the `main` commit that contains PR #12-#14 and #20:

```bash
make all && python3 -m pytest -q                      # 35 passed
bash aws/deploy_learner_lab.sh champion               # GBM -> Lambda version 1 (46 s end to end)
python3 -m aws.release deploy --model logistic        # challenger switch -> version 2
python3 -m aws.release rollback                       # back to GBM, version 1
python3 -m aws.collect_evidence                       # files below
```

Generated files (byte-identical to the CloudShell copies, SHA-256 checked):
[cloud_evidence_20261204T162519Z.md](evidence/cloud_evidence_20261204T162519Z.md) ·
[cloud_evidence_20261204T162519Z.json](evidence/cloud_evidence_20261204T162519Z.json)

| Field | Value |
|---|---|
| Region | us-east-1 |
| S3 bucket | `fincloud-mlops-risk-975049908408` (versioning Enabled, SSE AES256) |
| S3 paths | `raw/applications/uci_credit_card.csv`, `processed/applications/applications.csv`, `curated/features/features.csv`, `releases/risk-score/live/<release-id>/manifest.json` (2 releases) |
| Athena Query IDs | `bec8b007-d408-4c6d-a8ef-6d09714a9906` (row count and default rate: n = 30,000, defaults 6,636, 22.12%) · `32eef22f-d6ad-42f6-95f5-7f5e6a200acb` (default rate by `pay_0`, 11 rows) |
| Releases | `20261204T162433Z-gbm-7e7666aca28d` (Lambda version 1, model `v20261204162143-gbm`) · `20261204T162510Z-logistic-7fe4aab73910` (version 2, challenger) |
| Lambda `live` alias | version 1 after rollback; alias description records `previous_release_id` = the logistic release |
| Scoring (sample request) | PD 0.7848, `RECOMMEND_ENHANCED_REVIEW`, `PENDING_OFFICER_REVIEW`, TreeSHAP factors `pay_0` +1.4831, `pay_6` +0.2234, `pay_5` +0.2190 (log-odds) |
| DynamoDB request_id reviewed | `1b908e71-e29d-4ff3-9a46-ac983c505f12`: before `PENDING_OFFICER_REVIEW`, final_decision null; after `REVIEWED`, `DECLINE` by `officer-demo`, outcome `DECIDED_AFTER_REVIEW` |

Screenshots (account header cropped):

| Screen | File |
|---|---|
| S3 bucket layers | [s3_bucket_layers.jpg](evidence/img/s3_bucket_layers.jpg) |
| Athena recent queries with Query IDs | [athena_recent_queries.jpg](evidence/img/athena_recent_queries.jpg) |
| Lambda `live` alias (version 1, previous release) | [lambda_live_alias.jpg](evidence/img/lambda_live_alias.jpg) |
| Lambda versions 1 (gbm) and 2 (logistic) | [lambda_versions.jpg](evidence/img/lambda_versions.jpg) |
| DynamoDB audit item after officer review | [dynamodb_reviewed_item.jpg](evidence/img/dynamodb_reviewed_item.jpg) |

## Previous run (midterm MVP, synthetic data, 2026-11-04 23:45 Taiwan time)

Historical evidence only; data and code have changed since.

| Field | Value |
|---|---|
| Region | us-east-1 (Learner Lab account shown in screenshots) |
| Athena Query IDs | `ee6e4e20-cfcc-4109-aa88-b7982c365fea` (CREATE DATABASE), `29445b1c-2b90-4772-9ff5-13314273a0e8` (CREATE TABLE), `0fd3c417-887c-498a-a932-6a8d89bda27b` (SELECT count / default rate) |
| Athena result | n = 10,000, default rate 21.59% |
| DynamoDB audit request_id | `87401110-9266-4391-b061-7778500b9850` (PD 0.7957) |
| Screenshots | [01 CloudShell](../img/01_cloudshell_end_to_end.png) · [02 S3](../img/02_s3_data_layers.png) · [03 Lambda](../img/03_lambda_risk_score.png) · [04 DynamoDB](../img/04_dynamodb_audit.png) · [05 Athena](../img/05_athena_queries.png) · [06 Pricing](../img/06_pricing_calculator.png) |
