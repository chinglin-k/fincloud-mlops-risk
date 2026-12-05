# Demo video source

The final demo video (`../final_demo_2min.mp4`) is built from code, not edited by hand.

| File | Purpose |
|---|---|
| `make_fincloud_narration.py` | The 22 narration lines (Traditional Chinese). Run on a machine that can reach Microsoft Edge TTS (`zh-TW-HsiaoChenNeural`, rate +12%); writes one mp3 per line, `timings.json` with word offsets, and a zip. |
| `lines.json` | Scene order and the English subtitle for each line. |
| `build.py` | Lays out the timeline from the narration (real word timings, or an estimate when no audio exists) and writes `timeline.js`. |
| `film.html` | The ten animated scenes (HTML/SVG). Every element is timed by an anchor word in the narration, e.g. `data-in="S06@GitHub"`, so picture and voice stay aligned. One clock drives all motion; no randomness. |
| `render.js` | Captures `film.html` frame by frame at 30 fps with Playwright and encodes 1080p H.264 with ffmpeg; also writes `timeline.json` and `sfx.json`. Fails if an anchor word is missing. |
| `audio.py` | Mixes narration, sound effects and music. Effects (turn for scene changes, whoosh, pop, tick, key, chime, stamp) and the music are synthesized with numpy (fixed seed). Music plays only in the intro and outro, where there is no narration. |
| `prep_voice.py` | Prepares the narration for the mix: trims trailing silence, evens loudness (about -16 LUFS), limits peaks, speeds up with `atempo` and writes 48 kHz WAV files plus `durations.json`. |
| `diag.js` | Exports still diagrams (light and dark) to `../../final/img/diagrams/` for the slides. |

Narration is processed before the mix by `prep_voice.py`: trailing silence trimmed, loudness to about -16 LUFS, limiter, then `atempo=1.15` (the `--tempo` value tells `build.py` to scale the word timings to match).
To replace only some lines, regenerate them with `--only`, e.g.
`python make_fincloud_narration.py --out fincloud_narration_v4 --only S10 S13`, and merge the new mp3 files and `timings.json` entries into the full set.

Fonts: Noto Sans TC (SIL OFL 1.1) and JetBrains Mono (SIL OFL 1.1); copy the TTF files next to `film.html` before rendering
(`NotoSansTC-Regular.ttf`, `NotoSansTC-Bold.ttf`, `JetBrainsMono-Regular.ttf`, `JetBrainsMono-Bold.ttf`).
If only the Noto Sans CJK collection is available (e.g. the Debian/Ubuntu `fonts-noto-cjk` package), extract the TC face with fontTools.

```bash
cp ../../final/evidence/img/{lambda_versions_lgbm,s3_bucket_layers,athena_recent_queries,dynamodb_reviewed_item_lgbm}.jpg .
python3 prep_voice.py --src narr/mp3 --out narr/voice48 --durations narr/durations.json --tempo 1.15
python3 build.py --out timeline.js --timings narr/timings.json --durations narr/durations.json --tempo 1.15
node render.js . /tmp/silent.mp4 --only-meta          # writes timeline.json, sfx.json
python3 audio.py --timeline timeline.json --sfx sfx.json --voice-dir narr/voice48 --out mix.wav
node render.js . ../final_demo_2min.mp4 mix.wav
```

All numbers on screen come from `docs/final/08_cloud_evidence.md`, `09_kpis.md`, `11_cost.md`, `13_challenger_model.md`,
`reports/metrics.json` and `reports/fairness.json`.
