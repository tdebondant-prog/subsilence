#!/usr/bin/env python3
"""Morceau original rominimal (minimal roumaine) pour le montage Subsilence.

Groove hypnotique à 124 BPM : kick rond et profond, charleys et shaker très
shufflés, congas et rimshots en contretemps, clics en polyrythmie (tous les
3 doubles-croches), basse roulante qui glisse d'une note à l'autre, petites
voix hachées et accord dub avec long écho. Pas de montée façon EDM : le break
retire le kick et filtre la basse, puis le groove revient plein.

Tout est synthétisé (aucun sample) : libre de droits.
Même sortie que compose_track.py : WAV 48 kHz + grille rythmique JSON.

    python3 compose_rominimal.py --out build/track_rominimal.wav
"""
import argparse
import json

import numpy as np
from scipy import signal
import soundfile as sf

import compose_track as ct

SR = ct.SR
ct.BPM = 124.0
ct.BEAT = 60.0 / ct.BPM
ct.BAR = 4 * ct.BEAT
ct.S16 = ct.BEAT / 4
ct.SWING = 0.24  # shuffle marqué, typique du rominimal
BEAT, BAR = ct.BEAT, ct.BAR
rng = np.random.default_rng(1128)
filt, sos, place, t16 = ct.filt, ct.sos, ct.place, ct.t16

SECTIONS = [("intro", 4), ("groove", 8), ("main", 8), ("break", 4), ("peak", 12), ("outro", 4)]


def kick_round():
    n = int(0.5 * SR)
    t = np.arange(n) / SR
    f = 44 + 72 * np.exp(-t / 0.034)
    body = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t / 0.21)
    click = filt(rng.standard_normal(n), "highpass", 3000) * np.exp(-t / 0.0012) * 0.18
    knock = np.sin(2 * np.pi * 155 * t) * np.exp(-t / 0.02) * 0.22  # présence sur haut-parleur de téléphone
    x = np.tanh(1.7 * (body + click + knock)) / np.tanh(1.7)
    x[: int(0.001 * SR)] *= np.linspace(0, 1, int(0.001 * SR))
    return x


def shaker(decay=0.04):
    n = int(0.14 * SR)
    t = np.arange(n) / SR
    x = filt(rng.standard_normal(n), "bandpass", [4200, 11500], 2)
    return x * np.minimum(1, t / 0.007) * np.exp(-t / decay)


def conga(f0=190.0, decay=0.15, slap=False):
    n = int(0.45 * SR)
    t = np.arange(n) / SR
    f = f0 * (1 + 0.13 * np.exp(-t / 0.018))
    x = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t / decay)
    x += 0.3 * np.sin(2 * np.pi * np.cumsum(f * 2.27) / SR) * np.exp(-t / (decay * .3))
    x += filt(rng.standard_normal(n), "bandpass", [1500, 5200]) * np.exp(-t / .004) * (.6 if slap else .18)
    return np.tanh(1.2 * x)


def vox(f0=220.0, vowel="a", dur=0.085):
    """Petite voix hachée : source en dents de scie filtrée par les formants d'une voyelle."""
    form = {"a": [(730, 1), (1090, .5), (2440, .22)], "o": [(570, 1), (840, .45), (2410, .18)],
            "e": [(530, 1), (1840, .42), (2480, .2)], "u": [(300, 1), (870, .3), (2240, .12)]}[vowel]
    n = int((dur + .06) * SR)
    t = np.arange(n) / SR
    src = signal.sawtooth(2 * np.pi * f0 * t * (1 + .004 * np.sin(2 * np.pi * 5.5 * t)))
    x = sum(g * filt(src, "bandpass", [f * .92, f * 1.08], 2) for f, g in form)
    env = np.minimum(1, t / .006) * np.exp(-np.maximum(0, t - dur * .5) / (dur * .28))
    return x * env / 3


def glide_bass(freq, prev, dur):
    """Note de basse qui glisse depuis la note précédente (portamento), ronde et chaude."""
    n = int((dur + .06) * SR)
    t = np.arange(n) / SR
    f = freq * (prev / freq) ** np.exp(-t / .028) if prev else np.full(n, freq)
    ph = 2 * np.pi * np.cumsum(f) / SR
    x = np.sin(ph) + .42 * np.sin(2 * ph) + .18 * np.sin(3 * ph) + .06 * np.sin(4 * ph)
    x = np.tanh(1.6 * x)
    amp = np.minimum(1, t / .005) * np.clip((dur + .04 - t) / .04, 0, 1)
    return filt(x * amp, "lowpass", 620, 2)


