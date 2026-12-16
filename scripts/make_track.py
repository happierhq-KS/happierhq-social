"""Background music for Happier HQ Reels.

Style "name@n" uses a recorded song from media/music/tracks.json (Pixabay, free for commercial
use, no credit needed), cut so a strong beat lands on the reveal. Other styles are the old
synth tracks, kept as a fallback.


Usage: python3 make_track.py OUT.wav [seconds] [reveal_seconds] [key] [style]
key (-3 to 3) shifts the pitch. style picks one of STYLES; leave it out (or "auto") and the
key picks one, so back-to-back Reels don't share a song. A ding plays at the reveal.

Styles (all upbeat, a little jazzy or soulful, a little nostalgic):
  bounce  funky Rhodes and slap-ish bass, claps on 2 and 4
  soul    neo-soul Rhodes 9ths with a lazy swing
  retro   80s synth-pop arpeggios and a gated snare
  jazzhop jazzy hip-hop: vibraphone hook, walking bass, brushes
  disco   four on the floor, octave bass, string stabs
  tension ticking build that turns bright at the reveal (Error Department)
  whistle annoyingly catchy whistled hook, ukulele-style plucks, claps and snaps
  bubble  bubblegum synth hook with a bouncy bass, made to get stuck in your head
  chop    "ooh-ah" vocal-chop hook over a bouncy beat
"""
import sys, wave
import numpy as np

SR = 44100
STYLES = ["bounce", "soul", "retro", "jazzhop", "disco", "tension", "whistle", "bubble", "chop"]
ROTATE = ["whistle", "bubble", "chop", "bounce", "disco"]


class Mix:
    def __init__(self, dur, key):
        self.n = int(SR * dur)
        self.key = key
        self.stems = {k: np.zeros(self.n) for k in ("keys", "bass", "lead", "drums", "fx")}

    def hz(self, m):
        return 440 * 2 ** ((m + self.key - 69) / 12)

    def add(self, stem, sig, start):
        s = int(start * SR)
        if s >= self.n or s < 0:
            return
        e = min(self.n, s + len(sig))
        self.stems[stem][s:e] += sig[: e - s]


def env(n, a=0.005, d=1.5, sus=0.0, rel=0.05):
    t = np.arange(n) / SR
    e = np.minimum(1, t / max(a, 1e-4)) * (sus + (1 - sus) * np.exp(-t * d))
    r = int(rel * SR)
    if 0 < r < n:
        e[-r:] *= np.linspace(1, 0, r)
    return e


def rhodes(f, length, vol=0.1, bright=1.0):
    n = int(length * SR)
    t = np.arange(n) / SR
    mod = np.sin(2 * np.pi * f * 1.0 * t) * 1.4 * bright * np.exp(-t * 3)
    tone = np.sin(2 * np.pi * f * t + mod) + 0.15 * np.sin(2 * np.pi * f * 2 * t) * np.exp(-t * 6)
    trem = 1 + 0.12 * np.sin(2 * np.pi * 4.5 * t)
    return vol * tone * trem * env(n, 0.004, 1.2, 0.25, 0.08)


def vibes(f, length, vol=0.1):
    n = int(length * SR)
    t = np.arange(n) / SR
    tone = np.sin(2 * np.pi * f * t) + 0.25 * np.sin(2 * np.pi * f * 4 * t) * np.exp(-t * 10)
    return vol * tone * (1 + 0.25 * np.sin(2 * np.pi * 5.5 * t)) * env(n, 0.002, 2.2, 0.0, 0.05)


def pluck(f, length, vol=0.1):
    n = int(length * SR)
    t = np.arange(n) / SR
    tone = sum(np.sin(2 * np.pi * f * k * t) * np.exp(-t * (5 + 4 * k)) / k for k in range(1, 6))
    return vol * tone * env(n, 0.002, 3, 0.0, 0.03)


def square(f, length, vol=0.08, decay=2.0):
    n = int(length * SR)
    t = np.arange(n) / SR
    tone = sum(np.sin(2 * np.pi * f * k * t) / k for k in (1, 3, 5, 7, 9))
    return vol * tone * env(n, 0.003, decay, 0.3, 0.04)


def saw_pad(f, length, vol=0.05):
    n = int(length * SR)
    t = np.arange(n) / SR
    tone = 0
    for det in (-0.12, 0, 0.12):
        ff = f * 2 ** (det / 12)
        tone = tone + sum(np.sin(2 * np.pi * ff * k * t) / k for k in range(1, 8))
    return vol * tone / 3 * env(n, 0.01, 6, 0.0, 0.05)


