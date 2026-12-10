"""Original background track for Sheet Snacks reels (no licensing needed).
Soft electric-piano chords, light kick/hat, and a ding at the reveal.
Usage: python3 make_track.py OUT.wav [seconds] [reveal_seconds] [key]
key (-3 to 3) shifts the pitch so back-to-back reels don't sound identical.
"""
import sys, wave
import numpy as np

SR = 44100
out = sys.argv[1]
dur = float(sys.argv[2]) if len(sys.argv) > 2 else 9.6
reveal = float(sys.argv[3]) if len(sys.argv) > 3 else 5.0
key = int(sys.argv[4]) if len(sys.argv) > 4 else 0
n = int(SR * dur)
t = np.arange(n) / SR
mix = np.zeros(n)

def note(freq, start, length, vol):
    s, e = int(start * SR), min(n, int((start + length) * SR))
    if s >= n:
        return
    tt = np.arange(e - s) / SR
    env = np.exp(-tt * 1.6) * np.minimum(1, tt / 0.01)
    tone = np.sin(2 * np.pi * freq * tt) + 0.3 * np.sin(2 * np.pi * 2 * freq * tt) * np.exp(-tt * 4)
    mix[s:e] += vol * env * tone

def hz(m):
    return 440 * 2 ** ((m + key - 69) / 12)

bpm = 92
beat = 60 / bpm
# Fmaj7, Em7, Dm7, Cmaj7 (two beats each, i-vi-ish lo-fi loop)
chords = [[53, 57, 60, 64], [52, 55, 59, 62], [50, 53, 57, 60], [48, 52, 55, 59]]
b = 0
while b * beat < dur:
    ch = chords[(b // 2) % 4]
    if b % 2 == 0:
        for i, m in enumerate(ch):
            note(hz(m), b * beat + i * 0.015, beat * 2.2, 0.09)
        note(hz(ch[0] - 12), b * beat, beat * 2, 0.12)
    # kick on 1 and 3, hat on offbeats
    s = int(b * beat * SR)
    if b % 2 == 0 and s < n:
        k = np.arange(min(int(0.25 * SR), n - s)) / SR
        mix[s:s + len(k)] += 0.35 * np.sin(2 * np.pi * (50 + 60 * np.exp(-k * 30)) * k) * np.exp(-k * 12)
    hs = int((b + 0.5) * beat * SR)
    if hs < n:
        h = np.arange(min(int(0.05 * SR), n - hs)) / SR
        mix[hs:hs + len(h)] += 0.03 * np.random.default_rng(b).standard_normal(len(h)) * np.exp(-h * 80)
    b += 1

# reveal ding
for f, v in [(hz(84), 0.18), (hz(91), 0.08)]:
    note(f, reveal, 1.5, v)

fade = int(0.8 * SR)
mix[-fade:] *= np.linspace(1, 0, fade)
mix[: int(0.05 * SR)] *= np.linspace(0, 1, int(0.05 * SR))
mix = mix / np.max(np.abs(mix)) * 0.6
data = (np.stack([mix, mix], 1) * 32767).astype(np.int16)
with wave.open(out, "wb") as w:
    w.setnchannels(2)
    w.setsampwidth(2)
    w.setframerate(SR)
    w.writeframes(data.tobytes())