def compose():
    bars = sum(b for _, b in SECTIONS)
    total = bars * BAR + 3.5
    N = int(total * SR)
    st = lambda: np.zeros((N, 2))
    K, B, H, SH, P, CG, VX, S, PAD = st(), st(), st(), st(), st(), st(), st(), st(), st()
    sec_of_bar = []
    for name, nb in SECTIONS:
        sec_of_bar += [name] * nb
    idx = lambda bar: bar - sec_of_bar.index(sec_of_bar[bar])

    kx = kick_round()
    hats = [ct.hat(.02, 1.1) for _ in range(4)]
    hat_o = ct.hat(.09, .95)
    shk = [shaker(.035), shaker(.05)]
    rimx = ct.rim()
    cg_lo, cg_hi, cg_slap = conga(165, .17), conga(235, .12), conga(235, .1, True)
    clk = [ct.tick(), ct.wood(1350), ct.blip(2900, .02, .2)]
    # basse en la mineur, phrases de 2 mesures : (double-croche, fréquence, durée en s)
    A1, C2, D2, E2, G1, E1 = 55.0, 65.41, 73.42, 82.41, 49.0, 41.2
    bass_p = [[(1, A1, .13), (3, A1, .1), (6, C2, .18), (9, A1, .1), (11, E1, .12), (14, G1, .16)],
              [(1, A1, .12), (4, A1, .1), (7, D2, .2), (10, C2, .12), (13, A1, .1), (15, E2, .08)]]
    bass_peak = [[(1, A1, .13), (3, C2, .1), (6, A1, .14), (8, E2, .1), (11, D2, .14), (14, C2, .16)],
                 [(1, A1, .12), (4, A1, .1), (6, G1, .12), (7, A1, .16), (10, C2, .12), (13, E2, .1), (15, D2, .08)]]
    conga_p = [(2, "lo"), (7, "hi"), (9, "lo"), (14, "hi"), (18, "lo"), (22, "slap"), (27, "lo"), (30, "hi")]
    vox_p = [(5, 220, "a"), (13, 196, "o"), (22, 220, "a"), (29, 247, "e")]
    chord = [110.0, 164.81, 196.0, 261.63, 293.66]  # la m11, voicing ouvert
    kick_times = []
    prev_f = None

    for bar in range(bars):
        sec = sec_of_bar[bar]
        k = idx(bar)
        last = bar == bars - 1 or sec_of_bar[bar + 1] != sec
        ph = bar % 2  # position dans la phrase de 2 mesures
        kick_on = sec not in ("break",) and not (sec == "outro" and k >= 3) and not (sec == "intro" and k == 0)
        if kick_on:
            for b in range(4):
                t = bar * BAR + b * BEAT
                place(K, kx, t, .95)
                kick_times.append(t)
        if sec == "break" and last:  # le kick revient sur le dernier temps, roulement de congas
            for s_ in (12, 13, 14, 15):
                place(CG, cg_lo if s_ % 2 else cg_hi, t16(bar, s_), .32 + .05 * (s_ - 12), .2)
        # shaker sur toutes les doubles-croches impaires, dès l'intro
        if not (sec == "outro" and k >= 3):
            for s_ in range(1, 16, 2):
                place(SH, shk[s_ // 2 % 2], t16(bar, s_) + rng.normal(0, .0015), rng.uniform(.18, .3), .35)
        # charleys : fermées en doubles-croches accentuées, ouverte sur le contretemps
        if sec != "intro" or k >= 2:
            for s_ in range(16):
                if sec == "outro" and k >= 2:
                    break
                acc = (.12, .06, .2, .08)[s_ % 4] * rng.uniform(.75, 1.0)
                if sec == "break":
                    acc *= .6
                place(H, hats[s_ % 4], t16(bar, s_) + rng.normal(0, .0012), acc, -.3)
                if s_ % 4 == 2 and sec not in ("intro",):
                    place(H, hat_o, t16(bar, s_), .16 if sec != "peak" else .22, .15)
        # rimshots syncopés
        if sec not in ("intro",) or k >= 2:
            for s_ in ((3, 10, 13) if ph == 0 else (6, 11, 15)):
                place(P, rimx, t16(bar, s_) + .003, .2, .25 if s_ % 2 else -.2)
        # congas
        if sec in ("groove", "main", "break", "peak") and not (sec == "groove" and k < 2):
            for s_, kind in conga_p:
                if s_ // 16 != ph:
                    continue
                x = {"lo": cg_lo, "hi": cg_hi, "slap": cg_slap}[kind]
                place(CG, x, t16(bar, s_ % 16) + rng.normal(0, .002), .34 if kind != "slap" else .26,
                      -.35 if kind == "lo" else .35)
        # clics en polyrythmie : toutes les 3 doubles-croches sur la phrase
        if sec in ("main", "peak", "break"):
            for s_ in range(0, 32, 3):
                if s_ // 16 != ph:
                    continue
                place(P, clk[(s_ // 3) % 3], t16(bar, s_ % 16), .14, ((s_ // 3) % 3 - 1) * .6)
        # basse roulante, glissée
        if sec in ("groove", "main", "peak", "break") or (sec == "outro" and k < 2):
            if not (sec == "groove" and k < 4):
                pat = (bass_peak if sec == "peak" else bass_p)[ph]
                for s_, f, d in pat:
                    place(B, glide_bass(f, prev_f, d), t16(bar, s_), .62 if sec != "break" else .42)
                    prev_f = f
        # petites voix hachées
        if sec in ("main", "break", "peak"):
            for s_, f, v in vox_p:
                if s_ // 16 != ph or (sec == "main" and k < 2):
                    continue
                place(VX, vox(f, v), t16(bar, s_ % 16), .5, .3 if s_ % 2 else -.3)
        # accord dub, rare, avec long écho
        if (sec in ("main", "peak") and bar % 4 == 0) or (sec == "break" and k == 0) or (sec == "outro" and last):
            place(S, ct.stab(chord, .22 if not last else .5, 1100), t16(bar, 6 if not last else 0), .5)
        # nappe sombre sur le break
        if sec == "break" and k == 0:
            nb = dict(SECTIONS)["break"]
            place(PAD, ct.pad(chord, nb * BAR), bar * BAR, .5)

    # sidechain doux
    duck = np.ones(N)
    dl = int(.26 * SR)
    shape = 1 - .5 * np.exp(-np.arange(dl) / (.08 * SR))
    for t in kick_times:
        i = int(t * SR)
        j = min(N, i + dl)
        duck[i:j] = np.minimum(duck[i:j], shape[: j - i])
    d2 = duck[:, None]

    # basse filtrée pendant le break, kick filtré à l'entrée de l'intro
    br = next(s for s in ct_sections(SECTIONS) if s["name"] == "break")
    a_, b_ = int(br["start"] * SR), int(br["end"] * SR)
    B[a_:b_] = signal.sosfilt(sos("lowpass", 170), B[a_:b_], axis=0)
    ie = int(SECTIONS[0][1] * BAR * SR)
    blk = 1024
    for i in range(0, ie, blk):
        fc = 140 * (80 ** (i / ie))
        K[i:i + blk] = signal.sosfilt(sos("lowpass", min(fc, 18000)), K[i:i + blk], axis=0)

    ir = ct.reverb_ir(2.2)
    ir_room = ct.reverb_ir(.6, .006)
    dub = ct.delay_st(S + VX * .7, .75 * BEAT, .55, 2000)  # écho pointé, long
    vx_echo = ct.delay_st(VX, .5 * BEAT, .35, 3200)
    sends = ct.convolve_st(S * .5 + dub * .5 + PAD * .6 + VX * .3 + CG * .12, ir)
    room = ct.convolve_st(H * .2 + SH * .2 + P * .3 + CG * .25, ir_room)

    crackle = np.zeros((N, 2))
    nimp = int(total * 14)
    pos = rng.integers(0, N - 10, nimp)
    for c in range(2):
        crackle[pos, c] = rng.uniform(-1, 1, nimp) ** 3
    crackle = signal.sosfilt(sos("highpass", 1500), crackle, axis=0) * .08
    hiss = signal.sosfilt(sos("bandpass", [2500, 8000]), rng.standard_normal((N, 2)), axis=0) * .003

    mix = (K * .8 + B * .7 * d2 + H * 2.6 + SH * 1.9 + P * 2.4 + CG * 2.8 + VX * 2.6 * d2 + vx_echo * 1.1 * d2
           + S * 1.8 * d2 + dub * 1.3 * d2 + PAD * 2.0 * d2 + sends * .7 * d2 + room * .6 + crackle + hiss)
    mix = signal.sosfilt(sos("highpass", 28), mix, axis=0)
    rms = np.sqrt(signal.sosfilt(sos("lowpass", 8), np.mean(mix ** 2, axis=1)).clip(1e-9))
    thr = .18
    gain = np.where(rms > thr, (thr / rms) ** (1 - 1 / 2.2), 1.0)
    mix *= gain[:, None]
    mix = np.tanh(1.2 * mix / np.max(np.abs(mix))) / np.tanh(1.2)
    fade = int(3.0 * SR)
    mix[-fade:] *= np.linspace(1, 0, fade)[:, None] ** 1.5
    mix *= .89 / np.max(np.abs(mix))

    grid = {"bpm": ct.BPM, "beat": BEAT, "bar": BAR, "duration": total, "swing": ct.SWING,
            "style": "rominimal", "sections": ct_sections(SECTIONS)}
    grid["music_end"] = grid["sections"][-1]["end"]
    return mix.astype(np.float32), grid


def ct_sections(secs):
    out, t0 = [], 0.0
    for name, nb in secs:
        out.append({"name": name, "bars": nb, "start": round(t0, 6), "end": round(t0 + nb * BAR, 6)})
        t0 += nb * BAR
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="build/track_rominimal.wav")
    a = ap.parse_args()
    mix, grid = compose()
    sf.write(a.out, mix, SR, subtype="PCM_24")
    with open(a.out.rsplit(".", 1)[0] + ".grid.json", "w") as f:
        json.dump(grid, f, indent=1)
    print(f"{a.out}: {grid['duration']:.1f} s, {grid['bpm']} BPM, swing {ct.SWING}")