def bass(f, length, vol=0.25, pop=0.0):
    n = int(length * SR)
    t = np.arange(n) / SR
    tone = np.sin(2 * np.pi * f * t) + 0.35 * np.sin(2 * np.pi * 2 * f * t) * np.exp(-t * 8) \
        + pop * np.sin(2 * np.pi * 4 * f * t) * np.exp(-t * 25)
    return vol * np.tanh(1.4 * tone) * env(n, 0.003, 2.5, 0.35, 0.03)


def kick(vol=0.5):
    n = int(0.3 * SR)
    t = np.arange(n) / SR
    return vol * np.sin(2 * np.pi * (48 * t + 70 / 30 * (1 - np.exp(-t * 30)))) * np.exp(-t * 9)


def noise(n, seed):
    return np.random.default_rng(seed).standard_normal(n)


def snare(vol=0.25, seed=1, tail=14):
    n = int(0.25 * SR)
    t = np.arange(n) / SR
    return vol * (0.7 * noise(n, seed) * np.exp(-t * tail) + 0.5 * np.sin(2 * np.pi * 190 * t) * np.exp(-t * 25))


def clap(vol=0.22, seed=2):
    n = int(0.22 * SR)
    t = np.arange(n) / SR
    burst = sum(((t >= o) * np.exp(-(t - o).clip(0) * 140)) for o in (0, 0.011, 0.022))
    return vol * noise(n, seed) * (0.6 * burst + 0.4 * np.exp(-t * 18) * (t > 0.022))


def hat(vol=0.05, seed=3, open_=False):
    n = int((0.25 if open_ else 0.05) * SR)
    t = np.arange(n) / SR
    x = noise(n, seed)
    x = x - np.convolve(x, np.ones(6) / 6, "same")  # crude high-pass
    return vol * x * np.exp(-t * (12 if open_ else 70))


def brush(vol=0.05, seed=4):
    n = int(0.18 * SR)
    t = np.arange(n) / SR
    return vol * noise(n, seed) * np.minimum(1, t / 0.04) * np.exp(-t * 14)


def snap(vol=0.2, seed=5):
    n = int(0.08 * SR)
    t = np.arange(n) / SR
    x = noise(n, seed)
    x = x - np.convolve(x, np.ones(4) / 4, "same")
    return vol * x * np.exp(-t * 60)


def whistle(f, length, vol=0.12):
    n = int(length * SR)
    t = np.arange(n) / SR
    vib = 0.006 * np.sin(2 * np.pi * 5.8 * t) * np.minimum(1, t / 0.15)
    ph = 2 * np.pi * np.cumsum(f * (1 + vib)) / SR
    breath = lowpass(noise(n, int(f)), 3000) * 0.04
    return vol * (np.sin(ph) + 0.05 * np.sin(2 * ph) + breath) * env(n, 0.02, 0.6, 0.6, 0.05)


def vox(f, length, vowel="ah", vol=0.1):
    """Sung vowel built from harmonics shaped by formants (a cheap vocal chop)."""
    n = int(length * SR)
    t = np.arange(n) / SR
    forms = {"ah": [(800, 90), (1150, 110), (2900, 160)], "oo": [(350, 60), (800, 80), (2600, 160)],
             "eh": [(500, 70), (1800, 120), (2600, 160)], "oh": [(450, 70), (800, 90), (2830, 160)]}[vowel]
    vib = 0.004 * np.sin(2 * np.pi * 5.5 * t)
    ph = 2 * np.pi * np.cumsum(f * (1 + vib)) / SR
    out = np.zeros(n)
    k = 1
    while k * f < 5000:
        g = sum(np.exp(-((k * f - fc) / bw) ** 2 / 2) * (1 if i == 0 else 0.6 / i) for i, (fc, bw) in enumerate(forms))
        out += (g + 0.02) / k ** 0.3 * np.sin(k * ph)
        k += 1
    return vol * out / max(1e-9, np.max(np.abs(out))) * env(n, 0.012, 1.2, 0.5, 0.04)


def lowpass(x, cutoff):
    X = np.fft.rfft(x)
    f = np.fft.rfftfreq(len(x), 1 / SR)
    X *= 1 / np.sqrt(1 + (f / cutoff) ** 4)
    return np.fft.irfft(X, len(x))


