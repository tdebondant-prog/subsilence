#!/usr/bin/env python3
"""Morceau original raw minimal / micro house pour le montage Subsilence.

Tout est synthétisé ici (aucun sample externe) : le morceau est libre de droits
et peut être posté sur Instagram sans risque de coupure du son.

Sortie : un WAV 48 kHz stéréo + un JSON de grille rythmique (BPM, mesures,
sections) que edit.py utilise pour caler chaque coupe sur le temps.

    python3 compose_track.py --out build/track.wav --preset reel
"""
import argparse
import json
import numpy as np
from scipy import signal
import soundfile as sf

SR = 48000
BPM = 126.0
BEAT = 60.0 / BPM
BAR = 4 * BEAT
S16 = BEAT / 4
SWING = 0.14  # retard des doubles-croches impaires, en fraction de double-croche

# Sections : (nom, nombre de mesures). Les noms pilotent le montage.
PRESETS = {
    "reel": [("intro", 4), ("groove", 8), ("main", 8), ("break", 4), ("peak", 12), ("outro", 4)],
    "long": [("intro", 8), ("groove", 8), ("main", 16), ("break", 8), ("peak", 16), ("main2", 8), ("outro", 8)],
}

rng = np.random.default_rng(2811)


def sos(kind, f, order=2):
    return signal.butter(order, f, btype=kind, fs=SR, output="sos")


def filt(x, kind, f, order=2):
    return signal.sosfilt(sos(kind, f, order), x)


def t16(bar, step):
    sub = step % 4
    return bar * BAR + (step // 4) * BEAT + (sub + (SWING if sub % 2 else 0.0)) * S16


def place(buf, x, t, gain=1.0, pan=0.0):
    i = int(round(t * SR))
    if i >= buf.shape[0] or i + len(x) <= 0:
        return
    j = min(buf.shape[0], i + len(x))
    seg = x[: j - i] * gain
    l = np.cos((pan + 1) * np.pi / 4)
    r = np.sin((pan + 1) * np.pi / 4)
    buf[i:j, 0] += seg * l * 1.4142
    buf[i:j, 1] += seg * r * 1.4142


# ---------- instruments ----------

def kick():
    n = int(0.42 * SR)
    t = np.arange(n) / SR
    f = 47 + 105 * np.exp(-t / 0.028)
    body = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t / 0.17)
    click = filt(rng.standard_normal(n), "highpass", 2500) * np.exp(-t / 0.0018) * 0.5
    knock = np.sin(2 * np.pi * 190 * t) * np.exp(-t / 0.022) * 0.35  # punch audible sur haut-parleur de téléphone
    x = np.tanh(2.4 * (body + click + knock)) / np.tanh(2.4)
    x[: int(0.0008 * SR)] *= np.linspace(0, 1, int(0.0008 * SR))
    return x


def hat(decay=0.032, bright=1.0):
    n = int((decay * 6) * SR)
    t = np.arange(n) / SR
    freqs = np.array([205.3, 304.4, 369.6, 522.7, 540.0, 800.0]) * 1.9
    metal = sum(signal.square(2 * np.pi * f * t + rng.uniform(0, 6.28)) for f in freqs) / 6
    x = 0.6 * metal + 0.5 * rng.standard_normal(n)
    x = filt(x, "bandpass", [6500 * bright, 15500], 2)
    return x * np.exp(-t / decay)


def rim():
    n = int(0.12 * SR)
    t = np.arange(n) / SR
    x = 0.8 * np.sin(2 * np.pi * 1720 * t) * np.exp(-t / 0.012)
    x += 0.6 * np.sin(2 * np.pi * 470 * t) * np.exp(-t / 0.018)
    x += filt(rng.standard_normal(n), "bandpass", [1800, 6000]) * np.exp(-t / 0.006) * 0.7
    return np.tanh(1.5 * x)


def clap():
    n = int(0.3 * SR)
    t = np.arange(n) / SR
    noise = filt(rng.standard_normal(n), "bandpass", [900, 3800])
    envl = np.zeros(n)
    for k, d in enumerate([0.0, 0.009, 0.019, 0.027]):
        i = int(d * SR)
        envl[i:] += np.exp(-(t[: n - i]) / (0.006 if k < 3 else 0.09)) * (0.8 if k < 3 else 1.0)
    return noise * envl * 0.9


def blip(f0, decay=0.04, drop=0.35):
    n = int(decay * 6 * SR)
    t = np.arange(n) / SR
    f = f0 * (1 - drop * (1 - np.exp(-t / 0.01)))
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t / decay)


def wood(f0=820):
    n = int(0.12 * SR)
    t = np.arange(n) / SR
    x = np.sin(2 * np.pi * f0 * t) + 0.5 * np.sin(2 * np.pi * f0 * 2.76 * t) * np.exp(-t / 0.008)
    return x * np.exp(-t / 0.022)


