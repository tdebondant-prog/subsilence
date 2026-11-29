#!/usr/bin/env python3
"""Montage Subsilence : choisit les plans, les cale sur le temps et rend la vidéo.

Le morceau (original ou fourni) donne une grille de mesures découpée en
sections (intro, groove, main, break, peak, outro). Chaque section a sa
façon de couper :
  intro   plans longs ralentis, presque noir et blanc, logo
  groove  une coupe par mesure, puis par demi-mesure
  main    une coupe tous les deux temps, saccades en fin de phrase
  break   ralenti noir et blanc sur les DJ, la tension monte
  peak    flash au drop, coupes sur chaque temps, saccades et zooms
  outro   on ralentit, carton de fin avec le line-up et les remerciements
Les DJ ont chacun leur chapitre, dans l'ordre de la nuit, avec leur nom à
l'écran au début de leur passage (line-up et horaires de la page de dépôt).

    python3 edit.py --analysis build/analysis.json --footage footage \
        --grid build/track.grid.json --music build/track.wav \
        --brief brief.json [--tags tags.json] --out build/subsilence_reel.mp4
"""
import argparse
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timedelta

import numpy as np
import cv2
from PIL import Image, ImageDraw, ImageFont, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
FONTS = os.path.join(HERE, "fonts")
FPS = 30
NEON, LAMP, INK = (255, 75, 58), (255, 180, 106), (243, 220, 208)
MARGIN = 1.12  # marge de cadre pour les zooms

# motifs de coupe par phrase de 2 mesures (8 temps). Nombre = plan de n temps,
# "S1"/"S2" = saccade (le même fragment répété) sur 1 ou 2 temps.
PATTERNS = {
    "intro": [[4, 4]],
    "groove": [[4, 4], [4, 4], [4, 2, 2], [2, 2, 2, 1, 1]],
    "main": [[2, 2, 2, 2], [2, 1, 1, 2, 2], [2, 2, 2, 2], [2, 2, 1, 1, "S2"]],
    "main2": [[2, 1, 1, 2, 2], [2, 2, 1, 1, "S2"]],
    "break": [[8], [4, 2, 1, "S1"]],
    "peak": [[1, 1, 2, 1, 1, 2], [1, 1, 1, 1, 2, "S2"], [2, 1, 1, 2, 1, 1],
             [1, 1, 1, 1, 1, 1, "S2"], [2, 2, 1, 1, 2], [1, 1, 1, 1, .5, .5, .5, .5, "S2"]],
    "outro": [[4, 4], [8]],
}
STUTTER = {"S1": [.25] * 4, "S2": [.5, .5, .25, .25, .25, .25]}
SPEED = {"intro": .7, "break": .5, "outro": .75}
LOOK = {"intro": "mono_soft", "groove": "warm", "main": "warm", "main2": "warm", "break": "mono",
        "peak": "punch", "outro": "warm"}


# ---------------------------------------------------------------- musique

def load_grid(path):
    g = json.load(open(path))
    g.setdefault("offset", 0.0)
    return g


