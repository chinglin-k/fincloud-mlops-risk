# Financial MLOps: UCI Credit Card Default Risk

FCU 11501 Financial Cloud Practice · Group 13

Train locally, publish the model to S3, score with AWS Lambda, and record each
score in DynamoDB. The current dataset is **UCI 350: Default of Credit Card Clients**.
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
- Model inputs: 19 numeric features, listed below.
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

`make all` runs `data -> clean -> train -> drift`. Individual stages are also
available as `make data`, `make clean`, `make train`, and `make drift`.

- Layers: `data/raw/uci_credit_card.csv` -> `data/processed/applications.csv`
  -> `data/curated/features.csv`.
- Stratified random split: 22,500 training / 7,500 test records, seed 42.
- Logistic regression: StandardScaler fitted **only on training data**; no log
  transform because bill balances can be negative.
- HistGradientBoostingClassifier: depth 4, learning rate 0.05, 300 iterations.
- Logistic remains the deployed champion for compatibility and explainability;
  GBM is the challenger, even when its measured AUC is higher.
- Reports: `reports/data_quality.json`, `metrics.json`, `drift.json`.
- Models: `models/logistic_model.json`, `models/gbm_model.json`, `models/gbm.pkl`, `models/registry.json`.
  CSV datasets and pickle models are excluded from Git.
- CI runs tests and training and requires logistic AUC >= 0.70.

Verified UCI run: logistic **AUC 0.7142 / KS 0.3760**, GBM **AUC 0.7773 / KS 0.4241**.
Dependencies use minimum versions, so results may vary with library versions.

The drift stage compares seeded random reference/comparison subsets of this
historical dataset. It is a pipeline check, **not a temporal or live drift study**.
No automatic retraining is triggered. An ALERT sets the report's `retrain` flag.

## AWS Learner Lab deployment

Start Lab, update all three temporary AWS credentials (including session token),
and verify your session. Then run from the repository directory:

```bash
aws sts get-caller-identity
bash aws/deploy_learner_lab.sh gbm
cat /tmp/out.json
```

Use `bash aws/deploy_learner_lab.sh gbm` to deploy GBM, or
`bash aws/deploy_learner_lab.sh logistic` to switch back to logistic (the default).
Both new and existing Lambda functions receive the selected `MODEL_KEY`.
Preview GBM locally with `python src/local_demo.py --model gbm`.
Run `make train` first if `models/gbm_model.json` is missing.

The script uses `us-east-1` and the pre-existing `LabRole`. It uploads the current
UCI data/model to S3, recreates the Athena external table with the new schema,
creates the DynamoDB audit table, deploys/updates Lambda, then scores
`aws/sample_request.json`. AWS responses print directly without a pager.
Recreating the Athena table changes its metadata, not its S3 data.

The Lambda package needs only `lambda_function.py` and `score.py`; inference
uses JSON scaler/coefficients for logistic or numeric decision trees for GBM,
without scikit-learn or ucimlrepo. Training exports GBM from sklearn's internal
tree representation and checks every held-out prediction against sklearn;
export fails if the maximum absolute error exceeds 1e-12. Categorical trees
are not supported. This exporter follows sklearn's numeric predictor:
https://github.com/scikit-learn/scikit-learn/blob/main/sklearn/ensemble/_hist_gradient_boosting/_predictor.pyx
All 19 feature names from the sample request are required. `top_factors` are the
three largest absolute standardized coefficient contributions for logistic.
GBM returns an empty `top_factors` list because individual feature attribution
is not implemented; its result includes `model_type: "gbm"`.
Demo decision thresholds remain PD < 0.10 = AUTO_APPROVE, PD < 0.35 = MANUAL_REVIEW,
otherwise MANUAL_REVIEW_HIGH_RISK; these thresholds have not been calibrated
for production credit decisions. Every successful score writes a DynamoDB audit record.
The deployment provides direct Lambda invocation; no HTTP endpoint is configured.

CloudShell can run the same training/deployment commands after installing requirements.
Training there runs in the CloudShell environment; this project does not provision
a SageMaker training job.

## AWS Athena SQL Query

Open Athena and set where to put these query results. Go to `Query settings > Manage > Browsw S3 > Choose the destination S3`.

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

GitHub Projects: https://github.com/users/chinglin-k/projects/2

## Team Roles
| Role | Member | Responsibility |
|---|---|---|
| Product Owner | 高慶霖 (Kao Ching-Lin) | Backlog ordering, stakeholder comms, submission |
| Scrum Master | 凃苙程 | Ceremonies, board hygiene, retro notes |
| Data Engineer | 陳堃益 | Synthetic data, data layers, Athena |
| ML Engineer | 林冠宇 | Training, validation, model registry |
| Cloud / DevOps | 賴政豪 | Lambda, CI, IAM & audit trail |
