# 5. Final architecture

![Final architecture](img/architecture_final.png)

Regenerate: `python -m src.make_report_figures`.

## Region

All implemented resources run in **us-east-1 (N. Virginia)**, the Learner Lab
region. A production deployment for a Taiwanese bank would move to the AWS
**Asia Pacific (Taipei) Region, `ap-east-2`** (opened June 2025) to keep data
in Taiwan (see [10](10_compliance.md)).

## Data flow

```mermaid
flowchart LR
  subgraph GH[GitHub]
    R[Repo: code + model JSON] -->|push / PR| CI[ci.yml: tests -> train -> drift -> fairness -> promote]
    CI -->|gates pass| D[deploy.yml: manual, model owner sign-off]
  end
  subgraph AWS[AWS us-east-1]
    S3D[(S3 raw / processed / curated)] --> ATH[Athena fincloud_risk.features]
    D -->|release tool| S3R[(S3 releases: model + ZIP + manifest)]
    S3R -->|pinned VersionId + SHA-256| L[Lambda risk-score:live]
    L -->|PENDING_OFFICER_REVIEW| DDB[(DynamoDB risk_score_audit)]
    O[Credit officer] -->|review action| L
  end
  R -->|deploy_learner_lab.sh| S3D
  APP[Loan origination system] -->|application| L
```

1. **Ingest**: `data/fetch_data.py` downloads UCI 350; `src/clean.py` writes raw → processed → curated; IDs become salted SHA-256 tokens; sex, education, marriage and age go to a separate fairness file.
2. **Train and gate**: `ci.yml` runs tests, trains logistic, GBM and LightGBM (61 behavioural features from `src/features.py`), checks drift, fairness and the promotion gate.
3. **Release**: `aws.release deploy --model champion` stores the model and ZIP under `releases/` with a manifest, publishes a Lambda version, smoke-tests it, then moves the `live` alias; failures restore the previous alias.
4. **Score**: callers invoke `risk-score:live`; the response is PD + recommendation + per-case factors; an audit record is written as pending.
5. **Review**: the credit officer sends the review action; the audit record becomes `REVIEWED` with the final decision, officer ID, reason and outcome.
6. **Query**: Athena queries the curated layer; `aws.collect_evidence` records Query IDs.

## Governance layer

| Control | Implementation |
|---|---|
| Identity | Learner Lab `LabRole` only; no IAM roles created; no credentials in the repo (`.gitignore` blocks `.env`, `*.pem`; deploy secrets live in GitHub secrets) |
| Data protection | S3 SSE (AES-256), versioning, Block Public Access; tokenized IDs; sensitive attributes excluded from model inputs |
| Change control | CI gates, promotion gate, manual deploy with fairness sign-off, immutable release manifests, checked rollback |
| Human oversight | Every score pending until an officer decides; decision stored once |
| Explainability | Per-case SHAP factors in every response and audit record |
| Monitoring | PSI drift report, fairness report, release events, DynamoDB audit trail |
| Production only (dashed) | Taipei region, KMS customer-managed keys, VPC endpoints, CloudTrail data events, SageMaker Model Registry / Pipelines (US10) |
