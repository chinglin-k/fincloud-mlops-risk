# 7. Demo video (≤ 2 minutes)

**Status: done (captioned version, 1 min 55 s).** Built on 2026-12-05 from the final Learner Lab run
(screenshots in `evidence/img/`) and the real outputs in `reports/` and `evidence/`. No narration track;
captions carry the story. The team may add a voice-over or re-upload to YouTube; keep the same storyboard.

- Final video link (plays in the browser): **[Watch the 115 s demo](https://cdn.jsdelivr.net/gh/chinglin-k/fincloud-mlops-risk@d10b71ec2205703190c5cdf6c51b19d8c50a609d/docs/demo/final_demo_2min.mp4)** (1920×1080, 2.0 MB)
- Same file in the repository: [docs/demo/final_demo_2min.mp4](../demo/final_demo_2min.mp4) (GitHub shows a "View raw" download for video files)
- Midterm MVP video (73 s, synthetic data, historical only): [docs/demo/11501_FinCloud_13_MLOps_Demo.mp4](../demo/11501_FinCloud_13_MLOps_Demo.mp4)

## Storyboard (115 s, as built)

| Time | Scene | What to show | Narration (short) |
|---|---|---|---|
| 0:00–0:10 | Title | Architecture diagram | "Credit risk MLOps on AWS, from model update to audited recommendation." |
| 0:10–0:25 | Model update | PR diff in `src/train.py` | "The model owner changes the model and opens a pull request." |
| 0:25–0:40 | Automated tests | `make all` + `pytest` output (35 passed), CI steps | "CI retrains, runs 35 tests, the AUC and champion gates." |
| 0:40–0:55 | Champion/challenger + fairness | gates from `promotion.json`, gaps from `fairness.json` | "GBM beats logistic by 0.063 AUC with no fairness regression; the age-band alert needs sign-off." |
| 0:55–1:10 | Deployment | Lambda versions 1 (gbm) and 2 (logistic) | "One click deploys a new Lambda version, smoke-tests it, then moves the live alias." |
| 1:10–1:30 | Recommendation + human review | Lambda response with factors; review call; DynamoDB item | "The model only recommends, with this applicant's own factors. The officer decides, once." |
| 1:30–1:45 | Rollback + evidence | `aws.release rollback`, Athena Query IDs | "Rollback is checked; every step leaves evidence." |
| 1:45–1:55 | Close | KPI table | "Template ready for the credit risk team." |

Record at 1080p; keep the AWS account ID visible only where needed.