def estimate_grid(audio, preset):
    """Grille rythmique d'un morceau fourni (DJ) : tempo, premier temps, extrait."""
    from compose_track import PRESETS
    sr = 22050
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", audio, "-ac", "1", "-ar", str(sr), "-f", "f32le", "-"],
                         capture_output=True, check=True).stdout
    x = np.frombuffer(raw, np.float32)
    hop, n = 512, 2048
    frames = np.lib.stride_tricks.sliding_window_view(x, n)[::hop] * np.hanning(n)
    S = np.abs(np.fft.rfft(frames, axis=1))
    f = np.fft.rfftfreq(n, 1 / sr)
    low = np.log1p(S[:, (f > 35) & (f < 160)].sum(1))
    full = np.log1p(S).sum(1)
    onset = np.maximum(0, np.diff(low, prepend=low[0])) + 0.3 * np.maximum(0, np.diff(full, prepend=full[0])) / 50
    onset -= onset.mean()
    fr = sr / hop
    best = (0, 0)
    for bpm in np.arange(112, 136.01, 0.05):
        lag = 60 / bpm * fr
        sc = sum(np.dot(onset[: -int(lag * k) or None], onset[int(lag * k):]) for k in (1, 2, 4))
        if sc > best[0]:
            best = (sc, bpm)
    bpm = round(best[1], 2)
    beat = 60 / bpm
    phases = np.linspace(0, beat, 48, endpoint=False)
    t_on = np.arange(len(onset)) / fr
    ph_sc = [onset[np.clip(np.round((np.arange(ph, t_on[-1], beat)) * fr).astype(int), 0, len(onset) - 1)].sum()
             for ph in phases]
    first = phases[int(np.argmax(ph_sc))]
    secs = PRESETS[preset]
    bars = sum(b for _, b in secs)
    need = bars * 4 * beat + 3
    rms = np.sqrt(np.convolve(x ** 2, np.ones(sr) / sr, mode="same"))[::sr // 10]
    start, best_e = first, -1
    t = first
    while t + need < len(x) / sr:
        e = rms[int(t * 10): int((t + need) * 10)].mean()
        if e > best_e:
            best_e, start = e, t
        t += 8 * 4 * beat  # phrases de 8 mesures
    g = {"bpm": bpm, "beat": beat, "bar": 4 * beat, "duration": need, "offset": start, "sections": []}
    t0 = 0.0
    for name, nb in secs:
        g["sections"].append({"name": name, "bars": nb, "start": t0, "end": t0 + nb * 4 * beat})
        t0 += nb * 4 * beat
    g["music_end"] = t0
    print(f"morceau fourni : {bpm} BPM, extrait à partir de {start:.1f} s")
    return g


# ---------------------------------------------------------------- line-up et heures

NAME_TS = re.compile(r"(20\d\d)(\d\d)(\d\d)[_\-\s]?(\d\d)(\d\d)(\d\d)")


def local_dt(clip, tz_offset_h):
    m = NAME_TS.search(clip["file"])
    if m:
        return datetime(*map(int, m.groups()))
    ct = clip.get("creation_time") or ""
    if ct[:4].isdigit() and not ct.startswith("1970"):  # heure de prise de vue (UTC) inscrite par le téléphone
        return datetime.strptime(ct[:19], "%Y-%m-%dT%H:%M:%S") + timedelta(hours=tz_offset_h)
    if clip.get("capturedMs"):
        return datetime.utcfromtimestamp(clip["capturedMs"] / 1000) + timedelta(hours=tz_offset_h)
    return None


def parse_lineup(brief):
    w0 = brief.get("w0") or ""
    try:
        base = datetime.strptime(w0, "%Y-%m-%dT%H:%M")
    except ValueError:
        base = None
    out = []
    for r in brief.get("lineup", []):
        dj = (r.get("dj") or "").strip()
        if not dj:
            continue
        item = {"dj": dj, "start": r.get("start") or "", "end": r.get("end") or "", "label": r.get("label")}
        if base and item["start"] and item["end"]:
            def at(hm):
                h, m = map(int, hm.split(":"))
                d = base.replace(hour=h, minute=m)
                return d + timedelta(days=1) if d < base - timedelta(hours=1) else d
            s, e = at(item["start"]), at(item["end"])
            if e <= s:
                e += timedelta(days=1)
            item["s"], item["e"] = s, e
        out.append(item)
    return out


def assign(clips, lineup, tags, tz):
    for c in clips:
        c["dt"] = local_dt(c, tz)
        t = tags.get(c["file"], {})
        c["dj"] = t.get("dj")
        c["type"] = t.get("type", "")
        c["hero"] = bool(t.get("hero"))
        c["fit"] = bool(t.get("fit"))
        c["pref"] = t.get("windows", [])
        c["prefer"] = t.get("prefer", [])
        c["avoid"] = t.get("avoid", [])
        c["excl"] = t.get("exclude", [])
        if c["dj"] is None and c["dt"]:
            for r in lineup:
                if "s" in r and r["s"] <= c["dt"] < r["e"]:
                    c["dj"] = r["dj"]
    times = [c["dt"] for c in clips if c["dt"]]
    t0, t1 = (min(times), max(times)) if times else (None, None)
    for c in clips:
        span = (t1 - t0).total_seconds() if t0 and t1 and t1 > t0 else 1
        c["tf"] = (c["dt"] - t0).total_seconds() / span if c["dt"] and t0 else 0.5


# ---------------------------------------------------------------- plan de coupe

def plan(grid):
    beat = grid["beat"]
    slots = []
    for sec in grid["sections"]:
        pats = PATTERNS.get(sec["name"], PATTERNS["main"])
        t = sec["start"]
        nphr = int(round(sec["bars"] / 2))
        for p in range(nphr):
            for el in pats[p % len(pats)]:
                if isinstance(el, str):
                    units = STUTTER[el]
                    d = sum(units) * beat
                    slots.append({"t0": t, "t1": t + d, "sec": sec["name"], "stutter": [u * beat for u in units]})
                else:
                    d = el * beat
                    slots.append({"t0": t, "t1": t + d, "sec": sec["name"]})
                t += d
    # le dernier plan de l'outro tient jusqu'à la fin du fondu
    slots[-1]["t1"] = grid["duration"]
    for s in slots:
        s["speed"] = SPEED.get(s["sec"], 1.0)
        s["look"] = LOOK.get(s["sec"], "warm")
    by = {s["name"]: s for s in grid["sections"]}
    fx = []
    if "groove" in by:
        fx.append(("flash", by["groove"]["start"], .6))
    if "peak" in by:
        fx.append(("flash", by["peak"]["start"], 1.0))
    if "break" in by:
        fx.append(("dip", by["break"]["start"], 1.0))
    return slots, fx


def chapters(grid, lineup, clips, beat):
    secs = {s["name"]: s for s in grid["sections"]}
    first = secs.get("groove", grid["sections"][0])
    last = secs.get("peak", grid["sections"][-1])
    a, b = first["start"], last["end"]
    have = {c["dj"] for c in clips if c["dj"]}
    djs = [r for r in lineup if r["dj"] in have]
    if not djs:
        return []
    bar = 4 * beat
    nb = int(round((b - a) / bar))
    maxn = max(1, nb // 4)
    if len(djs) > maxn:  # trop de DJ pour la durée : on garde ceux qui ont le plus de vidéos
        cnt = {d["dj"]: sum(c["dj"] == d["dj"] for c in clips) for d in djs}
        keep = sorted(djs, key=lambda d: -cnt[d["dj"]])[:maxn]
        djs = [d for d in djs if d in keep]
        print(f"note : {len(lineup)} DJ pour {nb} mesures, chapitres pour {len(djs)} d'entre eux")
    # durée de chaque chapitre selon la matière filmée (racine du nombre de vidéos), en phrases de 2 mesures,
    # calée sur les débuts de section quand une frontière tombe à moins de 2 mesures
    cnt = [max(1, sum(c["dj"] == d["dj"] for c in clips)) ** .5 for d in djs]
    cum = np.concatenate([[0], np.cumsum(cnt)]) / sum(cnt) * nb
    bounds = sorted({int(round((sec["start"] - a) / bar)) for sec in grid["sections"] if a <= sec["start"] <= b})
    edges = [0]
    for k in range(1, len(djs)):
        e = int(round(cum[k] / 2)) * 2
        near = [x for x in bounds if abs(x - cum[k]) <= 2]
        if near:
            e = min(near, key=lambda x: abs(x - cum[k]))
        edges.append(min(max(e, edges[-1] + 4), nb - 4 * (len(djs) - k)))
    edges.append(nb)
    out = []
    for k, d in enumerate(djs):
        # label au-dessus du nom : celui du brief s'il est donné (même vide), sinon les horaires du set
        label = d["label"] if d.get("label") is not None else (
            f"{d['start']} — {d['end']}" if d.get("start") and d.get("end") else "")
        out.append({"dj": d["dj"], "t0": a + edges[k] * bar, "t1": a + edges[k + 1] * bar, "label": label})
    return out


# ---------------------------------------------------------------- choix des plans

def choose(slots, clips, chaps, seed, afps):
    rng = np.random.default_rng(seed)
    used = {c["file"]: [] for c in clips}
    uses = {c["file"]: 0 for c in clips}
    prev = None
    q = {c["file"]: np.array(c["q"]) for c in clips}
    mot = {c["file"]: np.array(c["motion"]) for c in clips}
    for s in slots:
        mid = (s["t0"] + s["t1"]) / 2
        ch = next((c for c in chaps if c["t0"] <= mid < c["t1"]), None)
        first_of_ch = ch is not None and abs(s["t0"] - ch["t0"]) < 1e-6
        if ch:
            tau = (mid - ch["t0"]) / (ch["t1"] - ch["t0"])
            pool_tf = [c["tf"] for c in clips if c["dj"] == ch["dj"]]
            target = min(pool_tf) + tau * (max(pool_tf) - min(pool_tf)) if pool_tf else 0.5
        else:
            target = 0.0 if s["sec"] == "intro" else 1.0 if s["sec"] == "outro" else 0.5
        dur = (s["stutter"][0] if "stutter" in s else s["t1"] - s["t0"]) * s["speed"]
        if "stutter" in s:
            dur = max(dur, .5)
        L = max(2, int(np.ceil(dur * afps)))
        best = None
        for c in clips:
            n = len(q[c["file"]])
            lo, hi = int(.3 * afps), n - int(.2 * afps) - L
            if hi < lo:
                lo, hi = 0, n - L
            if hi < lo:
                continue
            cs = np.concatenate([[0], np.cumsum(q[c["file"]])])
            starts = np.arange(lo, hi + 1)
            sc = (cs[starts + L] - cs[starts]) / L
            if s["sec"] == "peak" or "stutter" in s:
                cm = np.concatenate([[0], np.cumsum(np.minimum(mot[c["file"]] / 12, 1.5))])
                sc = sc + .25 * (cm[starts + L] - cm[starts]) / L
            for a, b in used[c["file"]]:
                sc = np.where((starts < b) & (starts + L > a), sc - 2.5, sc)
            for a, b in c["excl"]:  # passages gâchés (main devant l'objectif, coup de téléphone)
                sc = np.where((starts < b * afps) & (starts + L > a * afps), sc - 3, sc)
            for a, b in c["pref"]:
                sc = np.where((starts >= a * afps) & (starts + L <= b * afps), sc + .6, sc)
            k = int(np.argmax(sc))
            v = sc[k]
            if ch:
                v += 1.6 if c["dj"] == ch["dj"] else (-1.2 if c["dj"] else -.4)
                if first_of_ch and c["type"] == "booth" and c["dj"] == ch["dj"]:
                    v += 1.5
            elif s["sec"] in ("intro", "outro") and c["type"] in ("detail", "light", "wide", "crowd"):
                v += .4
            if c["hero"] and s["sec"] in ("intro", "break", "outro"):
                v += .8
            if s["sec"] in c["prefer"]:
                v += 1.0
            if s["sec"] in c["avoid"]:
                v -= 2.0
            v -= .9 * abs(c["tf"] - target)
            v -= .7 * uses[c["file"]]
            if prev == c["file"]:
                v -= 3
            v += rng.normal(0, .12)
            if best is None or v > best[0]:
                best = (v, c, int(starts[k]))
        if best is None:
            raise SystemExit("aucune vidéo assez longue pour ce plan")
        _, c, st = best
        used[c["file"]].append((st, st + L))
        uses[c["file"]] += 1
        prev = c["file"]
        cx = float(np.mean(c["cx"][st:st + L])) if c["cx"] else .5
        s.update({"file": c["file"], "src": st / afps, "src_dur": dur, "cx": cx, "dj": c["dj"],
                  "bright": float(np.mean(c["bright"][st:st + L])), "fit": c["fit"],
                  "w": c["width"], "h": c["height"], "fps_src": c["fps"], "transfer": c.get("transfer", "")})
    return slots


# ---------------------------------------------------------------- titres

class Titles:
    def __init__(self, TW, TH):
        self.TW, self.TH = TW, TH
        self.k = min(TW, TH) / 1080
        self.cache = {}

    def font(self, name, size):
        return ImageFont.truetype(os.path.join(FONTS, name), int(size * self.k))

    def _canvas(self, w, h):
        return Image.new("RGBA", (int(w), int(h)), (0, 0, 0, 0))

    def _glow(self, im, color, radius):
        a = im.split()[3].filter(ImageFilter.GaussianBlur(radius * self.k))
        g = Image.new("RGBA", im.size, color + (0,))
        g.putalpha(a.point(lambda v: min(255, int(v * 1.6))))
        return Image.alpha_composite(g, im)

    def logo(self, sub):
        key = ("logo", sub)
        if key in self.cache:
            return self.cache[key]
        f = self.font("Comfortaa-Bold.ttf", 132)
        fs = self.font("SpaceMono-Regular.ttf", 42)
        im = self._canvas(self.TW, 420 * self.k)
        d = ImageDraw.Draw(im)
        w = d.textlength("subsilence", font=f)
        d.text(((self.TW - w) / 2, 90 * self.k), "subsilence", font=f, fill=NEON + (255,))
        im = self._glow(im, (255, 50, 30), 18)
        d = ImageDraw.Draw(im)
        sw = d.textlength(sub, font=fs)
        d.text(((self.TW - sw) / 2, 290 * self.k), sub, font=fs, fill=INK + (235,))
        self.cache[key] = arr = np.asarray(im)
        return arr

    def dj(self, name, label, n_chars):
        key = ("dj", name, label, n_chars)
        if key in self.cache:
            return self.cache[key]
        f = self.font("Inter-ExtraBold.ttf", 118)
        fs = self.font("SpaceMono-Bold.ttf", 38)
        txt = name[:n_chars]
        tmp = ImageDraw.Draw(self._canvas(10, 10))
        maxw = self.TW - 160 * self.k
        size = 118
        while tmp.textlength(name, font=f) > maxw and size > 54:
            size -= 6
            f = self.font("Inter-ExtraBold.ttf", size)
        im = self._canvas(self.TW, 260 * self.k)
        d = ImageDraw.Draw(im)
        x0 = 80 * self.k
        d.rectangle([x0, 32 * self.k, x0 + 56 * self.k, 39 * self.k], fill=NEON + (255,))
        if label:
            d.text((x0 + 72 * self.k, 12 * self.k), label, font=fs, fill=LAMP + (255,))
        sh = self._canvas(self.TW, 260 * self.k)
        ImageDraw.Draw(sh).text((x0 + 3 * self.k, 64 * self.k + 4 * self.k), txt, font=f, fill=(0, 0, 0, 170))
        sh = sh.filter(ImageFilter.GaussianBlur(6 * self.k))
        im = Image.alpha_composite(sh, im)
        d = ImageDraw.Draw(im)
        d.text((x0, 64 * self.k), txt, font=f, fill=INK + (255,))
        if n_chars < len(name):
            cw = d.textlength(txt, font=f)
            d.rectangle([x0 + cw + 6 * self.k, 82 * self.k, x0 + cw + 24 * self.k, 64 * self.k + size * .95 * self.k],
                        fill=NEON + (255,))
        self.cache[key] = arr = np.asarray(im)
        return arr

    def end(self, lines, thanks, sub):
        key = ("end", tuple(lines), thanks, sub)
        if key in self.cache:
            return self.cache[key]
        im = self._canvas(self.TW, self.TH)
        logo = Image.fromarray(self.logo(sub))
        im.alpha_composite(logo, (0, int(self.TH * (.26 if (lines or thanks) else .38))))
        d = ImageDraw.Draw(im)
        ft = self.font("Inter-Light.ttf", 62)
        y = self.TH * .26 + 470 * self.k
        if thanks:
            tw = d.textlength(thanks, font=ft)
            d.text(((self.TW - tw) / 2, y), thanks, font=ft, fill=INK + (255,))
        fl = self.font("SpaceMono-Regular.ttf", 38)
        y += 120 * self.k
        for ln in lines:
            lw = d.textlength(ln, font=fl)
            d.text(((self.TW - lw) / 2, y), ln, font=fl, fill=LAMP + (255,))
            y += 60 * self.k
        self.cache[key] = arr = np.asarray(im)
        return arr


def blend(frame, rgba, x, y, alpha=1.0):
    h, w = rgba.shape[:2]
    H, W = frame.shape[:2]
    x0, y0, x1, y1 = max(0, x), max(0, y), min(W, x + w), min(H, y + h)
    if x1 <= x0 or y1 <= y0 or alpha <= 0:
        return
    src = rgba[y0 - y:y1 - y, x0 - x:x1 - x]
    a = src[..., 3:4].astype(np.float32) / 255 * alpha
    reg = frame[y0:y1, x0:x1].astype(np.float32)
    frame[y0:y1, x0:x1] = (reg * (1 - a) + src[..., :3] * a).astype(np.uint8)


# ---------------------------------------------------------------- image

def luts(look, gain):
    x = np.arange(256, dtype=np.float32) / 255
    y = np.clip(x * gain, 0, 1) ** (1 / max(.6, min(1.6, gain)) ** .25)
    con = {"mono": 1.35, "mono_soft": 1.1, "punch": 1.22, "warm": 1.12}.get(look, 1.1)
    y = 0.5 + (y - 0.5) * con
    y = 1 / (1 + np.exp(-(y - .5) * 4.2))
    y = (y - y.min()) / (y.max() - y.min())
    y = .012 + y * .968  # noirs à peine relevés, hautes lumières adoucies
    r, g, b = y.copy(), y.copy(), y.copy()
    if look in ("warm", "punch"):
        r = r + .015 * np.sin(np.pi * x) + .01 * x
        b = b - .05 * x ** 1.5 + .012 * (1 - x) ** 4
        g = g + .008 * np.sin(np.pi * x)
    lut = np.stack([r, g, b], -1)
    return (np.clip(lut, 0, 1) * 255).astype(np.uint8).reshape(256, 1, 3)


SAT = {"mono": 0.0, "mono_soft": .3, "warm": .86, "punch": .95}


class Look:
    def __init__(self, TW, TH, seed):
        rng = np.random.default_rng(seed)
        yy, xx = np.mgrid[0:TH, 0:TW].astype(np.float32)
        r = np.sqrt(((xx - TW / 2) / (TW / 2)) ** 2 * .8 + ((yy - TH / 2) / (TH / 2)) ** 2)
        self.vig = np.clip(1 - .3 * np.clip(r - .45, 0, None) ** 1.4, .55, 1)[..., None].astype(np.float32)
        self.grain = []
        for _ in range(10):
            g = rng.normal(0, 1, (TH // 2, TW // 2)).astype(np.float32)
            g = cv2.resize(cv2.GaussianBlur(g, (0, 0), .8), (TW, TH), interpolation=cv2.INTER_LINEAR)
            self.grain.append((g / g.std() * 3.5)[..., None])
        self.rng = rng

    def apply(self, f, look, gain, sat_override=None):
        out = cv2.LUT(f, luts(look, gain))
        sat = SAT.get(look, .9) if sat_override is None else sat_override
        if sat < .999:
            gray = cv2.cvtColor(cv2.cvtColor(out, cv2.COLOR_RGB2GRAY), cv2.COLOR_GRAY2RGB)
            out = cv2.addWeighted(out, sat, gray, 1 - sat, 0)
            if sat < .05:  # noir et blanc légèrement chaud, façon tirage
                out = cv2.LUT(out, (np.clip(np.stack([np.arange(256) * 1.02 + 2, np.arange(256) + 1, np.arange(256) * .97], -1),
                                            0, 255).astype(np.uint8)).reshape(256, 1, 3))
        o = out.astype(np.float32) * self.vig + self.grain[self.rng.integers(len(self.grain))]
        return np.clip(o, 0, 255).astype(np.uint8)


def hdr_prefix(transfer):
    if transfer in ("smpte2084", "arib-std-b67"):
        return ("zscale=t=linear:npl=203,format=gbrpf32le,zscale=p=bt709,tonemap=hable:desat=0,"
                "zscale=t=bt709:m=bt709:r=tv,format=yuv420p,")
    return ""


def read_frames(path, s, n, TW, TH):
    """Lit n images du plan s, déjà recadrées à la taille de travail (TW*MARGIN, TH*MARGIN)."""
    IW, IH = int(round(TW * MARGIN / 2) * 2), int(round(TH * MARGIN / 2) * 2)
    w, h = s["w"], s["h"]
    A = IW / IH
    # vertical dans un format paysage : image entière sur fond flouté ; sinon recadrage
    if s.get("fit") or (A > 1 and w / h < .9):
        mode = "fit"
        if w / h > A:
            fw, fh = IW, int(round(IW * h / w / 2) * 2)
        else:
            fw, fh = int(round(IH * w / h / 2) * 2), IH
        geom = f"scale={fw}:{fh}:flags=lanczos"
    else:
        mode = "cover"
        fw, fh = IW, IH
        if w / h > A:
            cw = h * A
            x = min(max(s["cx"] * w - cw / 2, 0), w - cw)
            geom = f"crop={int(cw)//2*2}:{h}:{int(x)}:0,scale={IW}:{IH}:flags=lanczos"
        else:
            ch = w / A
            y = (h - ch) * .45
            geom = f"crop={w}:{int(ch)//2*2}:0:{int(y)},scale={IW}:{IH}:flags=lanczos"
    sp = s["speed"]
    chain = hdr_prefix(s["transfer"])
    if sp < .99 and s["fps_src"] < 45:
        chain += f"framerate=fps={FPS / sp:.3f},"
    chain += f"setpts=(PTS-STARTPTS)/{sp},fps={FPS},{geom},format=rgb24"
    need = n / FPS * sp + .6
    cmd = ["ffmpeg", "-v", "error", "-ss", f"{s['src']:.3f}", "-t", f"{need:.3f}", "-i", path, "-an", "-vf", chain,
           "-frames:v", str(n), "-f", "rawvideo", "-"]
    raw = subprocess.run(cmd, capture_output=True, check=True).stdout
    k = len(raw) // (fw * fh * 3)
    fr = np.frombuffer(raw[: k * fw * fh * 3], np.uint8).reshape(k, fh, fw, 3)
    if k == 0:
        fr = np.zeros((1, fh, fw, 3), np.uint8)
    if mode == "fit":
        out = []
        for f in fr:
            small = cv2.resize(f, (IW // 8, IH // 8), interpolation=cv2.INTER_AREA)
            bg = cv2.GaussianBlur(small, (0, 0), 6)
            bg = (cv2.resize(bg, (IW, IH)) * .45).astype(np.uint8)
            y0, x0 = (IH - fh) // 2, (IW - fw) // 2
            bg[y0:y0 + fh, x0:x0 + fw] = f
            out.append(bg)
        fr = np.stack(out)
    while len(fr) < n:  # plan trop court : on tient la dernière image
        fr = np.concatenate([fr, fr[-1:]])
    return fr[:n]


def shot_gain(img):
    """Exposition égalisée d'un plan à l'autre, sans brûler les éclairages rouges de club."""
    sm = img[::4, ::4]
    g = cv2.cvtColor(np.ascontiguousarray(sm), cv2.COLOR_RGB2GRAY).mean()
    v = sm.max(axis=2).mean()
    return float(np.clip(min((74 / max(g, 8)) ** .55, (150 / max(v, 8)) ** .5), .85, 1.5))


def place(img, TW, TH, z, jolt=(0, 0)):
    IH, IW = img.shape[:2]
    s = z / MARGIN
    tx = TW / 2 - s * IW / 2 + jolt[0]
    ty = TH / 2 - s * IH / 2 + jolt[1]
    M = np.float32([[s, 0, tx], [0, s, ty]])
    return cv2.warpAffine(img, M, (TW, TH), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)


# ---------------------------------------------------------------- rendu

def build_audio(grid, music, out_wav, slots, footage, intro_amb=True):
    total = grid["duration"]
    off = grid.get("offset", 0.0)
    fc = [f"[0:a]atrim={off:.3f}:{off + total:.3f},asetpts=PTS-STARTPTS,"
          f"afade=t=out:st={total - 2.5:.3f}:d=2.5[m]"]
    inputs = ["-i", music]
    mix = "[m]"
    if intro_amb:
        intro = [s for s in slots if s["sec"] == "intro"]
        parts = []
        for k, s in enumerate(intro):
            inputs += ["-ss", f"{s['src']:.3f}", "-t", f"{s['t1'] - s['t0']:.3f}", "-i", os.path.join(footage, s["file"])]
            idx = len(inputs) // 2 - 1
            parts.append(f"[{idx}:a]aresample=48000,aformat=channel_layouts=stereo,asetpts=PTS-STARTPTS,"
                         f"adelay={int(s['t0'] * 1000)}|{int(s['t0'] * 1000)}[a{k}]")
        if parts:
            end = intro[-1]["t1"]
            fc += parts
            fc.append("".join(f"[a{k}]" for k in range(len(parts))) +
                      f"amix=inputs={len(parts)}:normalize=0,lowpass=f=380,volume=0.5,"
                      f"afade=t=in:d=0.4,afade=t=out:st={max(0, end - 2.5):.3f}:d=2.5[amb]")
            mix = "[m][amb]"
    if mix != "[m]":
        fc.append(f"{mix}amix=inputs=2:normalize=0:duration=first[mx]")
        last = "[mx]"
    else:
        last = "[m]"
    fc.append(f"{last}loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000[out]")
    cmd = ["ffmpeg", "-v", "error", "-y", *inputs, "-filter_complex", ";".join(fc), "-map", "[out]",
           "-t", f"{total:.3f}", "-c:a", "pcm_s24le", out_wav]
    try:
        subprocess.run(cmd, check=True, capture_output=True)
    except subprocess.CalledProcessError:
        if intro_amb:  # un clip sans son : on refait sans l'ambiance
            return build_audio(grid, music, out_wav, slots, footage, intro_amb=False)
        raise


def render(edl, args, TW, TH):
    grid, slots, fx, chaps, brief = edl["grid"], edl["slots"], edl["fx"], edl["chapters"], edl["brief"]
    total = grid["duration"]
    nfr = int(round(total * FPS))
    audio = args.out.rsplit(".", 1)[0] + ".audio.wav"
    build_audio(grid, args.music, audio, slots, args.footage)
    look = Look(TW, TH, args.seed)
    titles = Titles(TW, TH)
    sub = " · ".join(x for x in [brief.get("place", "").strip()] if x) or "subsilence"
    lineup_names = [r["dj"] for r in parse_lineup(brief)]
    end_lines = [" · ".join(lineup_names[i:i + 3]) for i in range(0, len(lineup_names), 3)]
    ig = brief.get("ig", "").strip()
    if ig:
        end_lines += ["", ig]
    thanks = args.thanks or f"merci {brief.get('orga') or 'subsilence'}"
    if args.carton == "logo":  # carton de fin sobre : logo et date seulement
        end_lines, thanks = [], ""
    enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{TW}x{TH}",
                            "-r", str(FPS), "-i", "-", "-i", audio, "-map", "0:v", "-map", "1:a",
                            "-c:v", "libx264", "-preset", args.x264_preset, "-crf", str(args.crf), "-profile:v", "high",
                            "-maxrate", "16M", "-bufsize", "32M",
                            "-pix_fmt", "yuv420p", "-colorspace", "bt709", "-color_primaries", "bt709",
                            "-color_trc", "bt709", "-g", str(FPS * 2), "-c:a", "aac", "-b:a", "256k",
                            "-movflags", "+faststart", "-t", f"{total:.3f}", args.out], stdin=subprocess.PIPE)
    beat = grid["beat"]
    sec_by = {s["name"]: s for s in grid["sections"]}
    outro = sec_by.get("outro")
    flashes = [(round(t * FPS), a, k) for k, t, a in fx]
    written = 0
    zdir = 1
    for i, s in enumerate(slots):
        f0, f1 = int(round(s["t0"] * FPS)), int(round(s["t1"] * FPS))
        n = f1 - f0
        if n <= 0:
            continue
        path = os.path.join(args.footage, s["file"])
        if "stutter" in s:
            ulen = [max(1, int(round(u * FPS))) for u in s["stutter"]]
            ulen[-1] += n - sum(ulen)
            base = read_frames(path, s, max(ulen), TW, TH)
            seq = []
            for u in ulen:
                seq += [(base[j], j == 0) for j in range(u)]
        else:
            fr = read_frames(path, s, n, TW, TH)
            seq = [(f, False) for f in fr]
        gain = shot_gain(base[0] if "stutter" in s else fr[0])
        zdir = -zdir
        for j, (img, unit_start) in enumerate(seq):
            t = (f0 + j) / FPS
            p = j / max(1, n - 1)
            if s["sec"] == "peak":
                z = 1.0 + .055 * (p if zdir > 0 else 1 - p)
            elif s["sec"] in ("break", "intro"):
                z = 1.0 + .09 * p
            else:
                z = 1.03 - .03 * p
            jolt = (0, 0)
            for (ff, a, k) in flashes:
                d = f0 + j - ff
                if k == "flash" and 0 <= d < 5:
                    z += .1 * (1 - d / 5) * a
                    jolt = (np.sin(d * 2.3) * 9 * a, np.cos(d * 3.1) * 7 * a)
            frame = place(img, TW, TH, z, jolt)
            sat = None
            if outro and t >= outro["start"]:
                sat = float(np.clip(SAT["warm"] * (1 - (t - outro["start"]) / (outro["end"] - outro["start"])), 0, 1))
            frame = look.apply(frame, s["look"], gain, sat)
            if unit_start and s["sec"] in ("peak", "main", "main2"):  # frange chromatique sur chaque saccade
                frame[..., 0] = np.roll(frame[..., 0], 6, axis=1)
                frame[..., 2] = np.roll(frame[..., 2], -6, axis=1)
            for (ff, a, k) in flashes:
                d = f0 + j - ff
                if k == "flash" and 0 <= d < 4:
                    w = a * (1, .55, .25, .08)[d]
                    frame = cv2.addWeighted(frame, 1 - w, np.full_like(frame, (255, 236, 214)), w, 0)
                if k == "dip" and -2 <= d < 1:
                    frame = (frame * .08).astype(np.uint8)
            # fondu au noir de la fin
            fade_st = (outro["start"] + 4 * beat) if outro else total - 4
            if t > fade_st:
                frame = (frame * max(0.0, 1 - (t - fade_st) / 2.2)).astype(np.uint8)
            overlay(frame, t, titles, grid, chaps, brief, sub, end_lines, thanks, TW, TH, fade_st)
            enc.stdin.write(frame.tobytes())
            written += 1
        print(f"\r  plan {i + 1}/{len(slots)}  {written / FPS:5.1f}/{total:.1f} s", end="", flush=True)
    while written < nfr:  # fin noire avec le carton
        t = written / FPS
        frame = np.zeros((TH, TW, 3), np.uint8)
        overlay(frame, t, titles, grid, chaps, brief, sub, end_lines, thanks, TW, TH, 0)
        enc.stdin.write(frame.tobytes())
        written += 1
    enc.stdin.close()
    enc.wait()
    print()
    os.remove(audio)
    share = args.out.rsplit(".", 1)[0] + "_partage.mp4"
    br = "6500k"
    for p in (1, 2):  # version légère pour WhatsApp / mail (≈ 65 Mo pour 80 s)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", args.out, "-c:v", "libx264", "-preset", "slow", "-b:v", br,
                        "-pass", str(p), "-passlogfile", args.out + ".2pass", "-pix_fmt", "yuv420p",
                        "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
                        *(["-an", "-f", "null", os.devnull] if p == 1 else
                          ["-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", share])], check=True)
    for f in os.listdir(os.path.dirname(os.path.abspath(args.out))):
        if f.startswith(os.path.basename(args.out) + ".2pass"):
            os.remove(os.path.join(os.path.dirname(os.path.abspath(args.out)), f))
    cover(args.out, edl, TW, TH)


def overlay(frame, t, titles, grid, chaps, brief, sub, end_lines, thanks, TW, TH, fade_st):
    k = titles.k
    secs = {s["name"]: s for s in grid["sections"]}
    intro = secs.get("intro")
    if intro and intro["start"] + 1.2 <= t < intro["end"] - .2:
        a = min(1, (t - intro["start"] - 1.2) / .5, (intro["end"] - .2 - t) / .4)
        lg = titles.logo(sub)
        blend(frame, lg, 0, int(TH * .38), a)
    for ch in chaps:
        dur = min(3.2, (ch["t1"] - ch["t0"]) * .7)
        if ch["t0"] + .1 <= t < ch["t0"] + .1 + dur:
            dt = t - ch["t0"] - .1
            n = len(ch["dj"])
            nch = min(n, int(dt / .045) + 1)
            a = min(1, (ch["t0"] + .1 + dur - t) / .3)
            card = titles.dj(ch["dj"], ch["label"], nch)
            blend(frame, card, 0, int(TH * .62), a)
    if t >= fade_st + 1.0 and fade_st > 0 or (fade_st == 0):
        st = fade_st + 1.0 if fade_st > 0 else 0
        a = min(1, (t - st) / .8) if fade_st > 0 else 1
        endc = titles.end(end_lines, thanks, sub)
        blend(frame, endc, 0, 0, a)


def cover(video, edl, TW, TH):
    """Image de couverture (vignette Instagram) : le premier plan du drop, avec le logo."""
    peak = next((s for s in edl["grid"]["sections"] if s["name"] == "peak"), edl["grid"]["sections"][0])
    t = peak["start"] + edl["grid"]["beat"] * 2.5
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t:.2f}", "-i", video, "-frames:v", "1", "-f", "rawvideo",
                          "-pix_fmt", "rgb24", "-"], capture_output=True, check=True).stdout
    f = np.frombuffer(raw, np.uint8).reshape(TH, TW, 3).copy()
    f = (f * .62).astype(np.uint8)
    ti = Titles(TW, TH)
    blend(f, ti.logo(edl["brief"].get("place") or "subsilence"), 0, int(TH * .38))
    Image.fromarray(f).save(video.rsplit(".", 1)[0] + "_couverture.jpg", quality=92)


