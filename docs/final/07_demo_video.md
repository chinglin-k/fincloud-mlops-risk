# 7. Demo video (≤ 2 minutes)

**Status: done (version 2, narrated and animated, 1 min 58 s).** Rebuilt on 2026-12-05 from code:
animated architecture, data flow and deployment path; numbers and charts count up on screen;
Traditional Chinese narration with Traditional Chinese and English subtitles; sound effects and music.
All figures come from the final Learner Lab run (`evidence/`) and `reports/`.

- Final video link (plays in the browser): **[Watch the 118 s demo](https://cdn.jsdelivr.net/gh/chinglin-k/fincloud-mlops-risk@de00b467a180b3ef54fd51f2dd6abb9afac4a274/docs/demo/final_demo_2min.mp4)** (1920×1080, 30 fps)
- Same file in the repository: [docs/demo/final_demo_2min.mp4](../demo/final_demo_2min.mp4) (GitHub shows a "View raw" download for video files)
- How it is built: [docs/demo/src/README.md](../demo/src/README.md)
- Version 1 (captions only, 115 s): [watch](https://cdn.jsdelivr.net/gh/chinglin-k/fincloud-mlops-risk@d10b71ec2205703190c5cdf6c51b19d8c50a609d/docs/demo/final_demo_2min.mp4)
- Midterm MVP video (73 s, synthetic data, historical only): [docs/demo/11501_FinCloud_13_MLOps_Demo.mp4](../demo/11501_FinCloud_13_MLOps_Demo.mp4)

## How it is made

| Part | Tool | Notes |
|---|---|---|
| Narration | Microsoft Edge TTS, voice `zh-TW-HsiaoChenNeural`, rate +12%, then 1.1× | 21 lines, generated on a team member's computer (`make_fincloud_narration.py`); loudness evened to −16 LUFS |
| Animation | HTML/SVG scenes captured frame by frame (Playwright) and encoded with ffmpeg | Each element appears when the narration reaches its anchor word, using the word timings from TTS |
| Subtitles | Burned in: Traditional Chinese line + English line | Taken from the script text and the real line lengths, not speech recognition |
| Sound | Whoosh, pop, tick, key, chime and stamp effects synthesized with numpy; short synthesized music in the intro and outro only | No third-party audio |

## Storyboard (118 s, as built)

| Scene | What is shown | Source |
|---|---|---|
| Title | Project, course, team | — |
| 01 Midterm fixes | F1 AUTO_APPROVE → recommendation + officer; F2 per-case TreeSHAP factors; F3 drift detection as a validation check | [4](04_feedback_fix_evidence.md) |
| 02 Architecture and data flow | GitHub (repo → CI → manual deploy) and AWS (S3 releases → Lambda `live` → DynamoDB; loan application in, officer decision; S3 data layers → Athena), with packets moving along each path | [5](05_architecture.md) |
| 03 Deployment path | PR → 35 tests → retrain → drift → fairness → 5 gates → owner approval → move `live`; gate log; first full deploy 46 s | [9](09_kpis.md) |
| 04 Champion / challenger | AUC 0.7773 vs 0.7142, KS 0.4241 vs 0.3760; `live` moves v1 → v2 → v1 within 9 s | [8](08_cloud_evidence.md) |
| 05 Fairness | Age-band gap 11.0 / 11.2 pp vs 5 pp threshold, sex 1.7 pp; demo-only sign-off | `reports/fairness.json`, [10](10_compliance.md) |
| 06 Officer review | PD 0.7848 → PENDING_OFFICER_REVIEW → DECLINE → REVIEWED; DynamoDB item | [8](08_cloud_evidence.md) |
| 07 KPIs and cost | Six KPIs with denominators; US$9.97 / month estimate; actual lab spend US$7.8 | [9](09_kpis.md), [11](11_cost.md) |
| Close | Reusable template chain | [TEMPLATE](TEMPLATE.md) |