def chord_tones(root, kind):
    shapes = {"maj9": [0, 4, 7, 11, 14], "m9": [0, 3, 7, 10, 14], "13": [0, 4, 10, 14, 21], "7#9": [0, 4, 10, 15],
              "maj7": [0, 4, 7, 11], "m7": [0, 3, 7, 10], "add9": [0, 4, 7, 14], "m": [0, 3, 7], "maj": [0, 4, 7], "9": [0, 4, 10, 14]}
    return [root + i for i in shapes[kind]]


def swing_t(b, beat, amt):
    """Position of eighth-note b (in eighths) with swing."""
    whole, half = divmod(b, 2)
    return whole * beat + (beat * (0.5 + amt) if half else 0)


def build(style, dur, reveal, key):
    m = Mix(dur, key)
    hz = m.hz

    if style == "bounce":
        bpm, sw = 108, 0.08
        beat = 60 / bpm
        prog = [(62, "m9"), (67, "13"), (60, "maj9"), (57, "7#9")]
        bassline = [[38, 38, 45, 38], [43, 43, 50, 41], [36, 36, 43, 36], [33, 33, 40, 45]]
        hook = [74, 76, 79, None, 81, 79, 76, None]
        for bar in range(int(dur / (beat * 4)) + 1):
            r, kind = prog[bar % 4]
            t0 = bar * 4 * beat
            for hit in (0, 1.5, 2.5):
                for i, nn in enumerate(chord_tones(r, kind)):
                    m.add("keys", rhodes(hz(nn), beat * 0.9, 0.05), t0 + hit * beat + i * 0.006)
            for i, nn in enumerate(bassline[bar % 4]):
                m.add("bass", bass(hz(nn), beat * 0.45, 0.22, 0.5), t0 + i * beat)
                m.add("bass", bass(hz(nn + 12), beat * 0.2, 0.1, 0.6), t0 + (i + 0.75) * beat)
            for b in range(4):
                if b in (0, 2):
                    m.add("drums", kick(), t0 + b * beat)
                else:
                    m.add("drums", clap(), t0 + b * beat)
            for e in range(8):
                m.add("drums", hat(0.05 if e % 2 else 0.035, e + bar), t0 + swing_t(e, beat, sw))
            if bar % 2 == 1:
                for i, nn in enumerate(hook):
                    if nn:
                        m.add("lead", vibes(hz(nn), beat * 0.8, 0.07), t0 + swing_t(i, beat, sw))

    elif style == "soul":
        bpm, sw = 90, 0.14
        beat = 60 / bpm
        prog = [(65, "maj9"), (64, "m9"), (62, "m9"), (67, "13")]
        bassline = [[41, None, 41, 48], [40, None, 40, 47], [38, None, 38, 45], [43, None, 43, 42]]
        hook = [77, None, 76, 74, None, 72, 74, None]
        for bar in range(int(dur / (beat * 4)) + 1):
            r, kind = prog[bar % 4]
            t0 = bar * 4 * beat
            for i, nn in enumerate(chord_tones(r, kind)):
                m.add("keys", rhodes(hz(nn), beat * 3.6, 0.055, 0.7), t0 + i * 0.02)
            m.add("keys", rhodes(hz(chord_tones(r, kind)[-1]), beat, 0.03), t0 + swing_t(5, beat, sw))
            for i, nn in enumerate(bassline[bar % 4]):
                if nn:
                    m.add("bass", bass(hz(nn), beat * 0.9, 0.24), t0 + i * beat + (0.03 if i else 0))
            m.add("drums", kick(0.45), t0)
            m.add("drums", kick(0.3), t0 + swing_t(5, beat, sw))
            m.add("drums", snap(0.22, bar), t0 + beat)
            m.add("drums", snap(0.22, bar + 9), t0 + 3 * beat)
            for e in range(8):
                m.add("drums", hat(0.03 if e % 2 else 0.045, e + 7 * bar), t0 + swing_t(e, beat, sw))
            if bar % 2 == 0:
                for i, nn in enumerate(hook):
                    if nn:
                        m.add("lead", pluck(hz(nn), beat * 0.9, 0.06), t0 + 2 * beat + swing_t(i, beat / 2, sw))

    elif style == "retro":
        bpm = 116
        beat = 60 / bpm
        prog = [(60, "add9"), (57, "m"), (65, "maj7"), (67, "maj")]
        for bar in range(int(dur / (beat * 4)) + 1):
            r, kind = prog[bar % 4]
            t0 = bar * 4 * beat
            tones = chord_tones(r, kind)
            m.add("keys", saw_pad(hz(r), beat * 4, 0.03), t0)
            for i, nn in enumerate(tones[:3]):
                m.add("keys", saw_pad(hz(nn + 12), beat * 4, 0.02), t0)
            arp = (tones + [tones[0] + 12, tones[1] + 12])[:4]
            for s in range(16):
                nn = arp[(s * 3) % len(arp)] + 12
                m.add("lead", square(hz(nn), beat * 0.22, 0.035, 8), t0 + s * beat / 4)
            for s in range(8):
                m.add("bass", bass(hz(r - 24 + (12 if s % 2 else 0)), beat * 0.4, 0.2), t0 + s * beat / 2)
            for b in range(4):
                if b in (0, 2):
                    m.add("drums", kick(0.5), t0 + b * beat)
                else:
                    sn = snare(0.28, b + bar, 6)
                    sn[int(0.16 * SR):] = 0
                    m.add("drums", sn, t0 + b * beat)
            for e in range(8):
                m.add("drums", hat(0.04, e + bar), t0 + e * beat / 2)

    elif style == "jazzhop":
        bpm, sw = 94, 0.16
        beat = 60 / bpm
        prog = [(62, "m9"), (67, "13"), (64, "m7"), (57, "7#9")]
        walk = [[38, 41, 45, 43], [43, 47, 50, 49], [40, 43, 47, 46], [45, 44, 43, 42]]
        hook = [74, 77, 81, 79, None, 77, 74, 76]
        for bar in range(int(dur / (beat * 4)) + 1):
            r, kind = prog[bar % 4]
            t0 = bar * 4 * beat
            for i, nn in enumerate(chord_tones(r, kind)):
                m.add("keys", rhodes(hz(nn - 12 if nn > 70 else nn), beat * 1.6, 0.04, 0.6), t0 + swing_t(1, beat, sw))
            for i, nn in enumerate(walk[bar % 4]):
                m.add("bass", bass(hz(nn), beat * 0.85, 0.22), t0 + i * beat)
            m.add("drums", kick(0.42), t0)
            m.add("drums", kick(0.32), t0 + swing_t(5, beat, sw))
            m.add("drums", snare(0.16, bar, 18), t0 + beat)
            m.add("drums", snare(0.16, bar + 3, 18), t0 + 3 * beat)
            for e in range(8):
                m.add("drums", brush(0.05, e + bar), t0 + swing_t(e, beat, sw))
            for i, nn in enumerate(hook):
                if nn and bar % 2 == 0:
                    m.add("lead", vibes(hz(nn), beat * 1.2, 0.065), t0 + swing_t(i, beat, sw))

    elif style == "disco":
        bpm = 120
        beat = 60 / bpm
        prog = [(65, "maj7"), (64, "m7"), (62, "m7"), (67, "9")]
        for bar in range(int(dur / (beat * 4)) + 1):
            r, kind = prog[bar % 4]
            t0 = bar * 4 * beat
            for s in range(8):
                nn = r - 24 + (12 if s % 2 else 0)
                m.add("bass", bass(hz(nn), beat * 0.4, 0.2, 0.3), t0 + s * beat / 2)
            for hit in (0.5, 1.5, 2.5, 3.5):
                for nn in chord_tones(r, kind):
                    m.add("keys", saw_pad(hz(nn), beat * 0.3, 0.018), t0 + hit * beat)
            if bar % 2 == 1:
                for i, nn in enumerate([84, 83, 81, 79]):
                    m.add("lead", pluck(hz(nn), beat * 0.4, 0.06), t0 + (2 + i * 0.5) * beat)
            for b in range(4):
                m.add("drums", kick(0.48), t0 + b * beat)
                if b % 2:
                    m.add("drums", clap(0.2, b + bar), t0 + b * beat)
                m.add("drums", hat(0.06, b + bar, open_=True), t0 + (b + 0.5) * beat)


    elif style in ("whistle", "bubble", "chop"):
        bpm = {"whistle": 118, "bubble": 126, "chop": 122}[style]
        beat = 60 / bpm
        e8 = beat / 2
        prog = [(60, "maj"), (67, "maj"), (69, "m"), (65, "maj")]  # the I-V-vi-IV everyone's ears already know
        # two-bar earworm: same opening twice, different ending (call and answer)
        hookA = [(0, 76, 1), (1, 79, 1), (2, 81, 1), (3, 79, 2), (6, 76, 1), (7, 74, 1)]
        hookB = [(0, 76, 1), (1, 79, 1), (2, 81, 1), (3, 84, 2), (6, 83, 1), (7, 79, 1)]
        bars = int(dur / (beat * 4)) + 1
        for bar in range(bars):
            r, kind = prog[bar % 4]
            t0 = bar * 4 * beat
            tones = chord_tones(r, kind)
            # chords: offbeat stabs (uke-ish plucks, or synth for bubble)
            for s8 in (1, 3, 4, 6):
                for i, nn in enumerate(tones):
                    if style == "bubble":
                        m.add("keys", square(hz(nn), e8 * 0.8, 0.018, 9), t0 + s8 * e8)
                    else:
                        m.add("keys", pluck(hz(nn), e8 * 1.2, 0.045), t0 + s8 * e8 + i * 0.008)
            # bouncy bass: root, octave pop, fifth
            for s8, off in ((0, 0), (2, 12), (3, 7), (5, 0), (6, 12)):
                m.add("bass", bass(hz(r - 24 + off), e8 * 0.9, 0.22, 0.5), t0 + s8 * e8)
            # drums
            for b in range(4):
                if b in (0, 2) or style == "bubble":
                    m.add("drums", kick(0.5), t0 + b * beat)
                if b in (1, 3):
                    m.add("drums", clap(0.24, bar + b), t0 + b * beat)
                    if style != "bubble":
                        m.add("drums", snap(0.12, bar + b + 20), t0 + b * beat + 0.01)
            m.add("drums", kick(0.35), t0 + 7 * e8 * 0.5 + 3 * e8)  # syncopated pickup kick
            for s16 in range(16):
                m.add("drums", hat(0.045 if s16 % 2 else 0.03, s16 + bar), t0 + s16 * beat / 4)
            # the hook
            hook = hookA if bar % 2 == 0 else hookB
            for pos, nn, ln in hook:
                st = t0 + pos * e8
                if style == "whistle":
                    m.add("lead", whistle(hz(nn), e8 * ln * 0.95, 0.13), st)
                elif style == "bubble":
                    m.add("lead", square(hz(nn), e8 * ln * 0.9, 0.06, 3), st)
                    m.add("lead", vibes(hz(nn + 12), e8 * ln, 0.03), st)
                else:
                    vw = ["oo", "ah", "eh", "ah", "oh", "ah"][hook.index((pos, nn, ln)) % 6]
                    m.add("lead", vox(hz(nn - 12), e8 * ln * 0.9, vw, 0.12), st)
            if style == "chop" and bar % 4 == 3:
                m.add("lead", vox(hz(72), beat * 0.4, "eh", 0.14), t0 + 3.5 * beat)  # the "hey!"

    else:  # tension: ticking minor build, then a bright groove from the reveal
        bpm = 104
        beat = 60 / bpm
        tb = 0
        while tb * beat / 2 < reveal:
            t = tb * beat / 2
            m.add("drums", hat(0.06 + 0.04 * t / max(reveal, 1), tb), t)
            if tb % 4 == 0:
                for nn in chord_tones(57, "m"):
                    m.add("keys", saw_pad(hz(nn), beat * 2, 0.02), t)
                m.add("bass", bass(hz(33), beat * 1.5, 0.18), t)
            if tb % 2 == 0 and t > reveal * 0.5:
                m.add("drums", kick(0.3 + 0.2 * t / reveal), t)
            tb += 1
        prog = [(60, "maj9"), (65, "maj9"), (62, "m9"), (67, "13")]
        bar = 0
        while reveal + bar * 4 * beat < dur:
            t0 = reveal + bar * 4 * beat
            r, kind = prog[bar % 4]
            for hit in (0, 1.5, 2.5):
                for i, nn in enumerate(chord_tones(r, kind)):
                    m.add("keys", rhodes(hz(nn), beat * 0.9, 0.05), t0 + hit * beat + i * 0.006)
            for b in range(4):
                m.add("bass", bass(hz(r - 24), beat * 0.5, 0.22, 0.4), t0 + b * beat)
                m.add("drums", kick(0.45) if b % 2 == 0 else clap(0.2, b), t0 + b * beat)
                m.add("drums", hat(0.04, b + bar), t0 + (b + 0.5) * beat)
            bar += 1

    # reveal ding
    for f, v in [(hz(84), 0.16), (hz(91), 0.07)]:
        n = int(1.5 * SR)
        t = np.arange(n) / SR
        m.add("fx", v * np.sin(2 * np.pi * f * t) * np.exp(-t * 3), reveal)

    st = m.stems
    st["keys"] = lowpass(st["keys"], 5200)
    st["bass"] = lowpass(st["bass"], 1400)
    st["lead"] = lowpass(st["lead"], 7000)
    mix = st["keys"] + st["bass"] + st["lead"] + st["drums"] + st["fx"]
    # gentle room so it doesn't sound dry
    d = int(0.09 * SR)
    wet = np.zeros_like(mix)
    wet[d:] += 0.18 * (st["keys"] + st["lead"])[:-d]
    wet[2 * d:] += 0.08 * (st["keys"] + st["lead"])[:-2 * d]
    mix = np.tanh((mix + wet) * 1.1)
    return mix


