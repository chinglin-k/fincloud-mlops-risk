"""Render the asciinema recording of record.sh into a 1080p MP4 with bilingual captions.

Long waits for computation (tests, training, the promotion bootstrap) are sped up and
labelled on screen with their real duration; nothing else in the terminal is changed.

Usage:
    python docs/demo/live/render.py /tmp/live.cast /tmp/live_marks.txt docs/demo/live_run.mp4
Needs: pyte, pillow, ffmpeg, and the Noto Sans CJK fonts (apt: fonts-noto-cjk).
"""
import json
import subprocess
import sys
from pathlib import Path

import pyte
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
W, H, FPS = 1920, 1080, 30
COLS, ROWS = 140, 46
FONT_PX, LINE_PX = 18, 18
TERM_Y = 84
MAX_BUSY, BUSY_TARGET = 3.0, 2.5  # waits longer than MAX_BUSY seconds are shown in BUSY_TARGET seconds
SLIDE_SEC, END_SEC = 3.6, 3.5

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
    """Map recording time -> video time, compressing each busy period to BUSY_TARGET."""
    def warp(t):
        out = t
        for a, b in periods:
            if t <= a:
                break
            done = min(t, b) - a
            out -= done - done / (b - a) * BUSY_TARGET
        return out
    return warp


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


def centered(d, y, text, font, fill):
    d.text(((W - d.textlength(text, font=font)) / 2, y), text, font=font, fill=fill)


def header(d, active):
    d.rectangle([0, 0, W, 70], fill=PANEL)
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
        centered(d, 1010, en, EN, MUTED)


def badge(d, text):
    w = d.textlength(text, font=CHIP) + 36
    d.rounded_rectangle([W - w - 36, 92, W - 36, 132], radius=10, fill=GOLD)
    d.text((W - w - 18, 97), text, font=CHIP, fill=BG)


def fit_slide(path):
    img = Image.open(path).convert("RGB")
    scale = min((W - 160) / img.width, 760 / img.height)
    return img.resize((int(img.width * scale), int(img.height * scale)), Image.LANCZOS)


def main(cast_path, marks_path, out_path):
    events, marks = load(cast_path, marks_path)
    captions = json.loads((HERE / "captions.json").read_text())
    periods = busy_periods(events)
    warp = make_warp(periods)
    vmarks = [(warp(t), name) for t, name in marks]
    term_end = vmarks[-1][0]
    slides = [(fit_slide(ROOT / "docs/final/evidence/img" / f), zh, en) for f, zh, en in captions["slides"]]
    total = term_end + SLIDE_SEC * len(slides) + END_SEC

    ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
                           "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "slow",
                           "-crf", "22", "-tune", "stillimage", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
                           str(out_path)], stdin=subprocess.PIPE)
    screen = pyte.Screen(COLS, ROWS)
    stream = pyte.Stream(screen)
    idx, term_img, dirty = 0, None, True
    for n in range(int(total * FPS)):
        vt = n / FPS
        frame = Image.new("RGB", (W, H), BG)
        d = ImageDraw.Draw(frame)
        if vt < term_end:
            while idx < len(events) and warp(events[idx][0]) <= vt:
                stream.feed(events[idx][1])
                idx += 1
                dirty = True
            if dirty:
                term_img, dirty = draw_terminal(screen), False
            frame.paste(term_img, (0, TERM_Y))
            section = max((m for m in vmarks if m[0] <= vt), default=vmarks[0])
            nxt = next((m[0] for m in vmarks if m[0] > section[0]), term_end)
            lines = captions.get(section[1], [])
            zh = en = ""
            if lines:
                k = min(int((vt - section[0]) / ((nxt - section[0]) / len(lines))), len(lines) - 1)
                zh, en = lines[k]
            header(d, section[1])
            if section[1] == "intro":
                d.rectangle([0, 70, W, 942], fill=BG)
                centered(d, 330, "信用風險模型 MLOps", BIG, (240, 246, 252))
                centered(d, 430, "從測試、訓練、閘門到評分與人工覆核", MID, FG)
                centered(d, 490, "FCU 11501 金融上雲實務 · 第 13 組", MID, MUTED)
            for a, b in periods:
                if warp(a) <= vt < warp(a) + BUSY_TARGET:
                    badge(d, f"運算中，已加速播放（實際 {b - a:.0f} 秒）")
            caption(d, zh, en)
        elif vt < term_end + SLIDE_SEC * len(slides):
            img, zh, en = slides[int((vt - term_end) / SLIDE_SEC)]
            header(d, "cloud")
            frame.paste(img, ((W - img.width) // 2, 70 + (872 - img.height) // 2))
            caption(d, zh, en)
        else:
            header(d, None)
            centered(d, 360, "所有結果都可以在 repo 重現", BIG, (240, 246, 252))
            centered(d, 470, "github.com/chinglin-k/fincloud-mlops-risk", MID, ACCENT)
            caption(d, *captions["end"][0])
        ff.stdin.write(frame.tobytes())
    ff.stdin.close()
    ff.wait()
    print(f"{out_path}: {total:.1f} s, busy periods {[(round(a, 1), round(b - a, 1)) for a, b in periods]}")


if __name__ == "__main__":
    main(*sys.argv[1:4])
