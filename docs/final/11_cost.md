# 11. Cost: AWS Pricing Calculator vs Learner Lab limits

## Monthly estimate (USD)

AWS Pricing Calculator, us-east-1, re-run 2026-12-05 (Taiwan time) with the final design:
https://calculator.aws/#/estimate?id=4d0ab7ed6650aa67d861825125a5d6bab6712437
(screenshot: [07_pricing_calculator_final.jpg](../img/07_pricing_calculator_final.jpg))

Assumptions: 1,000,000 scoring requests per month, each writing one audit record, and at
most one officer review call per scored case (upper bound: every case is reviewed).

| Service | Inputs | Monthly (USD) |
|---|---|---|
| Lambda | 2,000,000 requests (1M scores + up to 1M reviews), 200 ms each, 128 MB, x86, no free tier | 1.23 |
| S3 | 100 GB Standard, 100,000 PUT/LIST, 1,000,000 GET | 3.20 |
| DynamoDB (on-demand) | 2,000,000 writes (score record + review update), 1,100,000 eventually consistent reads, 5 GB, 1 KB items | 2.57 |
| Athena | 20 queries / day, 1 GB scanned each | 2.97 |
| **Total** | | **9.97** (12 months 119.64) |

200 ms per request is conservative: GBM + TreeSHAP scoring measured locally at about 9 ms
(129 trees), so it already covers the explanation cost.

### Change from the midterm estimate

| | Midterm (2026-11-04) | Final (2026-12-05) |
|---|---|---|
| Link | [estimate 1e824c10…](https://calculator.aws/#/estimate?id=1e824c1048f35dd28db3850e7d57fe6ced01304c) | [estimate 4d0ab7ed…](https://calculator.aws/#/estimate?id=4d0ab7ed6650aa67d861825125a5d6bab6712437) |
| Lambda requests | 1,000,000 | 2,000,000 (officer review action) |
| DynamoDB writes / reads | 1,000,000 / 100,000 | 2,000,000 / 1,100,000 |
| Monthly total | US$8.68 | **US$9.97** (+US$1.29) |
| Versioned release artifacts in S3 | n/a | a few hundred KB per release, inside the 100 GB already priced |

## Learner Lab limits and fit

| Limit | Learner Lab | This project |
|---|---|---|
| Budget | This lab shows a **US$50** budget ("Used $7.8 of $50" after the final run, 2026-12-05); spending it all deactivates the account and loses all work | The whole project so far used US$7.8; the production-scale estimate (US$9.97 / month) would fit for about four months, and demo usage is a few hundred requests |
| Region | Lab region us-east-1 | All resources in us-east-1 |
| IAM | Cannot create or modify IAM roles or policies; `LabRole` provided | Lambda uses `LabRole`; the release tool creates no roles |
| Session | Timer per session; resources persist between sessions, credentials expire | Deploy secrets must be refreshed per session; resources are serverless, so nothing idles |
| ML services | SageMaker endpoints / pipelines limited | Pure-Python scorer on Lambda; SageMaker is a production design item (US10) |

Sources: AWS Academy Learner Lab Student Guide; AWS Lambda pricing https://aws.amazon.com/lambda/pricing/
