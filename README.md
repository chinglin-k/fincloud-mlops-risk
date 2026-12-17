# Financial MLOps: UCI Credit Card Default Risk

FCU 11501 Financial Cloud Practice · Group 13

**Final report:** [docs/final/README.md](docs/final/README.md) (12-item checklist with evidence) ·
**Champion model:** [LightGBM on behavioural features](docs/final/13_challenger_model.md) ·
**Template guide:** [docs/final/TEMPLATE.md](docs/final/TEMPLATE.md)

## Demo videos

Click a picture to play the video in the browser (Ctrl+click or middle-click opens it in a new tab; GitHub does not allow links in README files to open a new tab by themselves).

| Narrated walkthrough (119.7 s) | Live run recording (134.5 s) |
|---|---|
| [![Narrated demo video](docs/demo/img/thumb_narrated.jpg)](https://cdn.jsdelivr.net/gh/chinglin-k/fincloud-mlops-risk@c2be779fcf852897b0337354a7eedeca455427c7/docs/demo/final_demo_2min.mp4) | [![Live run recording](docs/demo/img/thumb_live_run.jpg)](https://cdn.jsdelivr.net/gh/chinglin-k/fincloud-mlops-risk@9397e54e0be7041191942a31e9a81c72befd408a/docs/demo/live_run.mp4) |
| Animated architecture, deployment path, gates, fairness, officer review and the LightGBM cloud run, with Traditional Chinese narration and bilingual subtitles. File: [docs/demo/final_demo_2min.mp4](docs/demo/final_demo_2min.mp4) | Real commands on a fresh machine, narrated step by step: tests, training, drift, fairness, gates, scoring and officer review, then the recorded Learner Lab evidence. Narration, bilingual subtitles, sound effects and animation. File: [docs/demo/live_run.mp4](docs/demo/live_run.mp4) · [how it was made](docs/demo/live/README.md) |

## Overview

Train locally, publish the model to S3, score with AWS Lambda, and record each
score in DynamoDB. The current champion is **LightGBM on 61 behavioural features**
(AUC 0.7824 on 7,500 held-out applicants); the previous GBM champion is kept as the
rollback target. The current dataset is **UCI 350: Default of Credit Card Clients**.
The earlier synthetic loan dataset is no longer used by `make all`.

## Dataset and schema

Source: Yeh, I. (2009), *Default of Credit Card Clients*, UCI Machine Learning
Repository, https://doi.org/10.24432/C55S3H. License: **CC BY 4.0**.
Dataset page: https://archive.ics.uci.edu/dataset/350/default+of+credit+card+clients

`data/fetch_data.py` uses `from ucimlrepo import fetch_ucirepo` and
`fetch_ucirepo(id=350)`. It saves the original data, metadata, and variable definitions
in `data/raw/`. Downloads are cached; use `python -m data.fetch_data --refresh`
to fetch again. Network access is required for the first run.

- 30,000 records; 23 original features plus ID and target.
- Target: `default_next_month` (UCI `Y`), 1 = default, 0 = no default.
  This predicts default **next month**, not over 12 months.
- Model inputs: 19 numeric features, listed below. The LightGBM model derives 42 more
  from them (`src/features.py`, 61 in total); the same code runs in training and in Lambda.
- `sex`, `education`, `marriage`, `age` are stored separately in
  `data/curated/fairness_attrs.csv`; they are excluded from model inputs.
  This separation does not itself constitute a fairness evaluation.
- Original ID is replaced with a salted SHA-256 token in curated data.
  Set `TOKEN_SALT` for a non-demo salt.
- Original negative repayment codes and negative bill balances are preserved.
  No income, debt ratio, application month, or missingness flags are invented.

| Curated column | UCI field | Meaning |
|---|---|---|
| `limit_bal` | X1 | Credit limit, TWD |
| `pay_0`, `pay_2` … `pay_6` | X6–X11 | Repayment status, September–April 2005 |
| `bill_amt1` … `bill_amt6` | X12–X17 | Bill statement amounts, September–April, TWD |
| `pay_amt1` … `pay_amt6` | X18–X23 | Previous payment amounts, September–April, TWD |
| `customer_token` | ID | Token, excluded from training |
| `default_next_month` | Y | Target, excluded from inputs |

## Local setup and training

From the repository directory, using the existing parent virtual environment:

```fish
source ../.venv/bin/activate.fish
uv pip install --python ../.venv/bin/python -r requirements.txt
make all
python -m pytest -q
python src/local_demo.py
```

For a fresh environment using Bash:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
make all
python -m pytest -q
python src/local_demo.py
```

`make all` runs `data -> clean -> train -> drift -> fairness -> promote`. Individual
stages are also available as `make data`, `make clean`, `make train`, `make drift`,
`make fairness`, and `make promote`. `make demo` runs the tests, the whole pipeline,
then scores the sample with the selected champion and records a simulated officer review.

- Layers: `data/raw/uci_credit_card.csv` -> `data/processed/applications.csv`
  -> `data/curated/features.csv`.
- Stratified random split: 22,500 training / 7,500 test records, seed 42.
- Logistic regression: StandardScaler fitted **only on training data**; no log
  transform because bill balances can be negative.
- HistGradientBoostingClassifier (`gbm`): depth 4, learning rate 0.05, 300 iterations.
- LightGBM (`lgbm`): 61 features, 658 trees, learning rate 0.0069, 35 leaves; hyperparameters
  from an offline Optuna search on the training split only (`config/lgbm_params.json`;
  rerun with `make tune`, needs `pip install optuna`). One thread, deterministic mode.
- Every model also gets 5-fold out-of-fold (OOF) predictions on the training split. They
  choose the reported F1 / accuracy thresholds and re-validate each non-champion model's
  approve band (`reports/threshold_validation.json`), so the test split is used only once.
- Logistic was the first champion (decision D3), then GBM (2026-12-04), then LightGBM
  (2026-12-05). The champion changes only through the promotion gate below.
- Reports: `reports/data_quality.json`, `metrics.json`, `threshold_validation.json`, `drift.json`.
- Models: `models/{logistic,gbm,lgbm}_model.json`, `models/registry.json`; pickles are local only.
  CSV datasets and pickle models are excluded from Git.
- CI runs tests and training and requires logistic AUC >= 0.70 and champion AUC >= 0.70.

Verified UCI run (2026-12-05, 7,500 held-out applicants):

| Model | AUC | KS | F1 | Accuracy | Brier |
|---|---|---|---|---|---|
| Logistic | 0.7142 | 0.3760 | 0.5075 | 0.8157 | 0.1461 |
| GBM | 0.7773 | 0.4241 | 0.5388 | 0.8179 | 0.1353 |
| **LightGBM (champion)** | **0.7824** | **0.4306** | **0.5472** | **0.8193** | **0.1343** |

F1 and accuracy use thresholds chosen on training OOF predictions. Accuracy barely moves
because predicting "no default" for everyone already scores 0.779. Dependencies use
minimum versions, so results may vary slightly with library versions. Design and
trade-offs: [docs/final/13_challenger_model.md](docs/final/13_challenger_model.md).

The drift stage compares seeded random reference/comparison subsets of this
historical dataset. It is a pipeline check, **not a temporal or live drift study**.
No automatic retraining is triggered. An ALERT sets the report's `retrain` flag.

## Fairness monitoring and champion / challenger

`make fairness` joins held-out test scores to the separately stored sensitive
attributes by token and writes `reports/fairness.json` for **both** models:

- `approve_recommendation_rate` per group (demographic parity);
- `default_capture_rate`: share of actual defaulters routed to officer review
  per group (equal opportunity).

Groups are sex and age band (<30, 30-39, 40-49, 50+). A gap above 5 percentage
points between groups is an ALERT (US9). Sensitive attributes are never model inputs.

`make promote` (`src/promote.py`) decides whether the challenger (the newest evaluated
model that is not the champion) replaces the champion. All gates must pass:

| Gate | Rule | LightGBM vs GBM (2026-12-05) |
|---|---|---|
| AUC uplift significant | paired bootstrap (1,000 resamples) 95% CI lower bound > 0 | +0.0050 [0.0004, 0.0096] |
| KS | challenger KS >= champion KS | +0.0065 |
| Approve-band default rate | challenger <= champion + 0.5 pp (held-out) | 6.75% vs 6.45% |
| Fairness non-regression | no monitored gap more than 1 pp above the champion's | none |
| Per-case explanation | challenger returns per-application factors | 3 factors |
| JSON export parity | tree JSON vs trained model max error <= 1e-12 | 9.7e-16 |

The AUC gate was a fixed "uplift >= 0.01" until 2026-12-05. On this dataset the published
AUC ceiling is about 0.78, so a fixed margin rejected real improvements while a lucky split
could pass it; the confidence interval tests the uplift against its own sampling error.

**Threshold re-validation.** A new model's PD scale differs, so its approve band is
re-checked on training OOF predictions: the default rate inside the champion's approve
band (6.38% for GBM at PD < 0.10) is the risk appetite, and each other model gets the
highest approve threshold on a 0.050-0.100 grid that stays within it. LightGBM keeps 0.10;
logistic never meets it and falls back to 0.05.

An absolute fairness ALERT that remains after promotion is listed in
`requires_sign_off`; the deploy workflow refuses to run until the model risk
owner ticks the sign-off box. The result is written to `reports/promotion.json`
and the latest `models/registry.json` entry. Deploy the selected model with
`python -m aws.release deploy --model champion`; switching back is `python -m aws.release rollback`.

## One-click deployment (GitHub Actions)

`ci.yml` runs on every push and pull request: tests -> full pipeline -> AUC gate ->
champion gate, and uploads the reports. `deploy.yml` is started manually
(Actions -> deploy -> Run workflow) by the model owner. It repeats the tests and
pipeline, checks the fairness sign-off, deploys to Learner Lab through the
versioned release tool, and uploads the cloud evidence. Learner Lab credentials
expire with each lab session, so paste the current `AWS_ACCESS_KEY_ID`,
`AWS_SECRET_ACCESS_KEY` and `AWS_SESSION_TOKEN` into the repository secrets
before each run. Never commit them.

## Cloud evidence

After a deployment, run `python -m aws.collect_evidence` in CloudShell (or let
`deploy.yml` run it). It records Athena Query IDs, the Region, S3 layer paths,
release manifests, the live Lambda version, a scored request and the officer
review read back from DynamoDB in `docs/final/evidence/`.

## AWS Learner Lab deployment

Start Lab, update all three temporary AWS credentials (including session token),
and verify your session. Then run from the repository directory:

```bash
aws sts get-caller-identity
bash aws/deploy_learner_lab.sh gbm
cat /tmp/out.json
```

Use `bash aws/deploy_learner_lab.sh lgbm` to deploy LightGBM, `bash aws/deploy_learner_lab.sh gbm` to deploy GBM,
`bash aws/deploy_learner_lab.sh logistic` to switch back to logistic (the default),
or `bash aws/deploy_learner_lab.sh champion` to deploy the model selected by `make promote`.
Both new and existing Lambda functions use versioned releases and the `live` alias (see below).
Preview a model locally with `python src/local_demo.py --model lgbm` (or `gbm`, `logistic`).
Run `make train` first if the model JSON is missing.

The script uses `us-east-1` and the pre-existing `LabRole`. It uploads the current
UCI data/model to S3, recreates the Athena external table with the new schema,
creates the DynamoDB audit table, publishes a checked Lambda release, then scores
`aws/sample_request.json`. AWS responses print directly without a pager.
Recreating the Athena table changes its metadata, not its S3 data.

The Lambda package needs only `lambda_function.py`, `score.py` and `features.py`; inference
uses JSON scaler/coefficients for logistic or numeric decision trees for GBM and LightGBM,
without scikit-learn, LightGBM, numpy or ucimlrepo. The LightGBM JSON is about 5 MB
(658 trees) and one explanation takes about 0.25 s on a full vCPU, so the release tool
configures the function with 1,024 MB (Lambda CPU scales with memory) and a 30 s timeout.
LightGBM export (`src/export_lgbm.py`) supports numerical `<=` splits without
missing-value routing only and is checked against LightGBM on every held-out
application (max error <= 1e-12). Training exports GBM from sklearn's internal
tree representation and checks every held-out prediction against sklearn;
export fails if the maximum absolute error exceeds 1e-12. Categorical trees
are not supported. This exporter follows sklearn's numeric predictor:
https://github.com/scikit-learn/scikit-learn/blob/main/sklearn/ensemble/_hist_gradient_boosting/_predictor.pyx
All 19 feature names from the sample request are required.

**Human-in-the-loop.** The model returns a *recommendation*, never a credit decision.
PD < 0.10 = `RECOMMEND_APPROVE`, PD < 0.35 = `RECOMMEND_STANDARD_REVIEW`, otherwise
`RECOMMEND_ENHANCED_REVIEW`. Every result has `review_status: PENDING_OFFICER_REVIEW`
and `final_decision: null` until a credit officer confirms or overrides it. These
bands are demo settings and have not been calibrated for production credit decisions.
Every successful score, including deployment smoke tests, writes a DynamoDB audit record.

**Per-application explanations.** `top_factors` and `factor_contributions` are local
attributions computed for each application, not a global feature ranking:

- logistic: exact linear SHAP values, `coef * (x - mean) / scale`, in log-odds;
- GBM and LightGBM: exact path-dependent TreeSHAP (Lundberg, Erion & Lee, 2018,
  https://arxiv.org/abs/1802.03888), using the training sample count of every
  tree node (tree JSON format 2). Tests check the result against brute-force
  Shapley values and LightGBM's own `pred_contrib`, and check that contributions
  add up to the model's log-odds.
- LightGBM factors can name derived features, for example `wsum_delay`
  (recency-weighted months of delay) or `util_max` (highest bill / limit in six
  months); `value` is the derived value. Definitions are in `src/features.py`.

Each contribution lists the feature, the applicant's value, the signed log-odds
effect, and whether it increases or decreases risk. A GBM artifact in the older
format 1 still scores but returns no factors rather than inventing them.

**Officer review.** Send the `request_id` returned by scoring back to the same
function. The update is conditional, so a case can be decided only once (HTTP 409
afterwards). `final_decision` is `APPROVE`, `DECLINE` or `REQUEST_MORE_INFO`.

```bash
aws lambda invoke --function-name risk-score --qualifier live --region us-east-1 \
  --cli-binary-format raw-in-base64-out --no-cli-pager /tmp/review.json \
  --payload '{"action":"review","request_id":"<id from scoring>","officer_id":"officer-01","final_decision":"DECLINE","reason":"recent late payments"}'
```

The deployment provides direct Lambda invocation; no HTTP endpoint is configured.

CloudShell can run the same training/deployment commands after installing requirements.
Training there runs in the CloudShell environment; this project does not provision
a SageMaker training job.

## Versioned deployment and rollback

After the first infrastructure deployment above, use these model-only commands.
They do not rerun Athena DDL or upload the datasets:

```bash
# Publish local code + the selected local model, test, then promote live.
python -m aws.release deploy --model champion   # the model chosen by make promote (lgbm)
python -m aws.release deploy --model gbm
python -m aws.release deploy --model logistic

# Read the active release and the release / transition history.
python -m aws.release status
python -m aws.release history

# Return to the release that was live immediately before the current release.
python -m aws.release rollback

# Restore a specific release ID copied from history (also allows roll-forward).
python -m aws.release rollback --release YOUR_RELEASE_ID
```

**Call `risk-score:live` for managed traffic.** Invoking an unqualified function
uses `$LATEST`, which is the staging area and does not follow alias rollbacks:

```bash
aws lambda invoke \
  --function-name risk-score \
  --qualifier live \
  --region us-east-1 \
  --cli-binary-format raw-in-base64-out \
  --payload file://aws/sample_request.json \
  --no-cli-pager /tmp/out.json
cat /tmp/out.json
```

Each deployment creates a unique release ID and stores its model and ZIP under
`releases/risk-score/live/<release-id>/` in the private, versioned S3 bucket.
A manifest records the exact S3 VersionId, model SHA-256, model type/version,
published Lambda version, code hash, smoke-test request, and expected prediction.
Release objects are written with a conditional create to prevent overwrites by
the release tool. The newly packaged Lambda pins the S3 VersionId and verifies the model checksum
before loading it. Published Lambda versions freeze both the code and environment.

Promotion first verifies the artifacts, invokes the numbered Lambda version,
and checks its model identity and prediction. Only then does it change the
`live` alias. It invokes the alias again to verify the switch. If this check or
recording the success event fails, it restores the original alias and tests that
release again. If no previous release exists, automatic restoration is unavailable;
the command reports a recovery error instead of claiming success. Concurrent alias
changes are protected by AWS RevisionId checks, including automatic recovery.
A conflict stops the operation rather than overwriting someone else's promotion.

Rollback selects an existing published version; it does not retrain, rebuild,
or rely on today's local model files. It uses the target release's saved test
request, so an old input schema remains testable. Override it with
`rollback --input path/to/request.json` when needed. Rollback itself is also
checked before and after moving the alias. It sets the version it replaced as
the next rollback target, allowing recovery from an accidental rollback.

On the first managed deployment, an existing `risk-score` is automatically saved
as a **baseline** before the candidate is staged. Its existing code is published
with a copied model at a dedicated release path. If it needs an older request
schema, pass `deploy --baseline-input path/to/old-request.json`. If snapshotting or
its test fails, the candidate is not promoted. The baseline preserves legacy code,
so its response/audit fields may lack the new `release_id` field. Releases predating
this adoption cannot be reconstructed by this tool unless their artifacts still
exist elsewhere.

`history` includes candidate manifests and transition events (`prepared`,
`succeeded`, `rejected`, `reverted`); a manifest alone does not mean it was ever
live. The alias returned by `status` is the active version. A failed candidate can
remain archived for diagnosis. If an AWS request is interrupted or automatic
recovery reports a conflict/failure, inspect `status` and `history` before retrying.

Credentials need access to the existing S3 bucket, Lambda version/alias operations,
and the DynamoDB audit table. This uses the Learner Lab `LabRole`; it creates no
new IAM roles. Global options such as `--region`, `--bucket`, `--function`, and
`--alias` precede the subcommand, for example
`python -m aws.release --region us-east-1 status`.

Rollback restores **scoring code, model and function environment**. It does not
restore S3 datasets, Athena schemas, external IAM policies, or remove audit records.
Published versions and release artifacts must be retained for rollback to work.
AWS-managed runtime patches are outside this tool's version control.

Offline regression checks:

```bash
python -m pytest -q
```

The release tests execute the actual packaged Lambda handler against in-memory
S3/Lambda/DynamoDB APIs, including checksum failures, initial adoption, failed
promotions, recovery, version pinning, rollback/roll-forward, concurrent changes,
and real botocore request-shape validation. They do not deploy to a live AWS account.

AWS references: [Lambda versions](https://docs.aws.amazon.com/lambda/latest/dg/configuration-versions.html),
[Lambda aliases](https://docs.aws.amazon.com/lambda/latest/dg/configuration-aliases.html),
[alias RevisionId](https://docs.aws.amazon.com/lambda/latest/api/API_UpdateAlias.html).

## AWS Athena SQL Query

Open Athena and set where to put these query results. Go to `Query settings > Manage > Browse S3 > Choose the destination S3`.

Query example:
```
SELECT
    COUNT(*) AS total_rows,
    SUM(default_next_month) AS default_count,
    ROUND(AVG(default_next_month) * 100, 2) AS default_rate_pct
FROM fincloud_risk.features;
```

## Historical coursework artifacts

`docs/` contains the original proposal, slides, video, screenshots, and Scrum
records from the synthetic-data MVP. Those historical artifacts and
`reports/mvp_terminal.txt` are not evidence of the new UCI run. `data/generate_data.py`
is retained as a legacy utility and is not part of the current pipeline.
`python -m src.make_figures` regenerates charts for the current UCI outputs.
`python -m src.kpi` writes the final-report KPIs to `reports/kpi.json`, and
`python -m src.make_report_figures` redraws the final architecture and Sprint 4 burndown.

GitHub Projects: https://github.com/users/chinglin-k/projects/2

## Team Roles
| Role | Member | Responsibility |
|---|---|---|
| Product Owner | 高慶霖 (Kao Ching-Lin) | Backlog ordering, stakeholder comms, submission |
| Scrum Master | 凃苙程 | Ceremonies, board hygiene, retro notes |
| Data Engineer | 陳堃益 | Data source, data layers, Athena |
| ML Engineer | 林冠宇 | Training, validation, model registry |
| Cloud / DevOps | 賴政豪 | Lambda, CI, IAM & audit trail |
