#!/usr/bin/env python3
"""Morceau original deep minimal house pour le montage Subsilence.

Dans l'esprit des productions minimal house groovy et soignées (référence
donnée : Traumer), sans reprendre aucun morceau existant : 125 BPM, kick
punchy, claps sur 2 et 4 avec ghost notes, basse rebondissante en octaves,
accords de piano électrique syncopés en accroche (la m9 / fa maj9),
charleys shufflées, shaker, congas, petites voix hachées, break avec nappe,
roulement de claps et retour du groove.

Tout est synthétisé (aucun sample) : libre de droits.
Même sortie que compose_track.py : WAV 48 kHz + grille rythmique JSON.

    python3 compose_deep.py --out build/track_deep.wav
"""
import argparse
import json

import numpy as np
from scipy import signal
import soundfile as sf

import compose_track as ct
import compose_rominimal as rm  # instruments partagés (shaker, congas, voix, basse glissée)

SR = ct.SR
BPM = 125.0
BEAT = 60.0 / BPM
BAR = 4 * BEAT
ct.BPM, ct.BEAT, ct.BAR, ct.S16, ct.SWING = BPM, BEAT, BAR, BEAT / 4, 0.17
rng = np.random.default_rng(2511)
filt, sos, place, t16 = ct.filt, ct.sos, ct.place, ct.t16

SECTIONS = [("intro", 4), ("groove", 8), ("main", 8), ("break", 4), ("peak", 12), ("outro", 4)]


def kick_punch():
    n = int(.42 * SR)
    t = np.arange(n) / SR
    f = 47 + 110 * np.exp(-t / .026)
    body = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t / .17)
    click = filt(rng.standard_normal(n), "highpass", 2500) * np.exp(-t / .0016) * .4
    knock = np.sin(2 * np.pi * 175 * t) * np.exp(-t / .022) * .38
    x = np.tanh(2.2 * (body + click + knock)) / np.tanh(2.2)
    x[: int(.0008 * SR)] *= np.linspace(0, 1, int(.0008 * SR))
    return x


def clap_snare():
    """Clap épais, doublé d'une caisse claire courte."""
    c = ct.clap()
    n = len(c)
    t = np.arange(n) / SR
    sn = filt(rng.standard_normal(n), "bandpass", [1800, 7500]) * np.exp(-t / .045) * .5
    sn += np.sin(2 * np.pi * 205 * t) * np.exp(-t / .03) * .35
    return np.tanh(1.3 * (c + sn))


def rhodes(freqs, dur=.22, bright=1.0):
    """Piano électrique en synthèse FM : attaque de lame, corps rond, légère décroissance."""
    n = int((dur + .7) * SR)
    t = np.arange(n) / SR
    x = np.zeros(n)
    for k, f in enumerate(freqs):
        idx = (1.8 * bright) * np.exp(-t / .09) + .35
        car = np.sin(2 * np.pi * f * t + idx * np.sin(2 * np.pi * f * t + k))
        tine = .12 * np.sin(2 * np.pi * f * 13.9 * t) * np.exp(-t / .008)
        x += car + tine
    x /= len(freqs)
    env = np.minimum(1, t / .003) * np.exp(-t / .9) * np.clip((dur + .18 - t) / .18, 0, 1)
    trem = 1 + .06 * np.sin(2 * np.pi * 4.8 * t)
    return filt(x * env * trem, "lowpass", 4200 * bright)


def bounce_bass(freq, prev, dur):
    """Basse rebondissante : glissé très court, filtre qui s'ouvre sur l'attaque."""
    n = int((dur + .05) * SR)
    t = np.arange(n) / SR
    f = freq * (prev / freq) ** np.exp(-t / .012) if prev else np.full(n, freq)
    ph = 2 * np.pi * np.cumsum(f) / SR
    saw = signal.sawtooth(ph)
    x = .7 * np.sin(ph) + .45 * saw
    out = np.zeros(n)
    blk = 256
    for i in range(0, n, blk):
        fc = 280 + 900 * np.exp(-(i / SR) / .05)
        out[i:i + blk] = signal.sosfilt(sos("lowpass", fc), x[i:i + blk])
    amp = np.minimum(1, t / .004) * np.clip((dur + .03 - t) / .03, 0, 1)
    return np.tanh(1.5 * out * amp)


def sections():
    out, t0 = [], 0.0
    for name, nb in SECTIONS:
        out.append({"name": name, "bars": nb, "start": round(t0, 6), "end": round(t0 + nb * BAR, 6)})
        t0 += nb * BAR
    return out