def storyboard(edl, path, footage):
    th = []
    for s in edl["slots"]:
        p = os.path.join(footage, s["file"])
        raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{s['src'] + .05:.2f}", "-i", p, "-frames:v", "1",
                              "-vf", "scale=96:-2", "-f", "image2pipe", "-vcodec", "png", "-"], capture_output=True).stdout
        img = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR) if raw else None
        th.append(img if img is not None else np.zeros((170, 96, 3), np.uint8))
    hh = max(t.shape[0] for t in th)
    cols = 16
    rows = (len(th) + cols - 1) // cols
    sheet = np.full((rows * (hh + 22), cols * 100, 3), 12, np.uint8)
    for k, (t, s) in enumerate(zip(th, edl["slots"])):
        r, c = divmod(k, cols)
        y, x = r * (hh + 22), c * 100
        sheet[y:y + t.shape[0], x:x + t.shape[1]] = t
        cv2.putText(sheet, f"{s['t0']:.1f} {s['sec'][:4]}", (x + 2, y + hh + 15), cv2.FONT_HERSHEY_SIMPLEX, .38,
                    (106, 180, 255), 1)
    cv2.imwrite(path, sheet)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--analysis", required=True)
    ap.add_argument("--footage", required=True)
    ap.add_argument("--music", required=True, help="WAV du morceau original, ou morceau fourni")
    ap.add_argument("--grid", help="grille du morceau original ; sans elle, le tempo est estimé")
    ap.add_argument("--music-preset", dest="music_preset", default="reel")
    ap.add_argument("--brief", help="line-up et choix exportés de la page de dépôt")
    ap.add_argument("--tags", help="annotations des clips (DJ, type de plan, plans forts)")
    ap.add_argument("--format", default="9x16", choices=["9x16", "16x9", "4x5", "1x1"])
    ap.add_argument("--thanks", default="")
    ap.add_argument("--carton", choices=["complet", "logo"], default="complet",
                    help="carton de fin : logo, date, remerciements et line-up (complet) ou logo et date (logo)")
    ap.add_argument("--tz", type=float, default=1.0, help="décalage horaire local, en heures (Paris en hiver : 1)")
    ap.add_argument("--seed", type=int, default=28)
    ap.add_argument("--crf", type=int, default=17)
    ap.add_argument("--x264-preset", dest="x264_preset", default="slow")
    ap.add_argument("--plan-only", action="store_true")
    ap.add_argument("--edl", help="réutiliser une liste de plans déjà calculée (retouchée à la main)")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    TW, TH = {"9x16": (1080, 1920), "16x9": (1920, 1080), "4x5": (1080, 1350), "1x1": (1080, 1080)}[args.format]
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    edl_path = args.out.rsplit(".", 1)[0] + ".edl.json"
    if args.edl:
        edl = json.load(open(args.edl))
    else:
        an = json.load(open(args.analysis))
        clips = [c for c in an["clips"] if np.mean(c["q"]) > -1.2 and c["duration"] >= 1.0]
        brief = json.load(open(args.brief)) if args.brief else {}
        tags = json.load(open(args.tags)) if args.tags else {}
        clips = [c for c in clips if not tags.get(c["file"], {}).get("skip")]
        lineup = parse_lineup(brief)
        assign(clips, lineup, tags, args.tz)
        grid = load_grid(args.grid) if args.grid else estimate_grid(args.music, args.music_preset)
        slots, fx = plan(grid)
        chaps = chapters(grid, lineup, clips, grid["beat"])
        slots = choose(slots, clips, chaps, args.seed, an["fps"])
        edl = {"grid": grid, "slots": slots, "fx": fx, "chapters": chaps, "brief": brief, "format": args.format}
        json.dump(edl, open(edl_path, "w"), indent=1, default=str)
        print(f"{len(slots)} plans, {len({s['file'] for s in slots})} vidéos utilisées, "
              f"{len(chaps)} chapitres DJ → {edl_path}")
        storyboard(edl, args.out.rsplit(".", 1)[0] + ".storyboard.jpg", args.footage)
    if args.plan_only:
        return
    render(edl, args, TW, TH)
    print(f"vidéo : {args.out}")


if __name__ == "__main__":
    sys.path.insert(0, HERE)
    main()
