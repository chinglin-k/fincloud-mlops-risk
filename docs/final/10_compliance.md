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
| 4 Robustness and security | 35 automated tests, AUC gates, checksum-verified models, smoke test before alias switch, automatic restore, rollback |
| 5 Transparency and explainability | Exact per-case SHAP factors with direction in every response and audit record |
| 6 Sustainable development | Serverless pay-per-use (Lambda, DynamoDB on-demand, Athena); no idle servers |

## Known gaps

- Age-band approval-recommendation gap is 11.0 pp (> 5 pp). It is flagged for sign-off, not solved. Next step: check whether the gap is explained by default-rate differences and review the approve band with the credit team.
- Recommendation bands (0.10 / 0.35) are demo values, not calibrated credit policy.
- CloudTrail data events, KMS keys and VPC endpoints are design-only in Learner Lab.

Sources: UCI 350 https://doi.org/10.24432/C55S3H ·
FSC AI guideline summary (Lee and Li, 2024-07-04) https://www.leeandli.com/TW/NewslettersDetail/7287.htm ·
AWS Taipei Region https://aws.amazon.com/blogs/aws/now-open-aws-asia-pacific-taipei-region/
