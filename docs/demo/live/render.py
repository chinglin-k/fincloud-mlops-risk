"""Render the asciinema recording of record.sh into a 1080p MP4 with narration, captions and sound.

Long waits for computation (tests, training, the promotion bootstrap) are sped up and
labelled on screen with their real duration. When a section's narration is longer than the
section, the last terminal frame of that section is held until the voice finishes; the
terminal output itself is never changed.

Usage:
    python docs/demo/live/render.py /tmp/live.cast /tmp/live_marks.txt docs/demo/live_run.mp4 \
        --voice docs/demo/live/narration
Needs: pyte, pillow, numpy, scipy, ffmpeg, and the Noto Sans CJK fonts (apt: fonts-noto-cjk).
Without --voice the video has only music and sound effects, and captions use estimated timings.
"""
import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
import pyte
from PIL import Image, ImageDraw, ImageFont
from scipy.io import wavfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE.parent / "src"))
import audio as sfxlib  # noqa: E402  (synthesized effects and music shared with the narrated video)

W, H, FPS, SR = 1920, 1080, 30, 48000
COLS, ROWS = 140, 46
FONT_PX, LINE_PX = 18, 18
TERM_Y = 84
MAX_BUSY, BUSY_TARGET = 3.0, 2.5   # waits longer than MAX_BUSY seconds are shown in BUSY_TARGET seconds
VOICE_LEAD, VOICE_TAIL = 0.35, 0.6  # silence before and after each section's narration
VOICE_TEMPO = 1.08
CHARS_PER_SEC = 5.0                 # caption timing estimate when there is no voice
SLIDES_MIN, END_MIN = 18.0, 3.5

MONO = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf", FONT_PX)
MONO_B = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf", FONT_PX)
CJK = "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"
CJK_B = "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"
ZH = ImageFont.truetype(CJK_B, 36, index=3)
EN = ImageFont.truetype(CJK, 26, index=3)
HEAD = ImageFont.truetype(CJK_B, 28, index=3)
CHIP = ImageFont.truetype(CJK, 22, index=3)
BIG = ImageFont.truetype(CJK_B, 64, index=3)
MID = ImageFont.truetype(CJK, 32, index=3)

BG, PANEL, FG = (13, 17, 23), (22, 27, 34), (201, 209, 217)
ACCENT, MUTED, GOLD = (88, 166, 255), (125, 133, 144), (227, 179, 65)
PALETTE = {"default": FG, "black": (72, 79, 88), "red": (255, 123, 114), "green": (63, 185, 80),
           "brown": (210, 153, 34), "yellow": (210, 153, 34), "blue": (88, 166, 255),
           "magenta": (188, 140, 255), "cyan": (57, 197, 207), "white": (240, 246, 252)}
STEPS = [("tests", "測試"), ("train", "訓練"), ("drift", "漂移"), ("fairness", "公平性"),
         ("promote", "閘門"), ("score", "評分＋覆核"), ("cloud", "雲端")]
PROMPT = "\x1b[1;32mfincloud@demo"
TITLES = {"commit": ("確認版本", "Check the version"), "tests": ("01 自動測試", "Automated tests"),
          "train": ("02 清理資料與訓練模型", "Clean data and train"), "drift": ("03 資料漂移檢查", "Drift check"),
          "fairness": ("04 公平性檢查", "Fairness check"), "promote": ("05 冠軍挑戰者閘門", "Promotion gates"),
          "score": ("06 評分與人工覆核", "Scoring and officer review"), "cloud": ("07 雲端紀錄", "Cloud record")}
# Result lines that get an animated highlight box when they appear on screen.
HIGHLIGHTS = ["passed in", "\"default_rate\"", "lgbm      AUC", "\"retrain\":false", "\"lgbm\": [\"age_band",
              "\"promoted\": false", "auc_uplift_significant", "\"pd\": 0.7395", "\"recommendation\": \"RECOMMEND",
              "\"final_decision\": \"DECLINE\"", "-> version 3"]


def load(cast_path, marks_path):
    events = [json.loads(line) for line in Path(cast_path).read_text().splitlines()[1:]]
    events = [(t, d) for t, kind, d in events if kind == "o"]
    marks = [(float(a), b) for a, b in (line.split() for line in Path(marks_path).read_text().splitlines())]
    return events, marks


def busy_periods(events):
    """(start, end) of each wait between a typed command's Enter and its last output."""
    periods = []
    for i, (t, d) in enumerate(events):
        if not d.endswith("\n") or i == 0 or len(events[i - 1][1]) != 1:
            continue  # only the Enter that follows typed characters
        j = i + 1
        while j < len(events) and not events[j][1].startswith((PROMPT, "\x1b[H")):
            j += 1
        # No output at all (e.g. output sent to /dev/null): the wait lasts until the next prompt.
        last = events[j - 1][0] if j - 1 > i else events[min(j, len(events) - 1)][0]
        if last - t > MAX_BUSY:
            periods.append((t, last))
    return periods


