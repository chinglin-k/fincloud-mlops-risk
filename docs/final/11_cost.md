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

200 ms per request was conservative for GBM: GBM + TreeSHAP scoring measured locally at
about 9 ms, so it already covered the explanation cost.

### LightGBM champion (2026-12-05): recomputed Lambda line

LightGBM has 658 deeper trees. One score with TreeSHAP takes about **0.25 s on one vCPU**
(measured locally), and Lambda CPU is proportional to memory, so the function now runs
with 1,024 MB. For CPU-bound work the cost per score is roughly the same at any memory
size; only the duration changes.

| Lambda input | GBM design (calculator) | LightGBM (formula) |
|---|---|---|
| Scores | 1,000,000 × 200 ms × 128 MB | 1,000,000 × 500 ms × 1,024 MB = 500,000 GB-s |
| Officer reviews | 1,000,000 × 200 ms × 128 MB | 1,000,000 × 100 ms × 1,024 MB = 100,000 GB-s |
| Compute at US$0.0000166667 per GB-s | 0.83 | 10.00 |
| Requests at US$0.20 per million | 0.40 | 0.40 |
| **Lambda total** | **1.23** | **10.40** |
| **Monthly total** (S3, DynamoDB, Athena unchanged) | **9.97** | **19.14** |

The LightGBM figure uses AWS's published Lambda prices (https://aws.amazon.com/lambda/pricing/),
not a new calculator link; the 500 ms per score assumes about 0.58 vCPU at 1,024 MB plus the
DynamoDB write. The extra ~US$9 per million scores buys +4.2 pp approve recommendations at
almost the same default rate inside the approve band ([13](13_challenger_model.md)).

**Measured in Learner Lab (2026-12-05, [8](08_cloud_evidence.md)):** a warm score took
831-843 ms, not 500 ms, and an officer review update 15 ms. At 840 ms per score (and the
100 ms review assumption kept) the compute line becomes 940,000 GB-s = US$15.67, so the
Lambda line is about US$16.07 and the monthly total about **US$24.81** (US$297.72 a year).
Keep US$19.14 as the design target only if TreeSHAP is trimmed (for example explaining
just the enhanced-review cases); otherwise budget the measured figure.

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
| Budget | Actual Learner Lab spend for the whole project: **US$7.8** (lab panel after the final run, 2026-12-05); spending the whole lab budget deactivates the account and loses all work | Demo usage is a few hundred requests; the production-scale estimates (US$9.97 / month for GBM, about US$19.14 for LightGBM) are design figures, not lab spend |
| Region | Lab region us-east-1 | All resources in us-east-1 |
| IAM | Cannot create or modify IAM roles or policies; `LabRole` provided | Lambda uses `LabRole`; the release tool creates no roles |
| Session | Timer per session; resources persist between sessions, credentials expire | Deploy secrets must be refreshed per session; resources are serverless, so nothing idles |
| ML services | SageMaker endpoints / pipelines limited | Pure-Python scorer on Lambda; SageMaker is a production design item (US10) |

Sources: AWS Academy Learner Lab Student Guide; AWS Lambda pricing https://aws.amazon.com/lambda/pricing/
