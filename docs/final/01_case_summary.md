# 1. One-page case summary

**Group 13 · FCU 11501 Financial Cloud Practice · Cathay theme 4: MLOps in Finance (risk model from development to cloud deployment)**

| | |
|---|---|
| **Context** | A bank's credit risk team can build default models, but moving a validated model into production is manual. After go-live there is no per-case explanation that a credit officer can trust, no fairness monitoring, and no checked way to switch or roll back a model. |
| **Challenge** | Use only public or de-identified data. Meet the FSC *AI Guidelines for the Financial Industry* (June 2024): governance, fairness, privacy, robustness, explainability. Keep a human credit officer accountable for every decision. Work inside AWS Learner Lab (LabRole only, no new IAM roles, no SageMaker endpoints). |
| **Solution** | A shareable MLOps template on AWS: UCI 350 credit card default data (CC BY 4.0) in S3 raw/processed/curated layers with tokenized IDs and sensitive attributes kept out of the model; GitHub Actions runs tests → training → drift → fairness → champion/challenger gate; a versioned Lambda release with checked promotion and rollback scores each application, returns a **recommendation with per-case SHAP factors**, and writes a DynamoDB audit record that stays **pending until a credit officer confirms or overrides it**. |
| **Primary user / decision** | Credit risk **model owner**: decides whether to promote, hold or roll back a model version (see [2](02_user_decision_point.md)). |
| **Measured results** | Champion LightGBM AUC **0.7824** on **7,500** held-out applicants (previous GBM champion 0.7773; uplift significant, 95% CI [0.0004, 0.0096]); **1,505 / 1,659 (90.7%)** actual defaulters routed to officer review; per-case explanations differ from the global top-3 for **465 / 500 (93.0%)** sampled applicants; **49 / 49** automated tests pass (see [9](09_kpis.md), [13](13_challenger_model.md)). |
| **Cost** | About **US$24.81 / month** for 1 million LightGBM scores plus officer reviews (AWS Pricing Calculator, us-east-1, with the Lambda duration measured in Learner Lab; GBM design: US$9.97); actual Learner Lab spend for the whole project **US$8.3** (see [11](11_cost.md)). |

![Final architecture](img/architecture_final.png)

Repository: https://github.com/chinglin-k/fincloud-mlops-risk ·
Team: PO 高慶霖 · SM 凃苙程 · Data 陳堃益 · ML 林冠宇 · Cloud/DevOps 賴政豪
