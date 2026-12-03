# 8. Cloud evidence

## Final run (UCI data, final code)

**Status: to be collected by the team.** Run the deploy workflow or, in CloudShell:

```bash
bash aws/deploy_learner_lab.sh champion   # or: python -m aws.release deploy --model champion
python -m aws.collect_evidence             # writes docs/final/evidence/cloud_evidence_<UTC>.md/.json
```

Then commit the generated files plus these screenshots into `docs/final/evidence/`:
S3 bucket layers, Athena recent queries (Query IDs visible), Lambda `live` alias and
versions, DynamoDB item before and after review, CloudShell output.

| Field | Value |
|---|---|
| Region | us-east-1 |
| S3 bucket | `fincloud-mlops-risk-<account>` |
| S3 paths | `raw/applications/uci_credit_card.csv`, `processed/applications/applications.csv`, `curated/features/features.csv`, `releases/risk-score/live/<release-id>/{model.json,function.zip,manifest.json}` |
| Athena Query IDs | TODO from `cloud_evidence_*.md` |
| Lambda version behind `live` | TODO |
| DynamoDB request_id reviewed | TODO |

## Previous run (midterm MVP, synthetic data, 2026-11-04 23:45 Taiwan time)

Historical evidence only; data and code have changed since.

| Field | Value |
|---|---|
| Region | us-east-1 (Learner Lab account shown in screenshots) |
| Athena Query IDs | `ee6e4e20-cfcc-4109-aa88-b7982c365fea` (CREATE DATABASE), `29445b1c-2b90-4772-9ff5-13314273a0e8` (CREATE TABLE), `0fd3c417-887c-498a-a932-6a8d89bda27b` (SELECT count / default rate) |
| Athena result | n = 10,000, default rate 21.59% |
| DynamoDB audit request_id | `87401110-9266-4391-b061-7778500b9850` (PD 0.7957) |
| Screenshots | [01 CloudShell](../img/01_cloudshell_end_to_end.png) · [02 S3](../img/02_s3_data_layers.png) · [03 Lambda](../img/03_lambda_risk_score.png) · [04 DynamoDB](../img/04_dynamodb_audit.png) · [05 Athena](../img/05_athena_queries.png) · [06 Pricing](../img/06_pricing_calculator.png) |