def make_warp(periods):
    """Map recording time -> compressed time, shrinking each busy period to BUSY_TARGET."""
    def warp(t):
        out = t
        for a, b in periods:
            if t <= a:
                break
            done = min(t, b) - a
            out -= done - done / (b - a) * BUSY_TARGET
        return out
    return warp


def unwarp(warp, target, lo, hi):
    for _ in range(40):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if warp(mid) < target else (lo, mid)
    return hi


def prep_voice(src_dir, names, work):
    """Trim, even loudness (about -16 LUFS), limit, speed up; returns {name: (samples, seconds)}."""
    chain = ("areverse,silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.05,areverse,"
             f"loudnorm=I=-16:TP=-1.5:LRA=11,alimiter=limit=0.89,atempo={VOICE_TEMPO}")
    out = {}
    for name in names:
        mp3 = Path(src_dir) / f"{name}.mp3"
        if not mp3.exists():
            continue
        wav = Path(work) / f"{name}.wav"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(mp3), "-af", chain, "-ar", str(SR),
                        "-ac", "1", "-c:a", "pcm_s16le", str(wav)], check=True)
        _, x = wavfile.read(wav)
        out[name] = (x.astype(np.float32) / 32768, len(x) / SR)
    return out


def draw_terminal(screen):
    img = Image.new("RGB", (W, ROWS * LINE_PX + 24), BG)
    d = ImageDraw.Draw(img)
    char_w = MONO.getlength("M")
    x0 = (W - COLS * char_w) / 2
    for y in range(ROWS):
        row = screen.buffer[y]
        x = 0
        while x < COLS:
            ch = row[x]
            style = (ch.fg, ch.bold)
            run, start = "", x
            while x < COLS and (row[x].fg, row[x].bold) == style:
                run += row[x].data or " "
                x += 1
            if run.strip():
                color = PALETTE["white"] if ch.fg == "default" and ch.bold else PALETTE.get(ch.fg, FG)
                d.text((x0 + start * char_w, 12 + y * LINE_PX), run, font=MONO_B if ch.bold else MONO, fill=color)
    cx = x0 + screen.cursor.x * char_w
    cy = 12 + screen.cursor.y * LINE_PX
    d.rectangle([cx, cy + 2, cx + char_w - 1, cy + LINE_PX], fill=(110, 118, 129))
    return img


def ease(x):
    x = min(1.0, max(0.0, x))
    return 1 - (1 - x) ** 3


