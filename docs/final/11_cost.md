# 11. Cost: AWS Pricing Calculator vs Learner Lab limits

## Monthly estimate (USD)

AWS Pricing Calculator, us-east-1, saved 2026-11-04:
https://calculator.aws/#/estimate?id=1e824c1048f35dd28db3850e7d57fe6ced01304c
(screenshot: [06_pricing_calculator.png](../img/06_pricing_calculator.png))

Assumption: 1,000,000 scoring requests per month, each writing one audit record.

| Service | Monthly (USD) |
|---|---|
| Lambda | 0.62 |
| S3 | 3.20 |
| DynamoDB (on-demand) | 1.89 |
| Athena | 2.97 |
| **Total** | **8.68** (12 months 104.16) |

### Changes since the estimate

| Change | Effect | Estimated impact |
|---|---|---|
| GBM + TreeSHAP per request | Scoring time measured locally at ~9 ms per request (129 trees) | Even at +100 ms billed per request at 128 MB: 1,000,000 × 0.1 s × 0.125 GB = 12,500 GB-s × US$0.0000166667 ≈ **+US$0.21 / month** |
| Officer review action | One extra Lambda call + one DynamoDB update per reviewed case | At most doubles Lambda requests and DynamoDB writes: **≤ +US$2.51 / month** |
| Versioned release artifacts in S3 | A few hundred KB per release | < US$0.01 / month |

Upper bound after changes: about **US$11.4 / month**. The team should re-run the calculator
with these inputs and replace the link (Sprint 4 item S4-08).

## Learner Lab limits and fit

| Limit | Learner Lab | This project |
|---|---|---|
| Budget | Per-student credit shown in the lab (the AWS student guide cites US$100); spending it all deactivates the account and loses all work | Demo usage is a few hundred requests; even production-scale estimate (≈ US$11 / month) is far below the budget |
| Region | Lab region us-east-1 | All resources in us-east-1 |
| IAM | Cannot create or modify IAM roles or policies; `LabRole` provided | Lambda uses `LabRole`; the release tool creates no roles |
| Session | Timer per session; resources persist between sessions, credentials expire | Deploy secrets must be refreshed per session; resources are serverless, so nothing idles |
| ML services | SageMaker endpoints / pipelines limited | Pure-Python scorer on Lambda; SageMaker is a production design item (US10) |

Sources: AWS Academy Learner Lab Student Guide; AWS Lambda pricing https://aws.amazon.com/lambda/pricing/
