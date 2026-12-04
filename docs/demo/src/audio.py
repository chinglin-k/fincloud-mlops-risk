"""Mix narration, synthesized sound effects and synthesized music for the FinCloud video.

    python audio.py --timeline timeline.json --sfx sfx.json --voice-dir voice48 --out mix.wav
All sounds are generated here with numpy (fixed seed), so the mix is reproducible.
Music plays only where there is no narration: the intro and the outro.
"""
import argparse, json, pathlib
import numpy as np
from scipy.io import wavfile

SR = 48000
rng = np.random.default_rng(13)

def env(n, a, r):
    e = np.ones(n); na, nr = int(a * SR), int(r * SR)
    e[:na] = np.linspace(0, 1, na); e[-nr:] *= np.exp(-np.linspace(0, 5, nr)); return e

def lowpass(x, k):
    return np.convolve(x, np.ones(k) / k, mode="same")

def whoosh():
    n = int(0.55 * SR); x = rng.standard_normal(n)
    x = lowpass(x, 9) - lowpass(x, 60)          # band-limited noise
    t = np.linspace(0, 1, n); e = np.sin(np.pi * t ** 0.7) ** 2
    return 0.22 * x * e

def pop():
    n = int(0.12 * SR); t = np.arange(n) / SR
    f = 520 * np.exp(-t * 18) + 240
    return 0.35 * np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 30)

def tick():
    n = int(0.05 * SR); t = np.arange(n) / SR
    return 0.18 * np.sin(2 * np.pi * 1800 * t) * np.exp(-t * 120)

def key():
    n = int(0.03 * SR); x = rng.standard_normal(n) * np.exp(-np.arange(n) / SR * 200)
    return 0.08 * lowpass(x, 4)

def chime():
    n = int(1.2 * SR); t = np.arange(n) / SR; y = np.zeros(n)
    for f, d in ((1318.5, 0), (1975.5, 0.09)):
        m = t >= d; tt = t[m] - d
        y[m] += np.sin(2 * np.pi * f * tt) * np.exp(-tt * 4) + 0.3 * np.sin(2 * np.pi * 2 * f * tt) * np.exp(-tt * 8)
    return 0.12 * y

def stamp():
    n = int(0.35 * SR); t = np.arange(n) / SR
    thump = np.sin(2 * np.pi * (90 + 60 * np.exp(-t * 30)) * t) * np.exp(-t * 14)
    return 0.45 * thump + 0.08 * lowpass(rng.standard_normal(n), 6) * np.exp(-t * 40)

def turn():
    """Scene change: a short paper-flick swipe (noise through a falling filter) that lands on a soft low thump."""
    n = int(0.42 * SR); t = np.arange(n) / SR; x = rng.standard_normal(n)
    fc = 7000 * np.exp(-t * 7) + 900                     # cutoff sweeps down
    a = 1 - np.exp(-2 * np.pi * fc / SR); y = np.zeros(n); v = 0.0
    for i in range(n):
        v += a[i] * (x[i] - v); y[i] = v
    y = y - lowpass(y, 40)                               # keep it airy, drop the rumble
    e = np.minimum(1, t / 0.03) * np.exp(-np.maximum(0, t - 0.05) * 14)
    land = t - 0.16; m = land >= 0
    thump = np.zeros(n); thump[m] = np.sin(2 * np.pi * (70 + 90 * np.exp(-land[m] * 25)) * land[m]) * np.exp(-land[m] * 16)
    return 0.5 * y * e + 0.28 * thump

SFX = {"turn": turn, "whoosh": whoosh, "pop": pop, "tick": tick, "key": key, "chime": chime, "stamp": stamp}

def note(f, dur, kind):
    n = int(dur * SR); t = np.arange(n) / SR
    if kind == "pad":
        y = sum(np.sin(2 * np.pi * f * h * t + h) / h ** 1.6 for h in range(1, 6))
        y *= 1 + 0.004 * np.sin(2 * np.pi * 0.3 * t)
        return y * env(n, 0.6, min(1.2, dur * 0.5))
    y = np.sin(2 * np.pi * f * t) + 0.35 * np.sin(4 * np.pi * f * t) + 0.1 * np.sin(6 * np.pi * f * t)
    return y * np.exp(-t * 3.2) * env(n, 0.005, 0.2)

def music(length, fade_in=0.4, fade_out=1.6):
    """Calm D minor progression: Dm9 - Bbmaj7 - Fmaj7 - C6, pad + plucked arpeggio."""
    hz = lambda m: 440 * 2 ** ((m - 69) / 12)
    chords = [[50, 57, 60, 64, 65], [46, 53, 57, 60, 62], [41, 48, 57, 60, 64], [48, 55, 57, 60, 64]]
    bar = 2.4; out = np.zeros(int((length + 6) * SR))
    for b in range(int(np.ceil(length / bar))):
        c = chords[b % 4]; s = int(b * bar * SR)
        for m in c[:3]:
            y = 0.05 * note(hz(m), bar + 0.8, "pad"); out[s:s + len(y)] += y
        for i, m in enumerate([c[3] + 12, c[1] + 12, c[4] + 12, c[2] + 12, c[3] + 12, c[1] + 12]):
            y = 0.06 * note(hz(m), 1.4, "pluck"); p = s + int(i * bar / 6 * SR); out[p:p + len(y)] += y
    out = out[:int(length * SR)]
    out[:int(fade_in * SR)] *= np.linspace(0, 1, int(fade_in * SR))
    out[-int(fade_out * SR):] *= np.linspace(1, 0, int(fade_out * SR)) ** 2
    return out

def load(p):
    sr, x = wavfile.read(p); assert sr == SR, p
    x = x.astype(np.float32) / 32768 if x.dtype == np.int16 else x.astype(np.float32)
    return x if x.ndim == 1 else x.mean(axis=1)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--timeline", required=True); ap.add_argument("--sfx", required=True)
    ap.add_argument("--voice-dir"); ap.add_argument("--out", required=True)
    a = ap.parse_args()
    tl = json.loads(pathlib.Path(a.timeline).read_text(encoding="utf-8"))
    total = tl["total"]; mix = np.zeros(int((total + 1) * SR))
    def put(y, t, g=1.0):
        s = int(t * SR); e = min(len(mix), s + len(y)); mix[s:e] += g * y[:e - s]
    first, last = tl["lines"][0]["start"], tl["lines"][-1]["end"]
    put(music(first + 0.3, fade_out=1.0), 0.0, 0.9)          # intro, ends as narration starts
    put(music(total - last + 0.2, fade_in=0.6, fade_out=2.5), last - 0.2, 0.9)  # outro
    for t, kind in json.loads(pathlib.Path(a.sfx).read_text()):
        put(SFX[kind](), t, 0.55 if kind in ("tick", "key") else 0.7)
    if a.voice_dir:
        for ln in tl["lines"]:
            put(load(pathlib.Path(a.voice_dir) / f"{ln['id']}.wav"), ln["start"])
    mix = mix[:int(total * SR)]
    peak = np.max(np.abs(mix)); mix *= min(1.0, 0.89 / peak) if peak > 0 else 1
    wavfile.write(a.out, SR, (mix * 32767).astype(np.int16))
    print("wrote", a.out, round(total, 2), "s, peak", round(float(peak), 3))

if __name__ == "__main__":
    main()
