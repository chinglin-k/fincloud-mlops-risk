# 7. Demo video (≤ 2 minutes)

**Status: done (version 4, narrated and animated, 1 min 59 s).** Updated on 2026-12-05 for the LightGBM champion
([13](13_challenger_model.md)): eight narration lines were regenerated (tests, gates, champion/challenger, rollback,
fairness, KPIs, cost) and the matching scenes now show the new numbers. The rest is unchanged from version 3:
animated architecture, data flow and deployment path; each kind of number has its own motion
(ring gauges for rates, a gauge needle for PD, a stopwatch, a dot plot for fairness gaps, a test grid, a stacked cost bar);
Traditional Chinese narration with Traditional Chinese and English subtitles; sound effects and music.
Model figures come from `reports/` (LightGBM run); cloud figures come from the final Learner Lab run (`evidence/`),
which still served the GBM model, and the scenes label them "GBM" where that matters.

- Final video link (plays in the browser): **[Watch the 119 s demo](https://cdn.jsdelivr.net/gh/chinglin-k/fincloud-mlops-risk@fd71417db4680901ea3002678171ade32adf6731/docs/demo/final_demo_2min.mp4)** (1920×1080, 30 fps)
- Same file in the repository: [docs/demo/final_demo_2min.mp4](../demo/final_demo_2min.mp4) (GitHub shows a "View raw" download for video files)
- How it is built: [docs/demo/src/README.md](../demo/src/README.md)
- Version 3 (GBM champion, 119 s): [watch](https://cdn.jsdelivr.net/gh/chinglin-k/fincloud-mlops-risk@714c48a76c7ffd7b267beec9cae1df9eefbe277a/docs/demo/final_demo_2min.mp4)
- Version 2 (118 s, no evidence scene): [watch](https://cdn.jsdelivr.net/gh/chinglin-k/fincloud-mlops-risk@de00b467a180b3ef54fd51f2dd6abb9afac4a274/docs/demo/final_demo_2min.mp4)
- Version 1 (captions only, 115 s): [watch](https://cdn.jsdelivr.net/gh/chinglin-k/fincloud-mlops-risk@d10b71ec2205703190c5cdf6c51b19d8c50a609d/docs/demo/final_demo_2min.mp4)
- Midterm MVP video (73 s, synthetic data, historical only): [docs/demo/11501_FinCloud_13_MLOps_Demo.mp4](../demo/11501_FinCloud_13_MLOps_Demo.mp4)

## How it is made

| Part | Tool | Notes |
|---|---|---|
| Narration | Microsoft Edge TTS, voice `zh-TW-HsiaoChenNeural`, rate +12%, then 1.15× | 22 lines, generated on a team member's computer (`make_fincloud_narration.py`; version 4 regenerated 8 lines with `--only`); loudness evened to −16 LUFS (`prep_voice.py`) |
| Animation | HTML/SVG scenes captured frame by frame (Playwright) and encoded with ffmpeg | Each element appears when the narration reaches its anchor word, using the word timings from TTS |
| Subtitles | Burned in: Traditional Chinese line + English line | Taken from the script text and the real line lengths, not speech recognition |
| Sound | A page-turn swipe at every scene change; whoosh, pop, tick, key, chime and stamp effects synthesized with numpy; short synthesized music in the intro and outro only | No third-party audio |

## Storyboard (119 s, as built)

| Scene | What is shown | Source |
|---|---|---|
| Title | Project, course, team | — |
| 01 Midterm fixes | F1 AUTO_APPROVE → recommendation + officer; F2 per-case TreeSHAP factors; F3 drift detection as a validation check | [4](04_feedback_fix_evidence.md) |
| 02 Architecture and data flow | GitHub (repo → CI → manual deploy) and AWS (S3 releases → Lambda `live` → DynamoDB; loan application in, officer decision; S3 data layers → Athena), with packets moving along each path | [5](05_architecture.md) |
| 03 Deployment path | PR → 49 tests → retrain 3 models → drift → fairness → 6 gates → owner approval → move `live`; gate log (AUC +0.0050, bootstrap 95% CI [0.0004, 0.0096]; KS; approve band 6.75% vs 6.45%; fairness; per-case factors; JSON parity); first full deploy 46 s on a stopwatch | [9](09_kpis.md), [13](13_challenger_model.md) |
| 04 Champion / challenger | LightGBM (challenger → new champion) vs GBM: AUC 0.7824 vs 0.7773, KS 0.4306 vs 0.4241, uplift statistically significant; cloud run from the GBM period: `live` moves v1 → v2 → v1 within 9 s on a 16:25:10–16:25:19 timeline | [13](13_challenger_model.md), [8](08_cloud_evidence.md) |
| 05 Fairness | Dot plot: age-band gap 9.9 pp (LightGBM) and 11.0 pp (GBM) vs the 5 pp threshold, sex 1.1 pp; LightGBM sign-off shown as pending in the video (the model owner signed off afterwards, see [10](10_compliance.md)) | `reports/fairness.json`, [10](10_compliance.md) |
| 06 Officer review | PD 0.7848 on a gauge (GBM v1 in the cloud run) → PENDING_OFFICER_REVIEW → DECLINE → REVIEWED; DynamoDB item | [8](08_cloud_evidence.md) |
| 07 Cloud evidence | Lambda versions, S3 layers and Athena screenshots; 30,000 rows, 6,636 defaults (22.12%); both Athena Query IDs | [8](08_cloud_evidence.md) |
| 08 KPIs and cost | Six KPIs with denominators: AUC 0.7824, defaulters routed to review 90.7% (1,505 / 1,659), misses in the approve band 6.8% (154 / 2,281), 49-cell test grid; stacked monthly cost bar to about US$19.14 (first estimate; the measured figure is US$24.81, see [11](11_cost.md)) (Lambda at 1,024 MB for LightGBM); actual lab spend US$7.8 | [9](09_kpis.md), [11](11_cost.md) |
| Close | Reusable template chain | [TEMPLATE](TEMPLATE.md) |