def highlight_boxes(frame, screen, seen, v):
    """Animated boxes around key result lines: grow from the left, then pulse softly."""
    char_w = MONO.getlength("M")
    x0 = (W - COLS * char_w) / 2
    over = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(over)
    for y, line in enumerate(screen.display):
        if not any(p in line for p in HIGHLIGHTS):
            continue
        key = (y, line.strip()[:40])
        seen.setdefault(key, v)
        age = v - seen[key]
        text = line.rstrip()
        first = len(text) - len(text.lstrip())
        left, right = x0 + first * char_w - 8, x0 + len(text) * char_w + 8
        right = left + (right - left) * ease(age / 0.45)
        top = TERM_Y + 12 + y * LINE_PX - 3
        glow = int(60 + 30 * np.sin(age * 4)) if age > 0.45 else 70
        d.rounded_rectangle([left, top, right, top + LINE_PX + 5], radius=6, fill=(227, 179, 65, glow // 3),
                            outline=(227, 179, 65, 220), width=2)
    frame.paste(over, (0, 0), over)


def title_banner(frame, name, local):
    """Section title that slides in from the left, stays, then slides out."""
    if name not in TITLES or local > 2.6:
        return
    zh, en = TITLES[name]
    x_in = ease(local / 0.45)
    x_out = ease((local - 2.1) / 0.45) if local > 2.1 else 0
    w = 620
    x = -w + (w + 36) * x_in - (w + 60) * x_out
    over = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(over)
    d.rounded_rectangle([x, 800, x + w, 920], radius=14, fill=(22, 27, 34, 235), outline=ACCENT + (255,), width=2)
    d.rectangle([x, 800, x + 10, 920], fill=ACCENT + (255,))
    d.text((x + 34, 810), zh, font=HEAD, fill=(240, 246, 252, 255))
    d.text((x + 34, 862), en, font=CHIP, fill=MUTED + (255,))
    frame.paste(over, (0, 0), over)


def centered(d, y, text, font, fill):
    d.text(((W - d.textlength(text, font=font)) / 2, y), text, font=font, fill=fill)


def header(d, active, progress=None):
    d.rectangle([0, 0, W, 70], fill=PANEL)
    if progress is not None:
        d.rectangle([0, 67, W * progress, 70], fill=ACCENT)
    d.text((36, 18), "實際操作錄影 · Live run", font=HEAD, fill=FG)
    x = W - 36
    for key, label in reversed(STEPS):
        w = d.textlength(label, font=CHIP) + 28
        x -= w
        on = key == active
        d.rounded_rectangle([x, 17, x + w, 53], radius=18, fill=ACCENT if on else BG,
                            outline=ACCENT if on else (48, 54, 61))
        d.text((x + 14, 21), label, font=CHIP, fill=BG if on else MUTED)
        x -= 10


def caption(d, zh, en):
    if zh:
        d.rectangle([0, 942, W, H], fill=PANEL)
        centered(d, 954, zh, ZH, (240, 246, 252))
        if en:
            centered(d, 1010, en, EN, MUTED)


def badge(d, text):
    w = d.textlength(text, font=CHIP) + 36
    d.rounded_rectangle([W - w - 36, 92, W - 36, 132], radius=10, fill=GOLD)
    d.text((W - w - 18, 97), text, font=CHIP, fill=BG)


def fit_slide(path):
    img = Image.open(path).convert("RGB")
    scale = min((W - 160) / img.width, 700 / img.height)
    return img.resize((int(img.width * scale), int(img.height * scale)), Image.LANCZOS)


def chunk_at(lines, local, voice_len):
    """Caption chunk shown `local` seconds into a section whose narration lasts voice_len seconds."""
    sizes = [len(zh) for zh, _ in lines]
    pos = (local - VOICE_LEAD) / voice_len * sum(sizes) if voice_len else 0
    acc = 0
    for (zh, en), n in zip(lines, sizes):
        acc += n
        if pos < acc:
            return zh, en
    return lines[-1]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cast"); ap.add_argument("marks"); ap.add_argument("out")
    ap.add_argument("--voice", help="folder with intro.mp3, commit.mp3, ... from make_live_narration.py")
    a = ap.parse_args()
    events, marks = load(a.cast, a.marks)
    cap = json.loads((HERE / "captions.json").read_text(encoding="utf-8"))
    periods = busy_periods(events)
    warp = make_warp(periods)
    work = tempfile.mkdtemp()
    names = [n for _, n in marks[:-1]] + ["slides_voice", "end"]
    voice = prep_voice(a.voice, names, work) if a.voice else {}

    def vlen(name):
        if name in voice:
            return voice[name][1]
        return sum(len(zh) for zh, _ in cap.get(name, [])) / CHARS_PER_SEC

    # Video timeline: terminal sections (with holds), then slides, then the end card.
    sections, vt = [], 0.0
    for (t0, name), (t1, _) in zip(marks, marks[1:]):
        length = warp(t1) - warp(t0)
        dur = max(length, VOICE_LEAD + vlen(name) + VOICE_TAIL)
        sections.append({"name": name, "v0": vt, "len": length, "dur": dur, "t0": t0, "t1": t1})
        vt += dur
    term_end = vt
    slides = [(fit_slide(ROOT / "docs/final/evidence/img" / f), zh, en) for f, zh, en in cap["slides"]]
    slides_dur = max(SLIDES_MIN, VOICE_LEAD + vlen("slides_voice") + VOICE_TAIL)
    end_dur = max(END_MIN, VOICE_LEAD + vlen("end") + VOICE_TAIL)
    total = term_end + slides_dur + end_dur
    starts = {s["name"]: s["v0"] for s in sections} | {"slides_voice": term_end, "end": term_end + slides_dur}

    def rec_time(v):
        for s in sections:
            if s["v0"] <= v < s["v0"] + s["dur"]:
                local = v - s["v0"]
                if local >= s["len"]:
                    return s["t1"] - 1e-3, s
                return unwarp(warp, warp(s["t0"]) + local, s["t0"], s["t1"]), s
        return marks[-1][0], sections[-1]

    def video_time(t):
        for s in sections:
            if s["t0"] <= t < s["t1"]:
                return s["v0"] + warp(t) - warp(s["t0"])
        return None

    # Sound effects in video time.
    sfx = []
    for i, (t, d) in enumerate(events):
        v = video_time(t)
        if v is None:
            continue
        if len(d) == 1 and d not in "\r\n":
            sfx.append((v, "key"))
        if "passed" in d:
            sfx.append((v, "chime"))
        if "Officer review recorded" in d:
            sfx.append((v, "stamp"))
    sfx += [(s["v0"], "turn") for s in sections if s["name"] not in ("intro", "commit")]
    sfx += [(term_end + k * slides_dur / len(slides), "whoosh") for k in range(len(slides))]
    sfx.append((term_end + slides_dur, "turn"))

    mix = np.zeros(int((total + 2) * SR), dtype=np.float32)

    def put(y, t, g=1.0):
        s0 = int(t * SR)
        e = min(len(mix), s0 + len(y))
        mix[s0:e] += g * y[:e - s0]
    put(sfxlib.music(total, fade_in=1.0, fade_out=2.5), 0.0, 0.35)           # quiet bed under everything
    for t, kind in sfx:
        put(sfxlib.SFX[kind](), t, 0.25 if kind == "key" else 0.6)
    for name, (x, _) in voice.items():
        put(x, starts[name] + VOICE_LEAD)
    mix = mix[:int(total * SR)]
    mix *= min(1.0, 0.89 / max(1e-9, float(np.max(np.abs(mix)))))
    wav_path = Path(work) / "mix.wav"
    wavfile.write(wav_path, SR, (mix * 32767).astype(np.int16))

    ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
                           "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-i", str(wav_path),
                           "-c:v", "libx264", "-preset", "slow", "-crf", "22", "-tune", "stillimage",
                           "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-shortest",
                           "-movflags", "+faststart", a.out], stdin=subprocess.PIPE)
    screen = pyte.Screen(COLS, ROWS)
    stream = pyte.Stream(screen)
    idx, term_img, dirty = 0, None, True
    seen = {}
    for n in range(int(total * FPS)):
        v = n / FPS
        frame = Image.new("RGB", (W, H), BG)
        d = ImageDraw.Draw(frame)
        if v < term_end:
            rt, s = rec_time(v)
            while idx < len(events) and events[idx][0] <= rt:
                stream.feed(events[idx][1])
                idx += 1
                dirty = True
            if dirty:
                term_img, dirty = draw_terminal(screen), False
            frame.paste(term_img, (0, TERM_Y))
            highlight_boxes(frame, screen, seen, v)
            d = ImageDraw.Draw(frame)
            header(d, s["name"], v / total)
            if s["name"] == "intro":
                d.rectangle([0, 70, W, 942], fill=BG)
                for k, (y, text, font, fill) in enumerate([(330, "信用風險模型 MLOps", BIG, (240, 246, 252)),
                                                            (430, "從測試、訓練、閘門到評分與人工覆核", MID, FG),
                                                            (490, "FCU 11501 金融上雲實務 · 第 13 組", MID, MUTED)]):
                    p = ease((v - 0.3 - k * 0.35) / 0.6)
                    if p > 0:
                        col = tuple(int(BG[i] + (fill[i] - BG[i]) * p) for i in range(3))
                        centered(d, y + 30 * (1 - p), text, font, col)
            title_banner(frame, s["name"], v - s["v0"])
            d = ImageDraw.Draw(frame)
            for p0, p1 in periods:
                if p0 <= rt <= p1:
                    badge(d, f"運算中，已加速播放（實際 {p1 - p0:.0f} 秒）")
            caption(d, *chunk_at(cap[s["name"]], v - s["v0"], vlen(s["name"])))
        elif v < term_end + slides_dur:
            k = min(int((v - term_end) / (slides_dur / len(slides))), len(slides) - 1)
            img, zh, en = slides[k]
            header(d, "cloud", v / total)
            per = slides_dur / len(slides)
            local = (v - term_end) - k * per
            z = 1.0 + 0.05 * local / per                       # slow zoom
            zi = img.resize((int(img.width * z), int(img.height * z)), Image.BILINEAR)
            alpha = ease(local / 0.4)                           # fade in
            layer = Image.new("RGB", (W, H), BG)
            layer.paste(zi, ((W - zi.width) // 2, 90 + (720 - zi.height) // 2))
            frame = Image.blend(frame, layer, alpha)
            d = ImageDraw.Draw(frame)
            header(d, "cloud", v / total)
            centered(d, 840, zh, CHIP, FG)
            centered(d, 874, en, CHIP, MUTED)
            caption(d, *chunk_at(cap["slides_voice"], v - term_end, vlen("slides_voice")))
        else:
            header(d, None, v / total)
            centered(d, 360, "所有結果都可以在 repo 重現", BIG, (240, 246, 252))
            centered(d, 470, "github.com/chinglin-k/fincloud-mlops-risk", MID, ACCENT)
            caption(d, *chunk_at(cap["end"], v - term_end - slides_dur, vlen("end")))
        ff.stdin.write(frame.tobytes())
    ff.stdin.close()
    ff.wait()
    print(f"{a.out}: {total:.1f} s; voice {'yes' if voice else 'no'}; "
          f"holds {[(s['name'], round(s['dur'] - s['len'], 1)) for s in sections if s['dur'] > s['len']]}")


if __name__ == "__main__":
    main()
