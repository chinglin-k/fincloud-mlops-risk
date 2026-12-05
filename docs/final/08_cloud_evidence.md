# 8. Cloud evidence

## LightGBM champion run (2026-12-05 22:06-22:12 Taiwan time)

**Status: collected.** Same Learner Lab account `975049908408`, us-east-1, CloudShell
(Python 3.13, LightGBM 4.7.0) on `main` at the PR #28 merge commit (`60827ee`):

```bash
make all && python3 -m pytest -q                      # 49 passed; pipeline 82 s
bash aws/deploy_learner_lab.sh champion               # LightGBM -> Lambda version 3 (30 s end to end)
python3 -m aws.collect_evidence                       # files below
```

Generated files (byte-identical to the CloudShell copies, SHA-256 checked):
[cloud_evidence_20261205T141117Z.md](evidence/cloud_evidence_20261205T141117Z.md) ·
[cloud_evidence_20261205T141117Z.json](evidence/cloud_evidence_20261205T141117Z.json)

| Field | Value |
|---|---|
| Model retrained in CloudShell | `v20261205140812-lgbm`: test AUC 0.7824, KS 0.4306, F1 0.5472, Brier 0.1343 (same as the repo and CI); promotion gates keep LightGBM as champion over GBM |
| Release | `20261205T141027Z-lgbm-c74ffe3c326d` (Lambda version 3) |
| Lambda `live` alias | version 3; alias description records `previous_release_id` = `20261204T162433Z-gbm-7e7666aca28d` (version 1), so `python3 -m aws.release rollback` returns to GBM |
| Lambda configuration | python3.12, 1,024 MB, 30 s timeout; max memory used 123 MB |
| Measured Lambda duration (CloudWatch `REPORT` lines) | score with TreeSHAP: 831 ms and 843 ms warm, 1,205 ms on a cold start (init 602 ms); officer review update: 15 ms |
| Athena Query IDs | `f4f8f74a-290f-406c-a6ea-3139b4135617` (n = 30,000, defaults 6,636, 22.12%) · `86b81157-1c5a-4bd2-89b3-c634ecb47ba0` (default rate by `pay_0`, 11 rows) |
| S3 | same bucket and layers as below; 3 release manifests under `releases/risk-score/live/` |
| Scoring (sample request) | PD 0.7395, `RECOMMEND_ENHANCED_REVIEW`, `PENDING_OFFICER_REVIEW`, TreeSHAP factors `wsum_delay` +0.686, `pay_0` +0.3763, `sum_delay` +0.2133 (log-odds) |
| DynamoDB request_id reviewed | `213ee286-f37c-4481-9e2c-d3e52349964e`: `model_type` `lgbm`, `lambda_version` 3; before `PENDING_OFFICER_REVIEW`, final_decision null; after `REVIEWED`, `DECLINE` by `officer-demo`, outcome `DECIDED_AFTER_REVIEW` |
| Sign-off condition (40-49 band) | default capture 89.3% (343 of 384 defaulters routed to review) in the CloudShell retrain, identical to the signed-off figure; no drift, condition met ([10](10_compliance.md)) |

Screenshots (account header cropped):

| Screen | File |
|---|---|
| Lambda `live` alias (version 3, previous release GBM) | [lambda_live_alias_lgbm.jpg](evidence/img/lambda_live_alias_lgbm.jpg) |
| Lambda versions 1 (gbm), 2 (logistic), 3 (lgbm, `live`) | [lambda_versions_lgbm.jpg](evidence/img/lambda_versions_lgbm.jpg) |
| DynamoDB audit item after officer review (`model_type` lgbm) | [dynamodb_reviewed_item_lgbm.jpg](evidence/img/dynamodb_reviewed_item_lgbm.jpg) |

## GBM run (UCI data, final code, 2026-12-05 00:21-00:25 Taiwan time)

Previous champion; kept because it shows the challenger switch and rollback.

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