def real_track(out, dur, reveal, spec):
    """Recorded song from media/music (Kristin, Dec 15, 2026). spec is "name@n": n picks which beat hit.
    The clip is cut so a strong downbeat lands exactly on the reveal, with a soft ding on top."""
    import json, os, subprocess
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    name, _, n = spec.partition("@")
    t = json.load(open(os.path.join(root, "media", "music", "tracks.json")))[name]
    hits = [h for h in t["hits"] if h - reveal >= 0.5 and h - reveal + dur <= t["length"] - 1]
    if not hits:
        hits = [max(reveal + 0.5, min(t["length"] - dur - 1, 20.0))]
    hit = hits[int(n or 0) % len(hits)]
    start = hit - reveal
    from render_tools import ffmpeg
    raw = subprocess.run([ffmpeg(), "-loglevel", "error", "-ss", f"{start:.3f}", "-t", f"{dur:.3f}", "-i",
                          os.path.join(root, t["file"]), "-f", "s16le", "-ac", "2", "-ar", str(SR), "-"],
                         check=True, capture_output=True).stdout
    mix = np.frombuffer(raw, np.int16).reshape(-1, 2).astype(float) / 32767
    n_all = int(dur * SR)
    mix = np.pad(mix, ((0, max(0, n_all - len(mix))), (0, 0)))[:n_all]
    mix *= 0.75 / (np.max(np.abs(mix)) + 1e-9)
    tt = np.arange(int(1.2 * SR)) / SR
    ding = (0.09 * np.sin(2 * np.pi * 2093 * tt) + 0.04 * np.sin(2 * np.pi * 3136 * tt)) * np.exp(-tt * 4)
    s0 = int(reveal * SR)
    e0 = min(n_all, s0 + len(ding))
    if s0 < n_all:
        mix[s0:e0] += ding[: e0 - s0, None]
    return mix


