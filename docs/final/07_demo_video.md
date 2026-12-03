# 7. Demo video (≤ 2 minutes)

**Status: to be recorded by the team** on the final `main` after the Learner Lab run.

- Final video link: **TODO, add a clickable link here** (YouTube unlisted or Google Drive, viewable by anyone with the link)
- Midterm MVP video (73 s, synthetic data, historical only): [docs/demo/11501_FinCloud_13_MLOps_Demo.mp4](../demo/11501_FinCloud_13_MLOps_Demo.mp4)

## Storyboard (target 115 s)

| Time | Scene | What to show | Narration (short) |
|---|---|---|---|
| 0:00–0:10 | Title | Architecture diagram | "Credit risk MLOps on AWS, from model update to audited recommendation." |
| 0:10–0:25 | Model update | PR diff in `src/train.py` | "The model owner changes the model and opens a pull request." |
| 0:25–0:40 | Automated tests | PR checks green (35 tests, gates) | "CI retrains, runs 35 tests, the AUC and champion gates." |
| 0:40–0:55 | Champion/challenger + fairness | `promotion.json`, `fairness.json` | "GBM beats logistic by 0.063 AUC with no fairness regression; the age-band alert needs sign-off." |
| 0:55–1:10 | Deployment | deploy workflow run, release log | "One click deploys a new Lambda version, smoke-tests it, then moves the live alias." |
| 1:10–1:30 | Recommendation + human review | Lambda response with factors; review call; DynamoDB item | "The model only recommends, with this applicant's own factors. The officer decides, once." |
| 1:30–1:45 | Rollback + evidence | `aws.release rollback`, Athena Query IDs | "Rollback is checked; every step leaves evidence." |
| 1:45–1:55 | Close | KPI table | "Template ready for the credit risk team." |

Record at 1080p; keep the AWS account ID visible only where needed.
