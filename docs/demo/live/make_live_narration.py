"""Generate the live-run narration with Microsoft Edge TTS (zh-TW HsiaoChen).

The text of each section is the Traditional Chinese captions in captions.json joined together,
so the voice and the subtitles always say the same thing.
Run on a computer that can reach the Edge speech service (pip install edge-tts):
    python make_live_narration.py --out live_narration
Writes one mp3 per section (intro.mp3, tests.mp3, ...) and a zip of the folder.
"""
import argparse, asyncio, json, pathlib, shutil

VOICE = "zh-TW-HsiaoChenNeural"
RATE = "+8%"
HERE = pathlib.Path(__file__).resolve().parent
SECTIONS = ["intro", "commit", "tests", "train", "drift", "fairness", "promote", "score", "cloud", "slides_voice", "end"]


def texts():
    cap = json.loads((HERE / "captions.json").read_text(encoding="utf-8"))
    return {s: "".join(zh for zh, _ in cap[s]) for s in SECTIONS}


async def main(out):
    import edge_tts
    out.mkdir(parents=True, exist_ok=True)
    for sid, text in texts().items():
        for attempt in range(4):
            try:
                await edge_tts.Communicate(text, VOICE, rate=RATE).save(str(out / f"{sid}.mp3"))
                break
            except Exception as e:  # network hiccup: retry
                print(sid, "retry", attempt, e)
                await asyncio.sleep(2 + attempt * 2)
        else:
            raise SystemExit(f"failed: {sid}")
        print(sid, "ok")
    shutil.make_archive(str(out), "zip", out)
    print("wrote", str(out) + ".zip")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="live_narration")
    asyncio.run(main(pathlib.Path(ap.parse_args().out)))
