"""Prepare narration mp3s for the mix: trim trailing silence, even loudness, speed up.

    python3 prep_voice.py --src narr/mp3 --out narr/voice48 --durations narr/durations.json --tempo 1.15
Leading silence is kept so the TTS word timings stay valid. Each line is
normalised to about -16 LUFS, limited, sped up with atempo and written as
48 kHz mono WAV; durations.json lists the processed length of every line.
"""
import argparse, json, pathlib, subprocess, wave

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True, help="folder with S01.mp3 ...")
    ap.add_argument("--out", required=True); ap.add_argument("--durations", required=True)
    ap.add_argument("--tempo", type=float, default=1.15)
    a = ap.parse_args()
    out = pathlib.Path(a.out); out.mkdir(parents=True, exist_ok=True)
    trim = "areverse,silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.05,areverse"
    chain = f"{trim},loudnorm=I=-16:TP=-1.5:LRA=11,alimiter=limit=0.89,atempo={a.tempo}"
    durations = {}
    for mp3 in sorted(pathlib.Path(a.src).glob("S*.mp3")):
        wav = out / (mp3.stem + ".wav")
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(mp3), "-af", chain,
                        "-ar", "48000", "-ac", "1", "-c:a", "pcm_s16le", str(wav)], check=True)
        with wave.open(str(wav)) as w:
            durations[mp3.stem] = round(w.getnframes() / w.getframerate(), 3)
    pathlib.Path(a.durations).write_text(json.dumps(durations, indent=1))
    print(len(durations), "lines,", round(sum(durations.values()), 2), "s of narration")

if __name__ == "__main__":
    main()
