# Final report (W14): checklist index

Status legend: ✓ done and verified · △ draft / waiting for team input · ✗ not started.
Last verified 2026-12-05 (Taiwan time) on `main`.

| # | Item | Document | Status |
|---|---|---|---|
| 1 | One-page case summary (context / challenge / solution) | [01_case_summary.md](01_case_summary.md) | ✓ |
| 2 | One primary user and decision point | [02_user_decision_point.md](02_user_decision_point.md) | ✓ |
| 3 | Quantified pain points | [03_pain_points.md](03_pain_points.md) | ✓ |
| 4 | Midterm feedback → fix → evidence | [04_feedback_fix_evidence.md](04_feedback_fix_evidence.md) | ✓ |
| 5 | Final architecture (Region, data flow, governance layer) | [05_architecture.md](05_architecture.md) | ✓ |
| 6 | `main` demo runs end to end | [06_demo_runbook.md](06_demo_runbook.md) | ✓ offline · ✓ cloud (2026-12-05) |
| 7 | Demo video ≤ 2 min (clickable link) | [07_demo_video.md](07_demo_video.md) | ✓ 119.7 s narrated, animated video, version 5 with the LightGBM cloud run (2026-12-05); plus a 134.5 s narrated live run recording (2026-12-17) |
| 8 | Cloud evidence: Query ID, Region, S3 paths, screenshots | [08_cloud_evidence.md](08_cloud_evidence.md) | ✓ LightGBM run 2026-12-05 (Lambda v3) · GBM run kept |
| 9 | ≥ 2 KPIs with measured results and denominators | [09_kpis.md](09_kpis.md) | ✓ |
| 10 | Compliance: data authorization, personal data, AI guidelines, human review | [10_compliance.md](10_compliance.md) | ✓ |
| 11 | Pricing Calculator monthly cost (USD) vs Learner Lab limits | [11_cost.md](11_cost.md) | ✓ LightGBM measured US$24.81 / month in the Pricing Calculator (GBM design US$9.97) |
| 12 | Well-Architected six pillars + burndown | [12_well_architected.md](12_well_architected.md) | ✓ (burndown updates daily) |
| 13 | Challenger model: LightGBM promoted to champion (2026-12-05) | [13_challenger_model.md](13_challenger_model.md) | ✓ offline · ✓ deployed to Learner Lab (Lambda v3) |

Midterm mandatory fixes: F1 recommendation + officer review ✓, F2 per-case explanation ✓,
F3 drift detection as validation, not performance ✓ (see item 4).

Sprint 3 DoD: core flow operable ✓ · public, de-identified data ✓ · README run steps ✓ ·
no secrets in repo ✓ · at least one KPI measured ✓.

Shareable template: [TEMPLATE.md](TEMPLATE.md).