def compose():
    bars = sum(b for _, b in SECTIONS)
    total = bars * BAR + 3.5
    N = int(total * SR)
    st = lambda: np.zeros((N, 2))
    K, B, H, SH, CL, P, CG, VX, KEYS, PAD, FX = (st() for _ in range(11))
    sec_of_bar = []
    for name, nb in SECTIONS:
        sec_of_bar += [name] * nb
    idx = lambda bar: bar - sec_of_bar.index(sec_of_bar[bar])

    kx, clx = kick_punch(), clap_snare()
    hats = [ct.hat(.022, 1.05) for _ in range(4)]
    hat_o = ct.hat(.1, .95)
    shk = [rm.shaker(.03), rm.shaker(.045)]
    rimx = ct.rim()
    cg_lo, cg_hi = rm.conga(170, .15), rm.conga(240, .11)
    A1, A2, C2, C3, D2, E2, G1, F1, F2 = 55.0, 110.0, 65.41, 130.81, 73.42, 82.41, 49.0, 43.65, 87.31
    # basse : deux mesures sur la m9 puis deux sur fa maj9
    bass_am = [[(2, A1, .11), (3, A2, .06), (7, A1, .1), (10, C2, .12), (11, C3, .06), (14, E2, .12)],
               [(2, A1, .11), (3, A2, .06), (6, G1, .1), (9, A1, .12), (12, D2, .1), (14, C2, .08), (15, C3, .05)]]
    bass_f = [[(2, F1, .11), (3, F2, .06), (7, F1, .1), (10, A1, .12), (11, A2, .06), (14, C2, .12)],
              [(2, F1, .11), (3, F2, .06), (6, G1, .1), (9, A1, .12), (12, C2, .1), (14, E2, .08), (15, G1, .05)]]
    am9 = [220.0, 261.63, 329.63, 392.0, 493.88]
    fmaj9 = [174.61, 220.0, 261.63, 329.63, 392.0]
    keys_rhythm = [[(3, .2), (6, .16), (10, .24), (13, .14)], [(2, .18), (6, .16), (11, .3)]]
    vox_p = [(5, 220, "a"), (13, 196, "o"), (21, 261.63, "e"), (29, 220, "a")]
    kick_times = []
    prev_f = None

    for bar in range(bars):
        sec = sec_of_bar[bar]
        k = idx(bar)
        last = bar == bars - 1 or sec_of_bar[bar + 1] != sec
        ph = bar % 2
        harm = (bar // 2) % 2  # la m9 / fa maj9, deux mesures chacun
        kick_on = sec != "break" and not (sec == "outro" and k >= 3)
        if kick_on:
            for b in range(4):
                if sec == "intro" and k < 2 and b % 2:
                    continue
                t = bar * BAR + b * BEAT
                place(K, kx, t, .95)
                kick_times.append(t)
        # claps sur 2 et 4, ghost notes
        if sec in ("groove", "main", "peak") and not (sec == "groove" and k < 2) or (sec == "outro" and k < 2):
            for s_ in (4, 12):
                place(CL, clx, t16(bar, s_), .55, .05)
            if ph == 1 and sec != "groove":
                place(CL, clx, t16(bar, 15), .16, -.3)
        if sec == "break" and last:  # roulement de claps qui ramène le groove
            for j, s_ in enumerate(range(8, 16)):
                place(CL, clx, t16(bar, s_), .12 + .05 * j, (-1) ** j * .2)
            place(FX, ct.riser(BAR), bar * BAR, .22)
        # charleys et shaker
        if sec != "intro" or k >= 1:
            for s_ in range(16):
                if sec == "outro" and k >= 3:
                    break
                acc = (.11, .05, .18, .07)[s_ % 4] * rng.uniform(.75, 1)
                if sec == "break":
                    acc *= .5
                place(H, hats[s_ % 4], t16(bar, s_) + rng.normal(0, .001), acc, -.3)
                if s_ % 4 == 2 and sec not in ("intro", "break"):
                    place(H, hat_o, t16(bar, s_), .26, .15)
        if sec in ("main", "peak", "break"):
            for s_ in range(1, 16, 2):
                place(SH, shk[s_ // 2 % 2], t16(bar, s_), rng.uniform(.14, .22), .35)
        # rimshots et congas, plus légers que dans le rominimal
        if sec in ("main", "peak"):
            for s_ in ((7, 13) if ph == 0 else (3, 10)):
                place(P, rimx, t16(bar, s_), .16, .3)
            for s_, kind in ((2, "lo"), (9, "hi"), (14, "lo")) if ph == 0 else ((6, "hi"), (11, "lo")):
                place(CG, cg_lo if kind == "lo" else cg_hi, t16(bar, s_), .24, -.35 if kind == "lo" else .35)
        # basse
        if sec in ("groove", "main", "peak") and not (sec == "groove" and k < 4) or (sec == "outro" and k < 2):
            for s_, f, d in (bass_f if harm else bass_am)[ph]:
                place(B, bounce_bass(f, prev_f, d), t16(bar, s_), .6)
                prev_f = f
        # accords de piano électrique, l'accroche
        chord = fmaj9 if harm else am9
        if sec in ("main", "peak") or (sec == "groove" and k >= 4) or (sec == "outro" and k < 2):
            for s_, d in keys_rhythm[ph]:
                place(KEYS, rhodes(chord, d, 1.1 if sec == "peak" else .9), t16(bar, s_), .5,
                      .25 if s_ % 2 else -.25)
        if sec == "break":  # accords tenus, filtrés
            place(KEYS, rhodes(chord, BAR * .9, .6), bar * BAR, .45)
            if k == 0:
                place(PAD, ct.pad(am9, len([b for b in sec_of_bar if b == "break"]) * BAR), bar * BAR, .4)
        if sec == "intro" and k >= 2:
            place(KEYS, rhodes(am9, BAR * .8, .5), bar * BAR, .28)
        # voix hachées
        if sec in ("main", "peak") and not (sec == "main" and k < 4):
            for s_, f, v in vox_p:
                if s_ // 16 != ph:
                    continue
                place(VX, rm.vox(f, v), t16(bar, s_ % 16), .45, .3 if s_ % 2 else -.3)
        if sec == "outro" and last:
            place(KEYS, rhodes(am9, 1.6, .7), bar * BAR, .55)

    duck = np.ones(N)
    dl = int(.24 * SR)
    shape = 1 - .62 * np.exp(-np.arange(dl) / (.07 * SR))
    for t in kick_times:
        i = int(t * SR)
        j = min(N, i + dl)
        duck[i:j] = np.minimum(duck[i:j], shape[: j - i])
    d2 = duck[:, None]

    ie = int(SECTIONS[0][1] * BAR * SR)
    for i in range(0, ie, 1024):
        fc = 160 * (70 ** (i / ie))
        K[i:i + 1024] = signal.sosfilt(sos("lowpass", min(fc, 18000)), K[i:i + 1024], axis=0)

    ir = ct.reverb_ir(1.8)
    ir_room = ct.reverb_ir(.5, .006)
    keys_echo = ct.delay_st(KEYS * .6 + VX, .75 * BEAT, .38, 2800)
    sends = ct.convolve_st(KEYS * .35 + PAD * .6 + VX * .3 + CL * .15 + FX * .3, ir)
    room = ct.convolve_st(H * .2 + SH * .2 + P * .3 + CG * .25 + CL * .2, ir_room)

    crackle = np.zeros((N, 2))
    nimp = int(total * 8)
    pos = rng.integers(0, N - 10, nimp)
    for c in range(2):
        crackle[pos, c] = rng.uniform(-1, 1, nimp) ** 3
    crackle = signal.sosfilt(sos("highpass", 1600), crackle, axis=0) * .05

    mix = (K * .85 + B * .7 * d2 + H * 2.4 + SH * 1.6 + CL * 1.3 + P * 2.0 + CG * 2.0 + VX * 2.0 * d2
           + KEYS * 2.2 * d2 + keys_echo * .8 * d2 + PAD * 1.8 * d2 + FX * 1.0 + sends * .55 * d2
           + room * .5 + crackle)
    mix = signal.sosfilt(sos("highpass", 28), mix, axis=0)
    rms = np.sqrt(signal.sosfilt(sos("lowpass", 8), np.mean(mix ** 2, axis=1)).clip(1e-9))
    thr = .18
    gain = np.where(rms > thr, (thr / rms) ** (1 - 1 / 2.4), 1.0)
    mix *= gain[:, None]
    mix = np.tanh(1.25 * mix / np.max(np.abs(mix))) / np.tanh(1.25)
    fade = int(3.0 * SR)
    mix[-fade:] *= np.linspace(1, 0, fade)[:, None] ** 1.5
    mix *= .89 / np.max(np.abs(mix))
    grid = {"bpm": BPM, "beat": BEAT, "bar": BAR, "duration": total, "swing": ct.SWING, "style": "deep",
            "sections": sections()}
    grid["music_end"] = grid["sections"][-1]["end"]
    return mix.astype(np.float32), grid


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="build/track_deep.wav")
    a = ap.parse_args()
    mix, grid = compose()
    sf.write(a.out, mix, SR, subtype="PCM_24")
    with open(a.out.rsplit(".", 1)[0] + ".grid.json", "w") as f:
        json.dump(grid, f, indent=1)
    print(f"{a.out}: {grid['duration']:.1f} s, {BPM} BPM")
