# 1. One-page case summary

**Group 13 · FCU 11501 Financial Cloud Practice · Cathay theme 4: MLOps in Finance (risk model from development to cloud deployment)**

| | |
|---|---|
| **Context** | A bank's credit risk team can build default models, but moving a validated model into production is manual. After go-live there is no per-case explanation that a credit officer can trust, no fairness monitoring, and no checked way to switch or roll back a model. |
| **Challenge** | Use only public or de-identified data. Meet the FSC *AI Guidelines for the Financial Industry* (June 2024): governance, fairness, privacy, robustness, explainability. Keep a human credit officer accountable for every decision. Work inside AWS Learner Lab (LabRole only, no new IAM roles, no SageMaker endpoints). |
| **Solution** | A shareable MLOps template on AWS: UCI 350 credit card default data (CC BY 4.0) in S3 raw/processed/curated layers with tokenized IDs and sensitive attributes kept out of the model; GitHub Actions runs tests → training → drift → fairness → champion/challenger gate; a versioned Lambda release with checked promotion and rollback scores each application, returns a **recommendation with per-case SHAP factors**, and writes a DynamoDB audit record that stays **pending until a credit officer confirms or overrides it**. |
| **Primary user / decision** | Credit risk **model owner**: decides whether to promote, hold or roll back a model version (see [2](02_user_decision_point.md)). |
| **Measured results** | Champion GBM AUC **0.7773** on **7,500** held-out applicants; **1,532 / 1,659 (92.3%)** actual defaulters routed to officer review; per-case explanations differ from the global ranking for **5,684 / 7,500 (75.8%)** applicants; **35 / 35** automated tests pass (see [9](09_kpis.md)). |
| **Cost** | AWS Pricing Calculator **US$9.97 / month** for 1 million scores plus officer reviews (us-east-1, re-run 2026-12-05), well inside the Learner Lab budget (see [11](11_cost.md)). |

![Final architecture](img/architecture_final.png)

Repository: https://github.com/chinglin-k/fincloud-mlops-risk ·
Team: PO 高慶霖 · SM 凃苙程 · Data 陳堃益 · ML 林冠宇 · Cloud/DevOps 賴政豪