def main():
    a = sys.argv[1:]
    out = a[0]
    dur = float(a[1]) if len(a) > 1 else 9.6
    reveal = float(a[2]) if len(a) > 2 else 5.0
    key = int(a[3]) if len(a) > 3 else 0
    style = a[4] if len(a) > 4 else "auto"
    if "@" in style:
        mix = real_track(out, dur, reveal, style)
        fade = int(0.8 * SR)
        mix[-fade:] *= np.linspace(1, 0, fade)[:, None]
        mix[: int(0.25 * SR)] *= np.linspace(0, 1, int(0.25 * SR))[:, None]
        data = (np.clip(mix, -1, 1) * 32767).astype(np.int16)
        with wave.open(out, "wb") as w:
            w.setnchannels(2)
            w.setsampwidth(2)
            w.setframerate(SR)
            w.writeframes(data.tobytes())
        return
    if style not in STYLES:
        style = ROTATE[key % len(ROTATE)]
    mix = build(style, dur, reveal, key)
    fade = int(0.8 * SR)
    mix[-fade:] *= np.linspace(1, 0, fade)
    mix[: int(0.03 * SR)] *= np.linspace(0, 1, int(0.03 * SR))
    mix = mix / (np.max(np.abs(mix)) + 1e-9) * 0.7
    data = (np.stack([mix, mix], 1) * 32767).astype(np.int16)
    with wave.open(out, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(data.tobytes())


if __name__ == "__main__":
    main()
