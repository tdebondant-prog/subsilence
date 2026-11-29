#!/usr/bin/env python3
"""Analyse chaque vidéo : qualité image par image et planches contact.

Pour chaque clip, à 8 images/s en basse définition :
  - netteté (variance du laplacien), luminosité, zones brûlées / bouchées,
  - mouvement dans l'image et tremblé de la caméra (corrélation de phase),
  - centre d'intérêt horizontal (pour recadrer en 9:16 un clip horizontal),
  - niveau sonore (montées de la foule, drops).
Produit build/analysis.json et des planches contact build/sheets/*.jpg,
que Claude regarde pour repérer les DJ aux platines, la foule, les détails.

    python3 analyze.py footage/ build/
"""
import json
import os
import subprocess
import sys
import numpy as np
import cv2
from PIL import Image, ImageDraw, ImageFont

FPS = 8
W = 180
VIDEO_EXT = (".mp4", ".mov", ".m4v", ".3gp", ".webm", ".mkv")


def probe(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-print_format", "json", "-show_streams", "-show_format", path],
                         capture_output=True, text=True, check=True).stdout
    j = json.loads(out)
    v = next(s for s in j["streams"] if s["codec_type"] == "video")
    a = next((s for s in j["streams"] if s["codec_type"] == "audio"), None)
    rot = 0
    for sd in v.get("side_data_list", []) or []:
        if "rotation" in sd:
            rot = int(round(float(sd["rotation"])))
    if "rotate" in v.get("tags", {}):
        rot = int(v["tags"]["rotate"])
    w, h = int(v["width"]), int(v["height"])
    if abs(rot) % 180 == 90:
        w, h = h, w
    num, den = (v.get("avg_frame_rate") or "30/1").split("/")
    fps = float(num) / float(den) if float(den) else 30.0
    dur = float(j["format"].get("duration") or v.get("duration") or 0)
    ctime = (j["format"].get("tags", {}) or {}).get("creation_time", "")
    return {"creation_time": ctime, "width": w, "height": h, "fps": round(fps, 3), "duration": dur, "codec": v.get("codec_name"),
            "pix_fmt": v.get("pix_fmt"), "transfer": v.get("color_transfer", ""), "primaries": v.get("color_primaries", ""),
            "has_audio": a is not None}


def hdr_prefix(info):
    if info["transfer"] in ("smpte2084", "arib-std-b67"):
        return ("zscale=t=linear:npl=203,format=gbrpf32le,zscale=p=bt709,tonemap=hable:desat=0,"
                "zscale=t=bt709:m=bt709:r=tv,format=yuv420p,")
    return ""


def frames(path, info):
    h = int(round(W * info["height"] / info["width"] / 2) * 2)
    vf = hdr_prefix(info) + f"fps={FPS},scale={W}:{h}:flags=area"
    p = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-vf", vf, "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                       capture_output=True, check=True)
    arr = np.frombuffer(p.stdout, np.uint8)
    n = arr.size // (W * h * 3)
    return arr[: n * W * h * 3].reshape(n, h, W, 3)


def audio_env(path, n):
    p = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-ac", "1", "-ar", "8000", "-f", "s16le", "-"],
                       capture_output=True)
    a = np.frombuffer(p.stdout, np.int16).astype(np.float32) / 32768
    hop = 8000 // FPS
    if a.size < hop:
        return [0.0] * n
    m = a.size // hop
    rms = np.sqrt((a[: m * hop].reshape(m, hop) ** 2).mean(1) + 1e-12)
    db = 20 * np.log10(rms)
    out = np.full(n, db.min() if db.size else -90.0)
    out[: min(n, m)] = db[: min(n, m)]
    return [round(float(x), 2) for x in out]


def metrics(fr):
    res = {k: [] for k in ("sharp", "bright", "dark", "clip", "motion", "shake", "color", "cx")}
    prev = None
    win = cv2.createHanningWindow((fr.shape[2], fr.shape[1]), cv2.CV_32F)
    for f in fr:
        g = cv2.cvtColor(f, cv2.COLOR_RGB2GRAY)
        gf = g.astype(np.float32)
        res["sharp"].append(float(cv2.Laplacian(g, cv2.CV_64F).var()))
        res["bright"].append(float(g.mean()))
        res["dark"].append(float((g < 14).mean()))
        res["clip"].append(float((g > 248).mean()))
        r, gg, b = [f[..., i].astype(np.float32) for i in range(3)]
        rg, yb = np.abs(r - gg), np.abs(0.5 * (r + gg) - b)
        res["color"].append(float(np.sqrt(rg.std() ** 2 + yb.std() ** 2) + 0.3 * np.sqrt(rg.mean() ** 2 + yb.mean() ** 2)))
        if prev is None:
            res["motion"].append(0.0)
            res["shake"].append(0.0)
        else:
            (dx, dy), _ = cv2.phaseCorrelate(prev, gf, win)
            res["shake"].append(float(np.hypot(dx, dy)))
            res["motion"].append(float(np.abs(gf - prev).mean()))
        # centre d'intérêt : lumière et mouvement, pondérés
        wgt = (gf / 255.0) ** 3 + (np.abs(gf - prev) / 64.0 if prev is not None else 0)
        col = np.asarray(wgt).sum(0) + 1e-6
        res["cx"].append(float((col * np.arange(col.size)).sum() / col.sum() / col.size))
        prev = gf
    return res