def bongo(f0=210):
    n = int(0.35 * SR)
    t = np.arange(n) / SR
    f = f0 * (1 + 0.25 * np.exp(-t / 0.012))
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t / 0.075)


def tick():
    n = int(0.01 * SR)
    x = np.zeros(n)
    x[0] = 1.0
    return filt(x, "highpass", 3000) * 3


def bassnote(freq, dur):
    n = int((dur + 0.05) * SR)
    t = np.arange(n) / SR
    ph = 2 * np.pi * freq * t
    x = np.sin(ph) + 0.45 * np.sin(2 * ph) + 0.25 * np.sin(3 * ph + 0.3) + 0.1 * np.sin(4 * ph)
    x = np.tanh(1.8 * x)
    amp = np.minimum(1, t / 0.004) * np.exp(-t / (dur * 0.55))
    amp[int(dur * SR):] *= np.linspace(1, 0, n - int(dur * SR))
    return filt(x * amp, "lowpass", 760, 2)


def saw(freq, t):
    return 2 * ((freq * t) % 1.0) - 1


def stab(freqs, decay=0.16, cutoff=1500):
    n = int(0.9 * SR)
    t = np.arange(n) / SR
    x = np.zeros(n)
    for f in freqs:
        x += saw(f * 1.003, t) + saw(f * 0.997, t + 0.0013)
    x /= len(freqs) * 2
    x = filt(x, "lowpass", cutoff, 2)
    x = filt(x, "highpass", 180, 2)
    return x * np.minimum(1, t / 0.003) * np.exp(-t / decay)


def pad(freqs, dur):
    n = int(dur * SR)
    t = np.arange(n) / SR
    x = np.zeros(n)
    for k, f in enumerate(freqs):
        for d in (0.996, 1.0, 1.004):
            x += saw(f * d, t + k * 0.01)
    x /= len(freqs) * 3
    # filtre qui respire lentement
    out = np.zeros(n)
    blk = 1024
    for i in range(0, n, blk):
        fc = 500 + 450 * (0.5 - 0.5 * np.cos(2 * np.pi * (i / SR) / (dur * 0.9)))
        out[i:i + blk] = signal.sosfilt(sos("lowpass", fc), x[i:i + blk])
    amp = np.minimum(1, t / (dur * 0.35)) * np.minimum(1, (dur - t) / (dur * 0.2))
    return out * amp


def riser(dur):
    n = int(dur * SR)
    noise = rng.standard_normal(n)
    out = np.zeros(n)
    blk = 512
    zi = None
    for i in range(0, n, blk):
        p = i / n
        fc = 300 * (20 ** p)
        s = sos("bandpass", [fc, min(fc * 2.2, 20000)])
        out[i:i + blk] = signal.sosfilt(s, noise[i:i + blk])
    return out * (np.linspace(0, 1, n) ** 2.2)


def reverb_ir(rt=1.8, pre=0.02):
    n = int(rt * 1.3 * SR)
    t = np.arange(n) / SR
    ir = np.zeros((n + int(pre * SR), 2))
    for c in range(2):
        nz = rng.standard_normal(n) * np.exp(-t * 6.9 / rt)
        nz = filt(nz, "lowpass", 5200)
        ir[int(pre * SR):, c] = nz
    return ir / np.sqrt(np.sum(ir ** 2) / 2)


def convolve_st(x, ir):
    out = np.zeros((x.shape[0] + ir.shape[0] - 1, 2))
    for c in range(2):
        out[:, c] = signal.fftconvolve(x[:, c], ir[:, c])
    return out[: x.shape[0]]


def delay_st(x, time, fb=0.42, cutoff=2600):
    d = int(time * SR)
    out = np.zeros_like(x)
    tap = x.copy()
    for k in range(1, 9):
        tap = filt(tap, "lowpass", cutoff, 1)
        shifted = np.zeros_like(x)
        if d * k >= x.shape[0]:
            break
        shifted[d * k:] = tap[: x.shape[0] - d * k]
        g = fb ** k
        if k % 2:  # ping-pong
            out[:, 0] += shifted[:, 1] * g
            out[:, 1] += shifted[:, 0] * g * 0.6
        else:
            out[:, 0] += shifted[:, 0] * g * 0.6
            out[:, 1] += shifted[:, 1] * g
    return out


# ---------- arrangement ----------

