"""Version B: procedural SFX for the 2026-11-25 SFX request (효과음 제작 요청서).

Every sound is synthesized from scratch with numpy/scipy (no samples, no network),
deterministically from fixed seeds. Output: 48 kHz mono PCM16 WAV + FileList.md.

    python Scripts/CatAudioDirector/sfx_request_synth.py --out Saved/CatAudioDirector/SFX_Request_20261129/B_Procedural
"""

import argparse
import json
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy import signal

SR = 48_000


# ---------------------------------------------------------------- primitives
def T(dur):
    return np.arange(int(round(dur * SR))) / SR


def place(track, sound, start):
    i = int(round(start * SR))
    if i < 0:
        sound, i = sound[-i:], 0
    n = min(len(sound), len(track) - i)
    if n > 0:
        track[i:i + n] += sound[:n]


def sos(kind, freq, order=2):
    return signal.butter(order, freq, btype=kind, fs=SR, output="sos")


def filt(x, kind, freq, order=2):
    return signal.sosfilt(sos(kind, freq, order), x)


def bp(x, lo, hi, order=2):
    return filt(x, "bandpass", [lo, hi], order)


def noise(n, rng):
    return rng.standard_normal(n)


def pink(n, rng):
    spec = np.fft.rfft(rng.standard_normal(n))
    f = np.fft.rfftfreq(n, 1 / SR)
    f[0] = f[1]
    return np.fft.irfft(spec / np.sqrt(f), n)


def brown(n, rng):
    x = np.cumsum(rng.standard_normal(n))
    return filt(x - np.mean(x), "highpass", 20, 1)


def expdec(t, tau):
    return np.exp(-t / tau)


def attack(t, a):
    return np.clip(t / max(a, 1e-6), 0, 1)


def sweep(f_start, f_end, dur, curve=3.0):
    """Sine whose frequency glides exponentially-ish from f_start to f_end."""
    t = T(dur)
    k = np.exp(-curve * t / dur)
    f = f_end + (f_start - f_end) * k
    return np.sin(2 * np.pi * np.cumsum(f) / SR)


def modal(modes, dur, rng, strike=1.0):
    """Sum of damped sinusoids: modes = [(freq, amp, tau), ...]."""
    t = T(dur)
    out = np.zeros_like(t)
    for f, a, tau in modes:
        out += a * np.sin(2 * np.pi * f * t + rng.uniform(0, 2 * np.pi)) * expdec(t, tau)
    out *= attack(t, 0.0008)
    m = max(1, int(len(t) * 0.2))  # fade the tail so truncated modes never click
    out[-m:] *= 0.5 + 0.5 * np.cos(np.linspace(0, np.pi, m))
    click = noise(len(t), rng) * expdec(t, 0.002) * 0.3 * strike
    return out + filt(click, "highpass", 1500)


def grains(dur, rate, rng, lo, hi, glen=0.004, amp_jitter=0.8):
    """Sparse filtered crackles (rustle / grit / crunch)."""
    n = int(dur * SR)
    imp = np.zeros(n)
    count = rng.poisson(rate * dur)
    idx = rng.integers(0, n, count)
    imp[idx] += rng.uniform(1 - amp_jitter, 1, count) * rng.choice([-1, 1], count)
    # per-grain random spectra: noise gated by a smoothed impulse train (no comb colouring)
    env = np.abs(signal.fftconvolve(imp, np.hanning(int(glen * SR)))[:n])
    return bp(noise(n, rng) * env, lo, hi)


def room(x, rng, tau=0.12, mix=0.1, lp=5000, pre=0.008):
    """Small stone-room tail: exponentially decaying filtered noise IR."""
    t = T(tau * 6)
    ir = noise(len(t), rng) * expdec(t, tau)
    ir = filt(ir, "lowpass", lp)
    ir = np.concatenate([np.zeros(int(pre * SR)), ir])
    ir /= np.sqrt(np.sum(ir ** 2))
    wet = signal.fftconvolve(x, ir)
    out = np.zeros(len(wet))
    out[:len(x)] += x
    return out + mix * wet


def fade(x, fin=0.002, fout=0.02):
    x = x.copy()
    a, b = int(fin * SR), int(fout * SR)
    if a:
        x[:a] *= np.linspace(0, 1, a)
    if b:
        x[-b:] *= np.linspace(1, 0, b) ** 2
    return x


def trim_tail(x, thresh_db=-62):
    """Cut trailing near-silence so one-shots stay tight."""
    peak = np.max(np.abs(x)) + 1e-12
    env = np.abs(x) / peak
    idx = np.where(env > 10 ** (thresh_db / 20))[0]
    end = min(len(x), idx[-1] + int(0.01 * SR)) if len(idx) else len(x)
    return fade(x[:end], 0.001, min(0.03, end / SR / 4))


def make_loop(x, loop_dur, xfade=0.25):
    """Seamless loop: crossfade the material after the loop end into the head."""
    n, f = int(loop_dur * SR), int(xfade * SR)
    assert len(x) >= n + f, "loop source too short"
    out = x[:n].copy()
    w = np.linspace(0, np.pi / 2, f)
    out[:f] = x[:f] * np.sin(w) + x[n:n + f] * np.cos(w)  # equal-power
    return out


