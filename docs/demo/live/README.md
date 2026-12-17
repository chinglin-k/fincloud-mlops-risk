# Live run recording

[`docs/demo/live_run.mp4`](../live_run.mp4) (113.8 s, 1920×1080, 30 fps, no audio) is a screen recording of a
real terminal session on a fresh cloud container, recorded on 2026-12-17 from `main` at `78ac40a`.
It complements the narrated, animated video ([final_demo_2min.mp4](../final_demo_2min.mp4)): that one explains the
system, this one shows the commands actually running.

| Section | Command | Result in the recording |
|---|---|---|
| Tests | `python -m pytest -q` | 49 passed |
| Clean | `make -s clean` | 30,000 rows, 0 duplicates, 0 missing values, default rate 0.2212 |
| Train | `make -s train`, then the AUC / KS / F1 table from `reports/metrics.json` | logistic 0.7142, GBM 0.7773, LightGBM 0.7824 |
| Drift | `make -s drift` | `retrain: false`, every feature `OK` |
| Fairness | `make -s fairness` | age-band approve-rate alert for GBM and LightGBM |
| Gates | `make -s promote`, then each gate from `reports/promotion.json` | GBM challenger not promoted; LightGBM stays champion |
| Score + review | `python src/local_demo.py --model lgbm --officer-decision DECLINE ...` | PD 0.7395, `RECOMMEND_ENHANCED_REVIEW`, TreeSHAP factors, officer `DECLINE` |
| Cloud | lines from `docs/final/evidence/cloud_evidence_20261205T141117Z.md`, then five screenshots | Lambda `live` on version 3 returned the same PD 0.7395 on 2026-12-05 |

What is and is not live:

- Every terminal command really runs; the output is not edited. Waits longer than 3 s (tests 26 s, training 38 s,
  promotion bootstrap 8 s) are played in 2.5 s and labelled on screen with their real duration.
- The cloud part is the **recorded** 2026-12-05 Learner Lab run (the lab session has ended), labelled with its date.
  The S3 and Athena screenshots are from the 2026-12-04 run.
- UCI 350 was read from a local copy of the original CSV in `data/raw/` because the container could not reach the
  UCI download host; `data/fetch_data.py` then uses it as its cache.

## Rebuild

```bash
python -m pip install -r requirements.txt asciinema pyte pillow   # plus ffmpeg and fonts-noto-cjk
asciinema rec --cols 140 --rows 46 -c "bash docs/demo/live/record.sh" /tmp/live.cast   # writes /tmp/live_marks.txt
python docs/demo/live/render.py /tmp/live.cast /tmp/live_marks.txt docs/demo/live_run.mp4
```

- `record.sh` types and runs each command at a readable pace and writes a section mark before each step.
- `render.py` replays the recording with `pyte`, draws captions from `captions.json` (Traditional Chinese + English)
  and the step bar, and encodes with ffmpeg.
- `live.cast` and `live_marks.txt` are the recording used for the published video.
- Recording regenerates tracked files in `models/` and `reports/` with new timestamps; do not commit those.
