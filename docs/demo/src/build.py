"""Lay out the FinCloud demo timeline from the narration.

Every on-screen element is timed by an anchor word in the narration (see film.html,
data-in="S06@GitHub"), so picture and voice stay aligned.

    python3 build.py --out timeline.js                         # estimated timings
    python3 build.py --out timeline.js --timings real/timings.json --durations real/durations.json
"""
import argparse, json, pathlib, re

HERE = pathlib.Path(__file__).resolve().parent
INTRO, LINE_GAP, SCENE_GAP, OUTRO = 1.6, 0.15, 0.4, 2.0
EST_RATE = 5.0  # syllables per second before real audio exists

def load_lines():
    src = (HERE / "make_fincloud_narration.py").read_text(encoding="utf-8")
    ns = {}; exec(src[src.index("LINES = ["):src.index("async def")], ns)
    return dict(ns["LINES"])

def est_words(text):
    # one pseudo-word per CJK char / latin token, evenly spaced
    toks = re.findall(r"[A-Za-z0-9.%$]+|[^\sA-Za-z0-9.%$]", text)
    t, out = 0.0, []
    for tok in toks:
        if re.match(r"[，。：；、]", tok): t += 0.25; continue
        d = (0.18 + 0.09 * len(tok)) if re.match(r"[A-Za-z0-9]", tok) else 1 / EST_RATE
        out.append({"text": tok, "start": round(t, 3)}); t += d
    return out, t + 0.2

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True); ap.add_argument("--timings"); ap.add_argument("--durations")
    ap.add_argument("--tempo", type=float, default=1.0, help="speed-up already applied to the audio")
    a = ap.parse_args()
    zh = load_lines(); meta = json.loads((HERE / "lines.json").read_text(encoding="utf-8"))
    real = {}
    if a.timings:
        for ln in json.loads(pathlib.Path(a.timings).read_text(encoding="utf-8"))["lines"]:
            real[ln["id"]] = ln
    durs = json.loads(pathlib.Path(a.durations).read_text()) if a.durations else {}
    t = INTRO; lines = []; scenes = {}
    for si, (sid, ids) in enumerate(meta["scenes"]):
        s0 = 0.0 if si == 0 else t - 0.3
        for lid in ids:
            if lid in real:
                words = [{"text": w["text"], "start": round(w["start"] / a.tempo, 3)} for w in real[lid]["words"]]
                dur = durs[lid]
            else:
                words, dur = est_words(zh[lid])
            lines.append({"id": lid, "start": round(t, 3), "end": round(t + dur, 3), "zh": zh[lid],
                          "en": meta["en"][lid], "words": [dict(w, start=round(t + w["start"], 3)) for w in words]})
            t += dur + LINE_GAP
        t += SCENE_GAP - LINE_GAP
        scenes[sid] = [round(s0, 3), round(t - 0.3, 3)]
    total = round(lines[-1]["end"] + OUTRO, 3)
    scenes[meta["scenes"][-1][0]][1] = total
    tl = {"scenes": scenes, "lines": lines, "total": total}
    pathlib.Path(a.out).write_text("window.TL=" + json.dumps(tl, ensure_ascii=False) + ";\n", encoding="utf-8")
    print("total", total, "s;", "real" if real else "estimated", "timings")

if __name__ == "__main__":
    main()