def contact_row(fr, info, name, dur, font, n=6, tw=150):
    th = int(tw * info["height"] / info["width"])
    th = min(th, 270)
    tw2 = int(th * info["width"] / info["height"])
    row = Image.new("RGB", (220 + n * (tw2 + 6), th + 8), (18, 12, 11))
    d = ImageDraw.Draw(row)
    d.text((8, 6), name[:26], fill=(255, 180, 106), font=font)
    d.text((8, 28), f"{dur:.1f} s  {info['width']}x{info['height']}", fill=(200, 180, 170), font=font)
    d.text((8, 50), f"{info['fps']:.0f} i/s {info['codec']}", fill=(200, 180, 170), font=font)
    for k in range(n):
        i = int((k + 0.5) / n * len(fr))
        im = Image.fromarray(fr[min(i, len(fr) - 1)]).resize((tw2, th))
        x = 220 + k * (tw2 + 6)
        row.paste(im, (x, 4))
        d.text((x + 4, th - 18), f"{i / FPS:.1f}s", fill=(255, 255, 255), font=font)
    return row


def main(src, out):
    os.makedirs(os.path.join(out, "sheets"), exist_ok=True)
    idx_path = os.path.join(src, "index.json")
    index = {e["file"]: e for e in json.load(open(idx_path))} if os.path.exists(idx_path) else {}
    files = sorted(f for f in os.listdir(src) if f.lower().endswith(VIDEO_EXT) and not f.startswith("music_"))
    try:
        font = ImageFont.truetype(os.path.join(os.path.dirname(__file__), "fonts", "SpaceMono-Regular.ttf"), 15)
    except OSError:
        font = ImageFont.load_default()
    clips, rows = [], []
    for k, name in enumerate(files):
        path = os.path.join(src, name)
        try:
            info = probe(path)
            fr = frames(path, info)
        except Exception as e:  # fichier illisible : on le signale et on continue
            print(f"illisible : {name} ({e})")
            continue
        if len(fr) < 4:
            print(f"trop court : {name}")
            continue
        m = metrics(fr)
        m["audio"] = audio_env(path, len(fr)) if info["has_audio"] else [-90.0] * len(fr)
        e = index.get(name, {})
        clips.append({"file": name, "capturedMs": e.get("capturedMs"), **info, "n": len(fr), "fps_analysis": FPS,
                      **{kk: [round(x, 4) for x in v] for kk, v in m.items()}})
        rows.append(contact_row(fr, info, name, info["duration"], font))
        print(f"[{k + 1}/{len(files)}] {name}: {info['duration']:.1f}s {info['width']}x{info['height']} "
              f"net {np.median(m['sharp']):.0f} trem {np.median(m['shake']):.2f}")
    # planches de 8 clips
    for s in range(0, len(rows), 8):
        grp = rows[s:s + 8]
        sheet = Image.new("RGB", (max(r.width for r in grp), sum(r.height for r in grp)), (10, 6, 7))
        y = 0
        for r in grp:
            sheet.paste(r, (0, y))
            y += r.height
        sheet.save(os.path.join(out, "sheets", f"sheet_{s // 8 + 1:02d}.jpg"), quality=82)
    # normalisation globale du score de qualité
    allsharp = np.log1p(np.concatenate([c["sharp"] for c in clips])) if clips else np.array([1.0])
    mu, sd = allsharp.mean(), allsharp.std() + 1e-6
    for c in clips:
        s = (np.log1p(np.array(c["sharp"])) - mu) / sd
        shake = np.array(c["shake"]) / (W / 40)
        mot = np.clip(np.array(c["motion"]) / 12, 0, 2)
        dark = np.array(c["dark"])
        clip_ = np.array(c["clip"])
        col = np.clip(np.array(c["color"]) / 60, 0, 1.5)
        q = 0.55 * s - 0.6 * np.clip(shake, 0, 3) + 0.25 * np.minimum(mot, 1) + 0.15 * col
        q -= 1.2 * np.clip(dark - 0.75, 0, 1) / 0.25 + 0.8 * np.clip(clip_ - 0.25, 0, 1) / 0.75
        q = np.convolve(q, np.ones(3) / 3, mode="same")  # lissage
        c["q"] = [round(float(x), 3) for x in q]
    json.dump({"fps": FPS, "clips": clips}, open(os.path.join(out, "analysis.json"), "w"))
    print(f"{len(clips)} clips analysés → {out}/analysis.json, {len(rows)} lignes de planche contact")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(*sys.argv[1:])