def compose(preset):
    sections = PRESETS[preset]
    bars = sum(b for _, b in sections)
    total = bars * BAR + 3.0
    N = int(total * SR)
    st = lambda: np.zeros((N, 2))
    K, B, H, P, S, FX, PAD = st(), st(), st(), st(), st(), st(), st()

    sec_of_bar = []
    for name, nb in sections:
        sec_of_bar += [name] * nb

    A1 = 55.0
    scale = {"A": 1.0, "C": 2 ** (3 / 12), "D": 2 ** (5 / 12), "E": 2 ** (7 / 12), "G": 2 ** (10 / 12)}
    bass_a = [(2, "A", 1, 0.11), (3, "A", 1, 0.09), (6, "C", 2, 0.1), (10, "A", 1, 0.11), (11, "E", 1, 0.08), (14, "G", 1, 0.12)]
    bass_b = [(2, "A", 1, 0.11), (5, "A", 2, 0.07), (7, "D", 1, 0.1), (10, "A", 1, 0.11), (13, "C", 2, 0.08), (14, "E", 1, 0.12)]
    chord = [110.0, 164.81, 196.0, 246.94, 261.63]  # La m9, voicing ouvert
    chord2 = [98.0, 146.83, 174.61, 220.0, 261.63]  # Sol / Fa maj7 colore la reprise

    kick_x, rim_x, clap_x = kick(), rim(), clap()
    hats_c = [hat(0.028, 1.0) for _ in range(4)]
    hat_o = hat(0.11, 0.9)
    perc_pool = [blip(1850), blip(2600, 0.03), wood(820), wood(1240), bongo(210), bongo(285), tick()]

    kick_times = []
    for bar in range(bars):
        sec = sec_of_bar[bar]
        first_of_sec = bar == 0 or sec_of_bar[bar - 1] != sec
        last_of_sec = bar == bars - 1 or sec_of_bar[bar + 1] != sec
        idx_in_sec = bar - sec_of_bar.index(sec)
        has_kick = sec not in ("break",) and not (sec == "outro" and idx_in_sec >= 3)
        full = sec in ("main", "peak", "main2")

        if has_kick:
            for b in range(4):
                if sec == "intro" and idx_in_sec < 2 and b % 2:
                    continue
                t = bar * BAR + b * BEAT
                place(K, kick_x, t, 0.95)
                kick_times.append(t)
        # hats : charleston ouverte sur le contretemps, fermées en doubles-croches
        if not (sec == "intro" and idx_in_sec < 1) and not (sec == "break" and idx_in_sec < 1):
            for step in range(16):
                t = t16(bar, step) + rng.normal(0, 0.0015)
                if step % 4 == 2 and sec != "intro":
                    place(H, hat_o, t, 0.32 if sec != "break" else 0.18, 0.12)
                elif step % 2 == 1 or (full and step % 4 == 0):
                    vel = (0.22 if step % 4 == 3 else 0.14) * rng.uniform(0.7, 1.0)
                    place(H, hats_c[step % 4], t, vel, -0.25)
        # rim et clap
        if sec in ("groove", "main", "peak", "main2") or (sec == "outro" and idx_in_sec < 2):
            for step in (4, 12):
                if sec == "groove" and idx_in_sec < 2:
                    break
                place(P, rim_x, t16(bar, step) + 0.004, 0.42, 0.18)
            if sec in ("peak", "main2"):
                place(P, clap_x, t16(bar, 12), 0.35, -0.05)
            if (bar % 2) == 1 and sec != "groove":
                place(P, rim_x, t16(bar, 15), 0.2, 0.4)
        # micro-percussions syncopées, renouvelées toutes les 2 mesures
        if sec in ("groove", "main", "peak", "main2", "break") and not (sec == "groove" and idx_in_sec < 4):
            prng = np.random.default_rng(1000 + (bar // 2) * 7 + (3 if sec == "peak" else 0))
            steps = prng.choice([1, 3, 5, 6, 7, 9, 11, 13, 14, 15], size=4 if sec != "break" else 2, replace=False)
            for s_ in steps:
                x = perc_pool[prng.integers(len(perc_pool))]
                place(P, x, t16(bar, int(s_)) + rng.normal(0, 0.002), prng.uniform(0.12, 0.26), prng.uniform(-0.7, 0.7))
        # basse roulante
        if sec in ("groove", "main", "peak", "main2") and not (sec == "groove" and idx_in_sec < 4):
            pat = bass_b if (bar % 4 == 3 or sec == "main2") else bass_a
            for step, note, octv, dur in pat:
                f = A1 * scale[note] * (2 if octv == 2 else 1)
                place(B, bassnote(f, dur), t16(bar, step), 0.55)
        # stabs : réponse sur le contretemps
        if sec in ("main", "peak", "main2", "outro") and (bar % 2 == 0 or sec == "peak"):
            ch = chord2 if (sec == "peak" and bar % 8 >= 4) else chord
            place(S, stab(ch, 0.15, 1300 if sec != "peak" else 1700), t16(bar, 6), 0.42)
            if sec == "peak" and bar % 2 == 1:
                place(S, stab(ch, 0.1, 1900), t16(bar, 14), 0.3)
        if sec == "outro" and last_of_sec:
            place(S, stab(chord, 0.6, 1100), t16(bar, 0), 0.5)
        # break : nappe + stab qui résonne, montée sur la dernière mesure
        if sec == "break" and first_of_sec:
            nb = dict(sections)["break"]
            place(PAD, pad(chord, nb * BAR), bar * BAR, 0.55)
            for k in range(nb):
                place(S, stab(chord, 0.25, 1000 + 300 * k), (bar + k) * BAR + 0.0, 0.5)
            place(FX, riser(BAR * 1.0), (bar + nb - 1) * BAR, 0.32)
        if sec == "main" and last_of_sec:
            place(FX, riser(BAR * 0.5), (bar + 0.5) * BAR, 0.16)

    # sidechain : tout ce qui n'est pas le kick respire avec lui
    duck = np.ones(N)
    dl = int(0.24 * SR)
    shape = 1 - 0.72 * np.exp(-np.arange(dl) / (0.075 * SR))
    for t in kick_times:
        i = int(t * SR)
        j = min(N, i + dl)
        duck[i:j] = np.minimum(duck[i:j], shape[: j - i])
    duck2 = duck[:, None]

    # filtre d'ouverture de l'intro sur le kick
    intro_end = sum(b for n, b in sections[:1]) * BAR
    ie = int(intro_end * SR)
    Ki = K[:ie].copy()
    out = np.zeros_like(Ki)
    blk = 1024
    for i in range(0, ie, blk):
        fc = 180 * (60 ** (i / ie))
        out[i:i + blk] = signal.sosfilt(sos("lowpass", min(fc, 18000)), Ki[i:i + blk], axis=0)
    K[:ie] = out

    ir = reverb_ir(1.9)
    ir_short = reverb_ir(0.7, 0.008)
    stab_wet = delay_st(S, 0.75 * BEAT, 0.46, 2400)
    sends = convolve_st(S * 0.55 + stab_wet * 0.4 + PAD * 0.5 + P * 0.18 + FX * 0.3, ir)
    room = convolve_st(H * 0.25 + P * 0.25, ir_short)

    # bruit de vinyle discret
    crackle = np.zeros((N, 2))
    nimp = int(total * 9)
    pos = rng.integers(0, N - 10, nimp)
    for c in range(2):
        crackle[pos, c] = rng.uniform(-1, 1, nimp) ** 3
    crackle = signal.sosfilt(sos("highpass", 1800), crackle, axis=0) * 0.05
    hiss = signal.sosfilt(sos("bandpass", [3000, 9000]), rng.standard_normal((N, 2)), axis=0) * 0.0025

    mix = (K * 0.9 + B * 0.7 * duck2 + H * 2.4 + P * 1.9 + S * 1.5 * duck2 + PAD * 2.2 * duck2 + FX * 1.1
           + stab_wet * 0.8 * duck2 + sends * 0.6 * duck2 + room * 0.5 + crackle * 1.5 + hiss)
    mix = signal.sosfilt(sos("highpass", 28), mix, axis=0)

    # compression de bus douce + saturation
    rms = np.sqrt(signal.sosfilt(sos("lowpass", 8), np.mean(mix ** 2, axis=1)).clip(1e-9))
    thr = 0.18
    gain = np.where(rms > thr, (thr / rms) ** (1 - 1 / 2.2), 1.0)
    mix *= gain[:, None]
    mix = np.tanh(1.25 * mix / np.max(np.abs(mix))) / np.tanh(1.25)
    # fondu de sortie
    fade = int(2.6 * SR)
    mix[-fade:] *= np.linspace(1, 0, fade)[:, None] ** 1.5
    mix *= 0.89 / np.max(np.abs(mix))

    grid = {"bpm": BPM, "beat": BEAT, "bar": BAR, "duration": total, "swing": SWING, "sections": []}
    t0 = 0.0
    for name, nb in sections:
        grid["sections"].append({"name": name, "bars": nb, "start": round(t0, 6), "end": round(t0 + nb * BAR, 6)})
        t0 += nb * BAR
    grid["music_end"] = round(t0, 6)
    return mix.astype(np.float32), grid


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="build/track.wav")
    ap.add_argument("--preset", default="reel", choices=sorted(PRESETS))
    a = ap.parse_args()
    mix, grid = compose(a.preset)
    sf.write(a.out, mix, SR, subtype="PCM_24")
    with open(a.out.rsplit(".", 1)[0] + ".grid.json", "w") as f:
        json.dump(grid, f, indent=1)
    print(f"{a.out}: {grid['duration']:.1f} s, {grid['bpm']} BPM, {len(grid['sections'])} sections")