def norm_peak(x, db):
    return x / (np.max(np.abs(x)) + 1e-12) * 10 ** (db / 20)


def rms_db(x):
    return 20 * np.log10(np.sqrt(np.mean(x ** 2)) + 1e-12)


def norm_set(sounds, peak_db):
    """Variants: match RMS to the set's median, then one shared gain to hit peak_db."""
    target = np.median([rms_db(s) for s in sounds])
    sounds = [s * 10 ** ((target - rms_db(s)) / 20) for s in sounds]
    g = 10 ** (peak_db / 20) / max(np.max(np.abs(s)) for s in sounds)
    return [s * g for s in sounds]


# ---------------------------------------------------------------- designs
def cat_footstep(rng):
    """Soft paw pad: a squishy 'chup' — pad contact thump + sticky lift-off pop."""
    dur = 0.22
    tr = np.zeros(int(dur * SR))
    f0 = 210 * rng.uniform(0.9, 1.12)
    t = T(0.07)
    body = sweep(f0, f0 * 0.5, 0.07, 4) * expdec(t, 0.018) * attack(t, 0.0025)
    place(tr, body, 0.0)
    # the fleshy 'ch' of pad fur/skin touching the floor
    t2 = T(0.03)
    ch = bp(noise(len(t2), rng), 1400, 4200) * expdec(t2, 0.006) * attack(t2, 0.001) * 0.35
    place(tr, ch, 0.001)
    # the 'up': sticky pad releasing — a tiny resonant pop that bends upward
    pop_t = rng.uniform(0.038, 0.055)
    t3 = T(0.05)
    fp = 620 * rng.uniform(0.88, 1.15)
    pop = sweep(fp * 0.8, fp * 1.25, 0.05, -2.0) * expdec(t3, 0.011) * attack(t3, 0.002)
    pop += bp(noise(len(t3), rng), 700, 2400) * expdec(t3, 0.004) * 0.25
    place(tr, pop * rng.uniform(0.3, 0.42), pop_t)
    tr = filt(tr, "lowpass", 5200)
    tr = filt(tr, "highpass", 70)
    return trim_tail(room(tr, rng, tau=0.05, mix=0.05))


def cat_bell(rng):
    """Small collar jingle bell, one shake: several ball strikes, bright and clear."""
    dur = 1.1
    tr = np.zeros(int(dur * SR))
    base = 2850.0
    ratios = [(1.0, 1.0, 0.22), (1.006, 0.6, 0.20), (1.52, 0.5, 0.14), (2.17, 0.38, 0.10),
              (2.76, 0.25, 0.07), (3.9, 0.12, 0.05)]
    hits = [(0.0, 1.0), (0.055, 0.7), (0.105, 0.85), (0.17, 0.55), (0.215, 0.6),
            (0.29, 0.38), (0.36, 0.3), (0.45, 0.16)]
    for t0, a in hits:
        detune = rng.uniform(0.995, 1.005)
        modes = [(base * r * detune, w, tau) for r, w, tau in ratios]
        place(tr, a * modal(modes, 0.7, rng, strike=0.6), t0 + rng.uniform(-0.004, 0.004))
    tr = filt(tr, "highpass", 900)
    return trim_tail(room(tr, rng, tau=0.09, mix=0.12), -58)


def rustle(dur, env, rng, lo=900, hi=7000, rate=900):
    """Cloth / wicker rustle with a given amplitude envelope (array over dur)."""
    g = grains(dur, rate, rng, lo, hi, glen=0.003)
    hiss = bp(pink(int(dur * SR), rng), lo * 1.3, hi) * 0.25
    g = (g / (np.max(np.abs(g)) + 1e-9)) + hiss / (np.max(np.abs(hiss)) + 1e-9) * 0.12
    return filt(g * env, "lowpass", 7500)


def basket_enter(rng):
    dur = 0.95
    t = T(dur)
    env = np.interp(t, [0, 0.08, 0.28, 0.42, 0.6, dur], [0, 0.55, 1.0, 0.7, 0.25, 0])
    tr = rustle(dur, env, rng)
    tr += rustle(dur, env * 0.5, rng, 2500, 9000, rate=300) * 0.4  # wicker crackle
    t2 = T(0.12)
    thump = sweep(150, 90, 0.12, 3) * expdec(t2, 0.03) * attack(t2, 0.004)  # body settles
    place(tr, thump * 0.6, 0.44)
    return trim_tail(room(filt(tr, "highpass", 80), rng, tau=0.07, mix=0.08))


