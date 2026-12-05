# 6. Demo on `main`: end-to-end run

Everything below runs from a fresh clone of `main`.

## A. Offline (any laptop, ~3 minutes)

```bash
python3 -m venv .venv && source .venv/bin/activate
python -m pip install -r requirements.txt
make demo          # tests -> data -> clean -> train -> drift -> fairness -> promote -> score -> officer review
python -m src.kpi  # KPIs with denominators -> reports/kpi.json
```

Expected (verified 2026-12-05 on branch `feat/lightgbm-challenger`): 49 tests pass;
logistic AUC 0.7142, GBM AUC 0.7773, LightGBM AUC 0.7824; the sample applicant gets
`RECOMMEND_ENHANCED_REVIEW` (PD 0.7395) from the LightGBM champion with factors
`wsum_delay`, `pay_0`, `sum_delay` and `final_decision: null`; the simulated officer
review sets `final_decision: DECLINE`; K2 default capture 1,505 / 1,659.

The registry records LightGBM as champion (switched on 2026-12-05), so a rerun shows
`{"previous_champion": "lgbm", "challenger": "gbm", "promoted": false}`. To replay the
switch in a demo, run `python -m src.promote --incumbent gbm`, which gives
`{"previous_champion": "gbm", "challenger": "lgbm", "promoted": true}`.

The first run downloads UCI 350 (network needed). Later runs use the cache in `data/raw/`.

## B. Cloud (AWS Learner Lab, us-east-1)

1. Start Lab, open CloudShell, clone the repo, `python3 -m pip install -r requirements.txt && make all`.
2. First time: `bash aws/deploy_learner_lab.sh champion` (S3 layers, Athena, DynamoDB, release).
3. Later model updates: `python -m aws.release deploy --model champion`.
4. Score: `aws lambda invoke --function-name risk-score --qualifier live ... --payload file://aws/sample_request.json`.
5. Officer review: invoke again with `{"action":"review","request_id":"<id>","officer_id":"officer-01","final_decision":"DECLINE","reason":"..."}`.
6. Switch back: `python -m aws.release rollback`; check with `python -m aws.release status`.
7. Evidence: `python -m aws.collect_evidence` → `docs/final/evidence/`.

Or use GitHub: put the lab's three credential values in repository secrets, then
**Actions → deploy → Run workflow** (model = champion, tick the sign-off box).

## C. Demo script (matches the "must see" items)

| Step | Show | Command / screen |
|---|---|---|
| 1 | Model update | Edit a hyperparameter in `src/train.py`, open a PR |
| 2 | Automated tests | PR checks: 49 tests, pipeline, AUC + champion gates |
| 3 | Champion/challenger + fairness | `reports/promotion.json`, `reports/fairness.json` artifacts |
| 4 | Deployment | Actions → deploy → Run workflow; release output shows smoke test then alias switch |
| 5 | Recommendation + per-case factors | Lambda response |
| 6 | Human review | Review action → DynamoDB item `REVIEWED` |
| 7 | Rollback | `python -m aws.release rollback` |
