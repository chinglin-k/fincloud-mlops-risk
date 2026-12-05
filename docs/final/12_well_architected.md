# 12. Well-Architected self-assessment and burndown

Scale: 1 = not addressed, 3 = addressed in Learner Lab with known gaps, 5 = production-ready.
Self-assessed by the team against the six pillars of the AWS Well-Architected Framework.

| Pillar | Score | What we do | Main gap / next step |
|---|---|---|---|
| Operational excellence | 4 | Everything as code; CI on every push; one-click deploy; release history and events; runbook ([6](06_demo_runbook.md)) | No alarms or dashboards (CloudWatch) yet |
| Security | 3 | LabRole only, no secrets in repo, S3 SSE + versioning + Block Public Access, checksum-pinned models, tokenized IDs | No KMS CMK, VPC endpoints or CloudTrail data events in Learner Lab; review action has no officer authentication |
| Reliability | 4 | Smoke test before alias switch, automatic restore on failure, checked rollback, RevisionId conflict protection, Lambda + DynamoDB multi-AZ by default | Single region; no load test |
| Performance efficiency | 4 | Dependency-free scorer (~0.25 s per LightGBM score with TreeSHAP on 658 trees, ~9 ms for GBM); Lambda sized to 1,024 MB so the explanation gets enough CPU; Athena on curated layer | CSV instead of Parquet for Athena; no provisioned concurrency tests |
| Cost optimization | 4 | Serverless pay-per-use; about US$24.81 / month for 1 M LightGBM scores plus reviews (measured Lambda duration) (GBM design US$9.97) ([11](11_cost.md)) | S3 lifecycle rules for old releases |
| Sustainability | 4 | No idle compute; small JSON models; data processed once per training run | Choose region with lower carbon intensity where data rules allow |

Biggest risk to fix first: **Security**, officer authentication on the review action
(production: API Gateway + Cognito or the bank's SSO, then pass `officer_id` from the token).

## Burndown

Sprint 4 (2026-12-03 to 2026-12-10, W13 → W14 rehearsal). Data: `docs/scrum/sprint4_backlog.csv`.
Update `done_date` as items finish and rerun `python -m src.make_report_figures`.

![Sprint 4 burndown](img/burndown_sprint4.png)

Earlier sprints: [Sprint 1](../img/burndown_sprint1.png), [Sprint 2](../img/burndown_sprint2.png)
(drafted at the midterm; their daily values are estimates, not tracked data).
