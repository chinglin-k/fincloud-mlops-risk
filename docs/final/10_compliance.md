# 10. Compliance check

| Area | Requirement | How this project meets it | Evidence |
|---|---|---|---|
| **Data source authorization** | Data must be used under a licence that permits it | UCI 350 *Default of Credit Card Clients* (Yeh, 2009), **CC BY 4.0**: reuse allowed with attribution. Attribution and DOI in README. No bank or customer data is used. | README "Dataset and schema"; `data/raw/uci_metadata.json` (downloaded) |
| **Personal data** | Taiwan Personal Data Protection Act: minimise and protect personal data | Source has no names or contact data. The record ID is replaced with a salted SHA-256 token (`TOKEN_SALT`). Sex, education, marriage and age are stored apart and never used as model inputs; they are used only to measure fairness. Data files are git-ignored. S3 is encrypted, versioned and blocks public access. | `src/clean.py`, `.gitignore`, `aws/deploy_learner_lab.sh` |
| **AI guidelines** | FSC *AI Guidelines for the Financial Industry* (金融業運用人工智慧(AI)指引, 2024-06-20), six chapters | See mapping below | below |
| **Human review** | A person stays accountable for credit decisions | Model output is a recommendation only. Every audit record starts `PENDING_OFFICER_REVIEW`; the officer's decision, ID, reason and whether it confirmed or overrode the recommendation are stored once. Deployment of a model with fairness alerts needs the model owner's sign-off. | `src/lambda_function.py`, `.github/workflows/deploy.yml`, tests |
| **Cloud outsourcing** | Financial institutions' outsourcing rules for cloud services: data location, audit rights, exit plan | Learner Lab must use us-east-1. Production design: Taipei region `ap-east-2`, audit rights in contract, exit plan = model JSON + plain-Python scorer that runs without AWS-specific ML services. | [5](05_architecture.md), `src/score.py` |
| **Secrets** | No credentials in the repository | Learner Lab credentials only in CloudShell session or GitHub secrets; `.env` and `*.pem` ignored | `.gitignore`, `deploy.yml` |

## FSC AI guideline mapping

| Chapter | What we implemented |
|---|---|
| 1 Governance and accountability | Model registry, promotion gate with recorded reasons, named model owner decision, immutable release manifests, audit trail |
| 2 Fairness and human-centred values | Fairness report by sex and age band for both models, non-regression gate, sign-off on alerts, officer makes the final decision |
| 3 Privacy and customer rights | Public licensed data, tokenized IDs, sensitive attributes excluded from inputs, encrypted private bucket |
| 4 Robustness and security | 49 automated tests, AUC gates, checksum-verified models, smoke test before alias switch, automatic restore, rollback |
| 5 Transparency and explainability | Exact per-case SHAP factors with direction in every response and audit record |
| 6 Sustainable development | Serverless pay-per-use (Lambda, DynamoDB on-demand, Athena); no idle servers |

## Known gaps

- Age-band approval-recommendation gap is 9.9 pp for the LightGBM champion (GBM 11.0 pp), still > 5 pp. The model owner signed off on the LightGBM ALERT on 2026-12-05 (see below).
- Recommendation bands (0.10 / 0.35) are demo values, not calibrated credit policy. Since 2026-12-05 each new model's approve band is re-validated against the champion's approve-band default rate on training OOF predictions ([13](13_challenger_model.md)).
- CloudTrail data events, KMS keys and VPC endpoints are design-only in Learner Lab.

## Fairness sign-off (issue #18)

**Decision (2026-12-05, product owner on behalf of the model owner):** accept the
age-band ALERT for the Learner Lab demo deployment of the GBM champion. Not accepted
for any production use without recalibration.

Held-out test set, GBM champion (`reports/fairness.json`):

| Age band | n | Defaulters | Default rate | Approve recommendation | Default capture |
|---|---|---|---|---|---|
| <30 | 2,380 | 539 | 22.6% | 21.1% | 94.6% |
| 30-39 | 2,769 | 557 | 20.1% | 31.3% | 91.2% |
| 40-49 | 1,641 | 384 | 23.4% | 27.7% | 90.1% |
| 50+ | 710 | 179 | 25.2% | 20.3% | 93.9% |

Reasoning:

1. Approval-recommendation rates follow observed default rates: the band with the
   lowest default rate (30-39) has the highest approval rate, and the band with the
   highest default rate (50+) has the lowest. Age is not a model input.
2. The equal-opportunity measure (default capture) is within the threshold: 4.5 pp gap,
   and every band routes at least 90.1% of actual defaulters to officer review.
3. No applicant is declined by the model; a credit officer decides every case.
4. The challenger does not regress fairness against the previous champion
   (logistic gap 11.2 pp).

Conditions: keep the ALERT visible in every promotion report; re-check after any
threshold change; before production, test whether the gap remains after controlling
for repayment history, and agree calibrated recommendation bands with credit policy.

## LightGBM champion (2026-12-05): signed off

**Decision (2026-12-05, model owner):** accept the age-band ALERT for the Learner Lab
demo deployment of the LightGBM champion, on the same terms and conditions as the GBM
sign-off above. Not accepted for any production use without recalibration.

The promotion gate found no fairness regression against GBM, but the absolute age-band
ALERT remains, so `reports/promotion.json` still lists it under `requires_sign_off`:
whoever runs `deploy.yml` must tick the sign-off box, which this decision authorises.

Held-out test set, LightGBM champion (`reports/fairness.json`):

| Age band | n | Defaulters | Approve recommendation | Default capture |
|---|---|---|---|---|
| <30 | 2,380 | 539 | 27.8% | 91.1% |
| 30-39 | 2,769 | 557 | 34.0% | 90.7% |
| 40-49 | 1,641 | 384 | 30.9% | 89.3% |
| 50+ | 710 | 179 | 24.1% | 92.7% |

Approval gap 9.9 pp (GBM 11.0 pp); default-capture gap 3.4 pp (GBM 4.5 pp); sex
approval gap 1.1 pp. The same reasoning as for GBM applies (rates follow observed
default rates, age is not an input, officers decide every case), but the 40-49 band now
routes 89.3% of its defaulters to review, just under the 90% level seen before. Added
condition: watch the 40-49 band's default capture in the first cloud run.

**Condition check (2026-12-05 cloud run):** the CloudShell retrain that was deployed as
Lambda version 3 reproduces 89.3% (343 of 384 defaulters) for the 40-49 band and the same
9.9 pp approval gap, so nothing moved between sign-off and deployment
([8](08_cloud_evidence.md)). Keep watching it on real outcomes; this check only shows the
deployed model is the one that was signed off.

Sources: UCI 350 https://doi.org/10.24432/C55S3H ·
FSC AI guideline summary (Lee and Li, 2024-07-04) https://www.leeandli.com/TW/NewslettersDetail/7287.htm ·
AWS Taipei Region https://aws.amazon.com/blogs/aws/now-open-aws-asia-pacific-taipei-region/