def basket_exit(rng):
    dur = 0.85
    t = T(dur)
    env = np.interp(t, [0, 0.03, 0.14, 0.3, 0.5, dur], [0, 1.0, 0.85, 0.5, 0.2, 0])
    tr = rustle(dur, env, rng)
    # cloth flip: a short bright whoosh as the flap is lifted
    w = bp(noise(int(0.25 * SR), rng), 1200, 5000)
    w *= np.sin(np.pi * np.linspace(0, 1, len(w))) ** 2
    place(tr, w * 0.5, 0.0)
    tr += rustle(dur, env * 0.4, rng, 2500, 9000, rate=250) * 0.4
    # paws land outside
    land = cat_footstep(rng) * 0.9
    place(tr, land / (np.max(np.abs(land)) + 1e-9) * 0.5, 0.42)
    return trim_tail(room(filt(tr, "highpass", 80), rng, tau=0.07, mix=0.08))


ARMOR_PLATES = [430, 760, 1180, 1730, 2450, 3300, 4520]


def plate_rattle(rng, amp=1.0, decay=1.0, dur=0.45):
    modes = [(f * rng.uniform(0.94, 1.06) * m, rng.uniform(0.25, 1.0) / (1 + i * 0.35),
              rng.uniform(0.018, 0.06) * decay * (1.4 if i < 2 else 1.0))
             for i, f in enumerate(ARMOR_PLATES) for m in (1.0, rng.uniform(1.07, 1.19))]
    x = modal(modes, dur, rng)
    t = T(dur)
    x += bp(noise(len(t), rng), 1500, 7000) * expdec(t, 0.02) * 0.35  # plate clatter
    return x * amp


def armor_footstep(rng):
    """Heavy sabaton step: low body thud + metal plate shiver + small after-rattle."""
    dur = 0.7
    tr = np.zeros(int(dur * SR))
    t = T(0.25)
    f0 = 68 * rng.uniform(0.92, 1.08)
    thud = sweep(f0 * 1.6, f0, 0.25, 5) * expdec(t, 0.06) * attack(t, 0.002)
    thud += filt(noise(len(t), rng), "lowpass", 450) * expdec(t, 0.02) * 0.6
    place(tr, thud * 1.0, 0.0)
    place(tr, plate_rattle(rng, 0.45), 0.004)
    place(tr, plate_rattle(rng, 0.22, 0.6, 0.25), rng.uniform(0.045, 0.075))
    tr = filt(tr, "highpass", 35)
    return trim_tail(room(tr, rng, tau=0.14, mix=0.12))


def armor_move(rng):
    """Short joint 'cheol-keok': a tiny scrape and two or three small clinks."""
    dur = 0.5
    tr = np.zeros(int(dur * SR))
    t = T(0.12)
    scrape = bp(noise(len(t), rng), 1800, 5200) * np.sin(np.pi * t / 0.12) ** 2 * 0.25
    place(tr, scrape, 0.0)
    times = sorted(rng.uniform(0.03, 0.2, rng.integers(2, 4)))
    for i, t0 in enumerate(times):
        modes = [(f * rng.uniform(1.2, 1.9), rng.uniform(0.3, 1), rng.uniform(0.02, 0.07))
                 for f in ARMOR_PLATES[2:]]
        place(tr, modal(modes, 0.25, rng) * (1.0 if i == len(times) - 1 else 0.6), t0)
    t2 = T(0.08)
    place(tr, sweep(140, 100, 0.08) * expdec(t2, 0.02) * 0.35, times[-1])
    return trim_tail(room(filt(tr, "highpass", 60), rng, tau=0.1, mix=0.1))


def armor_grab(rng):
    """Arm swings down (metal whoosh + rattle), gauntlet closes around the cat."""
    dur = 1.0
    tr = np.zeros(int(dur * SR))
    n = int(0.32 * SR)
    w = noise(n, rng)
    # swept band-pass whoosh
    out = np.zeros(n)
    for k, (a, b) in enumerate(zip(np.linspace(300, 1400, 8), np.linspace(900, 3500, 8))):
        seg = slice(k * n // 8, (k + 1) * n // 8)
        out[seg] = bp(w, a, b)[seg]
    out *= np.sin(np.pi * np.linspace(0, 1, n)) ** 1.5 * 0.5
    place(tr, out, 0.0)
    place(tr, plate_rattle(rng, 0.25, 0.7, 0.3), 0.08)
    # grab: fur thump + gauntlet fingers clamping (fast clink cluster)
    t = T(0.1)
    place(tr, sweep(220, 120, 0.1) * expdec(t, 0.025) * 0.7, 0.3)
    for k, t0 in enumerate([0.31, 0.335, 0.352, 0.37]):
        modes = [(f * rng.uniform(1.0, 1.5), rng.uniform(0.4, 1), rng.uniform(0.04, 0.12))
                 for f in ARMOR_PLATES[1:6]]
        place(tr, modal(modes, 0.35, rng) * (0.55 + 0.15 * k), t0)
    place(tr, plate_rattle(rng, 0.3, 0.8, 0.4), 0.42)
    return trim_tail(room(filt(tr, "highpass", 50), rng, tau=0.13, mix=0.12))


def chime(freq, dur, rng, bright=1.0, tau=0.35):
    t = T(dur)
    x = (np.sin(2 * np.pi * freq * t) + 0.35 * bright * np.sin(2 * np.pi * freq * 2.0 * t)
         + 0.15 * bright * np.sin(2 * np.pi * freq * 3.01 * t))
    return x * expdec(t, tau) * attack(t, 0.003)


def sparkle(dur, rng, rate=60, lo=5000, hi=11000, tau=0.03):
    tr = np.zeros(int(dur * SR))
    for t0 in rng.uniform(0, dur * 0.85, int(rate * dur)):
        f = rng.uniform(lo, hi)
        place(tr, chime(f, 0.15, rng, 0.2, tau) * rng.uniform(0.2, 1), t0)
    return tr


def mark_apply(rng):
    """Candle spots the cat: rising magic sting with a slightly ominous low swell."""
    dur = 1.1
    tr = np.zeros(int(dur * SR))
    notes = [659.25, 830.6, 987.8, 1318.5]  # E5 G#5 B5 E6, quick rising arpeggio
    for i, f in enumerate(notes):
        place(tr, chime(f, 0.7, rng, 0.8, 0.22) * (0.5 + 0.12 * i), i * 0.045)
    t = T(0.8)
    low = (np.sin(2 * np.pi * 155.6 * t) + np.sin(2 * np.pi * 157.2 * t)) * 0.25
    low *= np.sin(np.pi * np.clip(t / 0.8, 0, 1)) ** 2
    place(tr, low, 0.0)
    sp = sparkle(0.6, rng, 70) * np.linspace(0.2, 1, int(0.6 * SR))
    place(tr, sp * 0.35, 0.05)
    t2 = T(0.3)
    sw = bp(noise(len(t2), rng), 2500, 9000) * np.linspace(0, 1, len(t2)) ** 2 * 0.25
    place(tr, sw, 0.0)
    return trim_tail(room(tr, rng, tau=0.25, mix=0.25, lp=9000), -58)


def mark_remove(rng):
    """Hidden in the basket: the mark dissolves — soft descending sparkles, airy release."""
    dur = 1.1
    tr = np.zeros(int(dur * SR))
    notes = [1318.5, 987.8, 783.99, 659.25]  # E6 B5 G5 E5 (softer, falling)
    for i, f in enumerate(notes):
        place(tr, chime(f, 0.6, rng, 0.4, 0.18) * (0.55 - 0.08 * i), i * 0.07)
    n = int(0.8 * SR)
    air = bp(pink(n, rng), 1500, 7000) * np.sin(np.pi * np.linspace(0, 1, n)) ** 2 * 0.25
    place(tr, air, 0.02)
    sp = sparkle(0.7, rng, 45, 3500, 8000) * np.linspace(1, 0.1, int(0.7 * SR))
    place(tr, sp * 0.3, 0.0)
    return trim_tail(room(tr, rng, tau=0.25, mix=0.25, lp=9000), -58)


def creak(dur, rng, f_lo, f_hi, slip_rate, rough=0.7, wobble=3.0):
    """Stick-slip friction creak (hinges, timber)."""
    t = T(dur)
    prog = t / dur
    f = f_lo + (f_hi - f_lo) * (0.5 - 0.5 * np.cos(np.pi * prog)) \
        + 0.08 * f_lo * np.sin(2 * np.pi * wobble * t + rng.uniform(0, 6))
    ph = 2 * np.pi * np.cumsum(f) / SR
    saw = 0.6 * np.sin(ph) + 0.3 * np.sin(2 * ph) + 0.2 * np.sin(3.02 * ph) + 0.12 * np.sin(4.97 * ph)
    slip = (0.5 + 0.5 * np.sin(2 * np.pi * np.cumsum(slip_rate * (1 + 0.3 * np.sin(2 * np.pi * 0.7 * t))) / SR)) ** 3
    grit = bp(noise(len(t), rng), f_lo * 3, f_lo * 20) * rough * 0.3
    return (saw + grit) * (0.35 + 0.65 * slip)


def door_open(rng):
    """Wooden door: latch click, hinge creak while swinging (~2.7 s, CatrunDoor.OpenDuration)."""
    dur = 3.0
    tr = np.zeros(int(dur * SR))
    latch = modal([(1450, 1, 0.03), (2300, 0.6, 0.02), (3900, 0.3, 0.015)], 0.12, rng)
    place(tr, latch * 0.5, 0.0)
    place(tr, modal([(980, 1, 0.025), (2100, 0.5, 0.02)], 0.1, rng) * 0.4, 0.07)
    c = creak(2.2, rng, 260, 420, 38, 0.5)
    env = np.interp(T(2.2), [0, 0.25, 1.2, 1.9, 2.2], [0, 0.7, 1.0, 0.5, 0])
    c = bp(c * env, 180, 3500)
    place(tr, c * 0.45, 0.18)
    # wooden door body groan and air movement
    w = filt(pink(int(2.4 * SR), rng), "lowpass", 400)
    w *= np.sin(np.pi * np.linspace(0, 1, len(w))) ** 2
    place(tr, w / np.max(np.abs(w)) * 0.25, 0.15)
    place(tr, creak(1.6, rng, 90, 120, 14, 0.3) * np.sin(np.pi * np.linspace(0, 1, int(1.6 * SR))) * 0.18, 0.4)
    # soft stop at the end of the swing
    place(tr, sweep(120, 80, 0.15) * expdec(T(0.15), 0.04) * 0.35, 2.55)
    return trim_tail(room(filt(tr, "highpass", 40), rng, tau=0.2, mix=0.15))


def statue_push_loop(rng):
    """Heavy stone dragged on stone: grinding grit + low rumble. Loopable."""
    loop, xf = 2.0, 0.3
    dur = loop + xf + 0.6
    n = int(dur * SR)
    t = T(dur)
    grind = bp(brown(n, rng), 120, 1600)
    grind /= np.max(np.abs(grind))
    crunch = filt(grains(dur, 260, rng, 500, 2400, glen=0.006), "lowpass", 2600, 4)
    crunch /= np.max(np.abs(crunch))
    rumble = filt(noise(n, rng), "lowpass", 90, 4)
    rumble /= np.max(np.abs(rumble))
    # slow chatter of stick-slip (period divides the loop length -> stays periodic in feel)
    chatter = 0.75 + 0.25 * np.sin(2 * np.pi * 6.0 * t) * (0.6 + 0.4 * np.sin(2 * np.pi * 0.5 * t))
    x = (grind * 0.8 + crunch * 0.45 + rumble * 0.7) * chatter
    x = filt(room(x, rng, tau=0.12, mix=0.1)[:n], "lowpass", 3500, 4)
    return make_loop(x[int(0.3 * SR):], loop, xf)


def statue_lock(rng):
    """Statue seats and the pressure plate sinks: heavy stone 'deol-keok'."""
    dur = 1.2
    tr = np.zeros(int(dur * SR))
    t = T(0.5)
    thud = sweep(95, 52, 0.5, 6) * expdec(t, 0.12) * attack(t, 0.003)
    thud += filt(noise(len(t), rng), "lowpass", 600) * expdec(t, 0.03) * 0.7
    place(tr, thud, 0.0)
    place(tr, grains(0.25, 400, rng, 900, 4000) * np.linspace(1, 0, int(0.25 * SR)) * 0.25, 0.0)
    # plate drops: stone-on-stone clack + mechanism click underneath
    clack = modal([(340, 1, 0.05), (720, 0.7, 0.035), (1260, 0.4, 0.025), (2100, 0.2, 0.02)], 0.25, rng)
    place(tr, clack * 0.7, 0.085)
    t2 = T(0.35)
    place(tr, sweep(70, 45, 0.35, 4) * expdec(t2, 0.1) * 0.8, 0.09)
    place(tr, modal([(1500, 1, 0.02), (2600, 0.5, 0.015)], 0.08, rng) * 0.25, 0.16)
    return trim_tail(room(filt(tr, "highpass", 30), rng, tau=0.22, mix=0.16))


IRON = [(86, 0.6, 0.5), (159, 0.4, 0.4), (387, 0.3, 0.3), (961, 0.22, 0.2), (1687, 0.14, 0.12),
        (2850, 0.08, 0.08)]


def portcullis_lower_loop(rng):
    """Iron gate sinking into the floor: ratchet/gear clicks, chain, metal scrape. Loopable."""
    loop, xf = 2.0, 0.2
    dur = loop + xf + 0.5
    n = int(dur * SR)
    tr = np.zeros(n)
    rate = 9.0  # ratchet clicks per second
    for k in range(int(dur * rate)):
        t0 = k / rate + rng.uniform(-0.004, 0.004)
        modes = [(f * rng.uniform(0.97, 1.03), a, tau * 0.25) for f, a, tau in IRON[2:]]
        place(tr, modal(modes, 0.15, rng) * rng.uniform(0.5, 0.8), max(0, t0))
    scrape = bp(noise(n, rng), 900, 4500) * 0.12
    scrape *= 0.7 + 0.3 * np.sin(2 * np.pi * 1.5 * T(dur))
    chain = grains(dur, 60, rng, 1800, 6000, glen=0.002) * 0.6
    hum = filt(brown(n, rng), "bandpass", [50, 300])
    hum = hum / np.max(np.abs(hum)) * 0.35
    x = tr / np.max(np.abs(tr)) + scrape / np.max(np.abs(scrape)) * 0.3 + chain / (np.max(np.abs(chain)) + 1e-9) * 0.25 + hum
    x = room(x, rng, tau=0.15, mix=0.12)[:n]
    return make_loop(x[int(0.25 * SR):], loop, xf)


def portcullis_stop(rng):
    """Iron gate fully down: short heavy clank with a settling rattle."""
    dur = 1.4
    tr = np.zeros(int(dur * SR))
    t = T(0.4)
    place(tr, sweep(110, 60, 0.4, 5) * expdec(t, 0.09) * attack(t, 0.002), 0.0)
    place(tr, modal([(f * rng.uniform(0.98, 1.02), a, tau) for f, a, tau in IRON], 1.2, rng) * 0.7, 0.0)
    place(tr, modal([(f * 1.3, a, tau * 0.3) for f, a, tau in IRON[2:]], 0.3, rng) * 0.3, 0.07)
    place(tr, modal([(f * 1.1, a, tau * 0.2) for f, a, tau in IRON[3:]], 0.2, rng) * 0.15, 0.13)
    return trim_tail(room(filt(tr, "highpass", 35), rng, tau=0.25, mix=0.18))


LINKS = [(727, 0.5, 0.08), (1289, 0.37, 0.06), (2063, 0.24, 0.05), (3217, 0.12, 0.04), (4700, 0.08, 0.03)]


def chain_pull(rng):
    """Cat tugs the ring: chain links run through a guide, then pull taut."""
    dur = 1.0
    tr = np.zeros(int(dur * SR))
    times = np.cumsum(rng.uniform(0.022, 0.05, 18))
    times = times[times < 0.6]
    for i, t0 in enumerate(times):
        modes = [(f * rng.uniform(0.9, 1.15), a, tau) for f, a, tau in LINKS]
        amp = (0.5 + 0.5 * np.sin(np.pi * min(1, (i + 1) / len(times)))) * rng.uniform(0.6, 1)
        place(tr, modal(modes, 0.2, rng) * amp, t0)
    # ring tap at start
    place(tr, modal([(1850, 1, 0.12), (3020, 0.5, 0.09), (5100, 0.2, 0.05)], 0.4, rng) * 0.5, 0.0)
    # taut: a short tension creak of the mechanism
    c = creak(0.35, rng, 180, 240, 30, 0.6) * np.sin(np.pi * np.linspace(0, 1, int(0.35 * SR)))
    place(tr, bp(c, 150, 3000) * 0.25, 0.55)
    return trim_tail(room(filt(tr, "highpass", 80), rng, tau=0.14, mix=0.12))


def lock_release(rng):
    """Blockade unlocks: bolt slides then a crisp heavy 'cheol-keok'."""
    dur = 0.9
    tr = np.zeros(int(dur * SR))
    n = int(0.09 * SR)
    slide = bp(noise(n, rng), 1500, 6000) * np.linspace(0.3, 1, n) * 0.2
    place(tr, slide, 0.0)
    place(tr, modal([(1150, 1, 0.05), (2480, 0.7, 0.04), (3900, 0.35, 0.03), (620, 0.5, 0.06)], 0.3, rng) * 0.8, 0.09)
    place(tr, modal([(880, 1, 0.08), (1960, 0.6, 0.06), (420, 0.7, 0.1), (3100, 0.3, 0.04)], 0.4, rng), 0.15)
    t = T(0.2)
    place(tr, sweep(130, 80, 0.2) * expdec(t, 0.05) * 0.6, 0.15)
    return trim_tail(room(filt(tr, "highpass", 50), rng, tau=0.15, mix=0.14))


def final_gate_move_loop(rng):
    """Huge castle gate swinging: deep timber groan + slow iron hinge + rumble. Loopable."""
    loop, xf = 3.0, 0.4
    dur = loop + xf + 0.8
    n = int(dur * SR)
    t = T(dur)
    groan = creak(dur, rng, 48, 62, 11, 0.6, wobble=0.33)
    groan = bp(groan, 40, 1200)
    hinge = creak(dur, rng, 150, 175, 22, 0.5, wobble=0.66)
    hinge = bp(hinge, 300, 2500) * (0.6 + 0.4 * np.sin(2 * np.pi * t / 1.5)) * 0.35
    rumble = filt(brown(n, rng), "lowpass", 120, 4)
    rumble /= np.max(np.abs(rumble))
    x = groan / np.max(np.abs(groan)) + hinge / np.max(np.abs(hinge)) * 0.3 + rumble * 0.55
    x = room(x, rng, tau=0.35, mix=0.2, lp=3000)[:n]
    return make_loop(x[int(0.4 * SR):], loop, xf)


def final_gate_stop(rng):
    """Gate fully open: low, heavy timber-and-iron boom."""
    dur = 2.6
    tr = np.zeros(int(dur * SR))
    t = T(1.6)
    place(tr, sweep(70, 38, 1.6, 6) * expdec(t, 0.35) * attack(t, 0.004), 0.0)
    place(tr, filt(noise(len(t), rng), "lowpass", 350) * expdec(t, 0.06) * 0.8, 0.0)
    wood = modal([(180, 1, 0.12), (310, 0.7, 0.09), (520, 0.4, 0.06), (870, 0.2, 0.04)], 0.6, rng)
    place(tr, wood * 0.6, 0.0)
    place(tr, modal([(f * 0.8, a, tau) for f, a, tau in IRON], 1.3, rng) * 0.3, 0.01)
    place(tr, modal([(f * 1.2, a, tau * 0.2) for f, a, tau in IRON[2:]], 0.3, rng) * 0.12, 0.22)
    return trim_tail(room(filt(tr, "highpass", 28), rng, tau=0.5, mix=0.25, lp=2500), -60)


def portal(rng, arrive):
    """Portal: depart = swirl rising and sucked away; arrive = burst in and settle."""
    dur = 0.9
    n = int(dur * SR)
    t = T(dur)
    f = np.interp(t, [0, dur], [280, 1400]) if not arrive else np.interp(t, [0, dur], [1500, 320])
    ph = 2 * np.pi * np.cumsum(f) / SR
    tone = np.sin(ph) * 0.4 + np.sin(ph * 1.5 + np.sin(2 * np.pi * 7 * t) * 2) * 0.25
    whoosh = noise(n, rng)
    out = np.zeros(n)
    bands = np.linspace(400, 3000, 10) if not arrive else np.linspace(3000, 400, 10)
    for k, c in enumerate(bands):
        seg = slice(k * n // 10, (k + 1) * n // 10)
        out[seg] = bp(whoosh, c * 0.6, c * 1.6)[seg]
    if not arrive:
        env = np.interp(t, [0, 0.55, 0.7, 0.78, dur], [0.05, 0.9, 1.0, 0.0, 0.0])
    else:
        env = np.interp(t, [0, 0.03, 0.15, 0.6, dur], [0.0, 1.0, 0.7, 0.2, 0.0])
    x = (tone + out * 0.6) * env
    sp = sparkle(dur, rng, 50, 3000, 9000)
    sp *= np.linspace(0.3, 1, n) if not arrive else np.linspace(1, 0.1, n)
    x += sp * 0.3
    pop_t = 0.72 if not arrive else 0.0
    tp = T(0.12)
    place(x, sweep(900, 200, 0.12) * expdec(tp, 0.03) * 0.5 * attack(tp, 0.002), pop_t)
    return trim_tail(room(x, rng, tau=0.2, mix=0.2, lp=9000), -58)


def ui_select(rng):
    t = T(0.09)
    x = np.sin(2 * np.pi * 1760 * t) * expdec(t, 0.018) + 0.3 * np.sin(2 * np.pi * 3520 * t) * expdec(t, 0.008)
    return fade(x * attack(t, 0.001), 0.001, 0.01)


def ui_confirm(rng):
    tr = np.zeros(int(0.45 * SR))
    place(tr, chime(1318.5, 0.35, rng, 0.5, 0.08), 0.0)
    place(tr, chime(1975.5, 0.4, rng, 0.5, 0.12), 0.07)
    return trim_tail(tr)


def ui_cancel(rng):
    tr = np.zeros(int(0.4 * SR))
    place(tr, chime(987.8, 0.3, rng, 0.3, 0.06) * 0.9, 0.0)
    place(tr, chime(659.25, 0.35, rng, 0.3, 0.09) * 0.9, 0.065)
    return trim_tail(filt(tr, "lowpass", 5000))


def ui_invalid(rng):
    t = T(0.22)
    sq = signal.square(2 * np.pi * 196 * t) * 0.5 + signal.square(2 * np.pi * 207.7 * t) * 0.5
    x = filt(sq, "lowpass", 1400) * (np.interp(t, [0, 0.005, 0.08, 0.1, 0.13, 0.22], [0, 1, 0.8, 0.2, 0.7, 0]))
    return fade(x, 0.001, 0.02)


# ---------------------------------------------------------------- catalogue
# (file stem, request no., use, loop?, peak dB, generator)
def catalogue():
    items = []
    for i in range(5):
        items.append((f"SFX_Cat_Footstep_{i + 1:02d}", "01", "고양이 발소리 변주(걷기·달리기 공용, 한 발)", False, -9, cat_footstep, "cat_step"))
    items.append(("SFX_Cat_Bell_Shake", "02", "방울 한 차례 흔들기", False, -3, cat_bell, None))
    items.append(("SFX_Basket_Enter", "03", "바구니 들어가기(천 바스락)", False, -6, basket_enter, None))
    items.append(("SFX_Basket_Exit", "04", "바구니 나오기(천 들춤 + 착지)", False, -6, basket_exit, None))
    for i in range(5):
        items.append((f"SFX_Armor_Footstep_{i + 1:02d}", "05", "갑옷 금속 발소리 변주(걷기·달리기 공용, 한 발)", False, -3, armor_footstep, "armor_step"))
    for i in range(3):
        items.append((f"SFX_Armor_Move_{i + 1:02d}", "06", "갑옷 관절 철컥임(반응·돌아보기 등 재사용)", False, -6, armor_move, "armor_move"))
    items.append(("SFX_Armor_Grab", "07", "갑옷이 고양이를 붙잡음", False, -3, armor_grab, None))
    items.append(("SFX_Mark_Apply", "08", "촛불 발견, 표식이 처음 붙음", False, -4, mark_apply, None))
    items.append(("SFX_Mark_Remove", "09", "바구니에 숨어 표식 해제", False, -6, mark_remove, None))
    items.append(("SFX_Door_Open", "10", "일반 문 열기(경첩·문짝, 약 2.7초 OpenDuration 기준)", False, -4, door_open, None))
    items.append(("SFX_Statue_Push_Loop", "11", "동상 미는 동안 돌 마찰(멈추면 정지)", True, -5, statue_push_loop, None))
    items.append(("SFX_Statue_Lock", "12", "동상 안착 + 발판 눌림 '덜컥'", False, -2, statue_lock, None))
    items.append(("SFX_Portcullis_Lower_Loop", "13", "철창이 바닥 아래로 내려가는 동안", True, -5, portcullis_lower_loop, None))
    items.append(("SFX_Portcullis_Stop", "14", "철창 완전 하강 순간 충격", False, -2, portcullis_stop, None))
    items.append(("SFX_Chain_Pull", "15", "Stage3 봉쇄 장치 고리·체인 당김(3개 공용)", False, -4, chain_pull, None))
    items.append(("SFX_Lock_Release", "16", "Stage3 봉쇄 해제 '철컥'(3개 공용)", False, -3, lock_release, None))
    items.append(("SFX_FinalGate_Move_Loop", "17", "최종 대문 열리는 동안(무거운 경첩·목재·금속)", True, -4, final_gate_move_loop, None))
    items.append(("SFX_FinalGate_Stop", "18", "대문 완전 개방 순간 낮은 충격", False, -1.5, final_gate_stop, None))
    items.append(("SFX_Portal_Depart", "19", "포털 출발(고양이 사라짐)", False, -4, lambda r: portal(r, False), None))
    items.append(("SFX_Portal_Arrive", "19", "포털 도착(고양이 나타남)", False, -4, lambda r: portal(r, True), None))
    items.append(("SFX_UI_Select", "20", "UI 메뉴 이동", False, -8, ui_select, None))
    items.append(("SFX_UI_Confirm", "20", "UI 버튼 실행(확인)", False, -6, ui_confirm, None))
    items.append(("SFX_UI_Cancel", "20", "UI 뒤로 가기(취소)", False, -7, ui_cancel, None))
    items.append(("SFX_UI_Invalid", "20", "UI 실행할 수 없는 입력", False, -8, ui_invalid, None))
    return items


def loop_seam_db(x):
    """Jump across the loop seam relative to the typical sample-to-sample step."""
    seam = abs(x[0] - x[-1])
    typical = np.median(np.abs(np.diff(x))) + 1e-12
    return float(seam / typical)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", required=True)
    ap.add_argument("--seed", type=int, default=20261129)
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    rendered, sets = {}, {}
    for k, (stem, no, use, loop, peak, gen, group) in enumerate(catalogue()):
        rng = np.random.default_rng(args.seed + k * 7919)
        x = gen(rng)
        x = x - np.mean(x) if not loop else x
        rendered[stem] = [x, no, use, loop, peak]
        if group:
            sets.setdefault(group, []).append(stem)

    for group, stems in sets.items():
        peak = rendered[stems[0]][4]
        for stem, y in zip(stems, norm_set([rendered[s][0] for s in stems], peak)):
            rendered[stem][0] = y
    report = []
    for stem, (x, no, use, loop, peak) in rendered.items():
        if not any(stem in s for s in sets.values()):
            x = norm_peak(x, peak)
        x = np.clip(x, -0.999, 0.999)
        sf.write(out / f"{stem}.wav", x.astype(np.float32), SR, subtype="PCM_16")
        entry = {"file": f"{stem}.wav", "request": no, "use": use, "loop": loop,
                 "seconds": round(len(x) / SR, 3), "peak_dbfs": round(20 * np.log10(np.max(np.abs(x))), 2),
                 "rms_dbfs": round(rms_db(x), 2)}
        if loop:
            entry["seam_ratio"] = round(loop_seam_db(x), 2)
        report.append(entry)
    (out / "qa.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    write_filelist(out, report, "B — 직접 제작(절차적 합성)",
                   "numpy/scipy로 모든 음원을 처음부터 합성. 샘플·외부 음원 없음. 시드 고정으로 재현 가능.\n"
                   "재생성: `python Scripts/CatAudioDirector/sfx_request_synth.py --out <폴더>`")
    print(json.dumps(report, ensure_ascii=False, indent=1))


def write_filelist(out, report, title, note):
    lines = [f"# Catrun 효과음 — {title}", "", note, "",
             "형식: WAV, 48 kHz, 모노, PCM 16-bit. BGM·다른 효과음 미혼합 개별 파일.", "",
             "| 파일 | 요청 번호 | 용도 | 반복 | 길이(초) | 피크 dBFS |", "|---|---|---|---|---|---|"]
    for e in report:
        lines.append(f"| `{e['file']}` | {e['request']} | {e['use']} | {'Loop' if e['loop'] else '1회'} | "
                     f"{e['seconds']} | {e['peak_dbfs']} |")
    lines += ["", "- 동상·철창·봉쇄 장치는 위 공용 음원을 재사용한다(요청서 공통 조건 5).",
              "- 반복 음원(`_Loop`)은 끝→처음 크로스페이드로 이음새를 처리했다. UE SoundWave의 Looping을 켜서 사용.",
              "- 문 열기·포획·고리 당김 길이는 애니메이션 확인 후 최종 조정 대상(요청서 공통 조건 8)."]
    (out / "FileList.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
