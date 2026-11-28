#!/usr/bin/env python3
"""Fabrique de fausses vidéos de soirée pour tester la chaîne de montage
sans les vraies (lumières mouvantes, tremblé, flou, clips trop sombres,
formats vertical et horizontal, noms de fichier façon Samsung).

    python3 make_test_clips.py test_footage/
"""
import json
import os
import subprocess
import sys
from datetime import datetime

CLIPS = [  # heure, durée, orientation, défaut, couleurs
    ("2026-11-28 22:41:10", 9, "v", "", "0x1a0000:0xff4b3a:0x050010:0xffb46a"),
    ("2026-11-28 23:05:42", 14, "v", "shake", "0x000a1a:0x3060ff:0x100005:0xff4fb0"),
    ("2026-11-28 23:37:03", 6, "h", "", "0x140600:0xffb46a:0x000000:0xff2a1a"),
    ("2026-11-29 00:12:55", 18, "v", "", "0x1a0000:0xff3b30:0x000000:0xffd23f"),
    ("2026-11-29 00:48:20", 7, "v", "blur", "0x001010:0x7fd4ff:0x050005:0xff4fb0"),
    ("2026-11-29 01:20:31", 11, "v", "", "0x100000:0xff4b3a:0x000005:0xffb46a"),
    ("2026-11-29 01:51:09", 5, "v", "dark", "0x050000:0x401010:0x000000:0x200a05"),
    ("2026-11-29 02:24:47", 16, "h", "shake", "0x000a05:0x3f7434:0x000000:0xffd23f"),
    ("2026-11-29 02:58:13", 12, "v", "", "0x1a0505:0xff4fb0:0x000010:0x7fd4ff"),
    ("2026-11-29 03:30:40", 20, "v", "", "0x140000:0xff2a1a:0x000000:0xffb46a"),
    ("2026-11-29 04:02:02", 8, "v", "", "0x0a0a1a:0xe9eaf0:0x000000:0xff4b3a"),
    ("2026-11-29 04:35:36", 10, "v", "shake", "0x1a0a00:0xffd23f:0x000000:0xff3b30"),
    ("2026-11-29 05:10:18", 13, "v", "", "0x000510:0x7fd4ff:0x0a0000:0xffb46a"),
    ("2026-11-29 05:44:51", 6, "v", "", "0x1a0000:0xff4b3a:0x000000:0xf3dcd0"),
    ("2026-11-29 06:18:27", 15, "v", "", "0x101018:0xd9a888:0x000000:0xffb46a"),
]


def make(out, when, dur, orient, flaw, colors, k):
    dt = datetime.strptime(when, "%Y-%m-%d %H:%M:%S")
    name = dt.strftime("%Y%m%d_%H%M%S") + ".mp4"
    W, H = (1080, 1920) if orient == "v" else (1920, 1080)
    c = colors.split(":")
    src = (f"gradients=s={W + 160}x{H + 160}:c0={c[0]}:c1={c[1]}:c2={c[2]}:c3={c[3]}:nb_colors=4:"
           f"speed=0.03:rate=30:duration={dur}:seed={k}")
    if flaw == "shake":
        crop = f"crop={W}:{H}:x='80+60*sin(t*9)+25*sin(t*23)':y='80+70*sin(t*7.3)+20*sin(t*19)'"
    else:
        crop = f"crop={W}:{H}:x='80+8*sin(t*1.3)':y='80+6*sin(t*1.1)'"
    vf = []
    font = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fonts", "SpaceMono-Bold.ttf")
    vf.append(f"drawtext=fontfile={font}:text='TEST {dt.strftime('%H\\:%M')}  clip {k + 1:02d}':fontsize={H // 22}:"
              f"fontcolor=white:x=(w-tw)/2:y=h*0.42+40*sin(t*2):box=1:boxcolor=black@0.35:boxborderw=20")
    vf.append(f"drawbox=x='w/2+w/3*sin(t*1.7)':y='h*0.7':w=90:h=90:color=white@0.85:t=fill")
    vf += [crop, "noise=alls=10:allf=t"]  # le tremblé déplace toute l'image, comme une vraie caméra
    if flaw == "blur":
        vf.append("boxblur=18:2")
    if flaw == "dark":
        vf.append("eq=brightness=-0.32:contrast=0.7")
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", src, "-f", "lavfi",
           "-i", f"anoisesrc=d={dur}:c=pink:a=0.15", "-vf", ",".join(vf), "-c:v", "libx264", "-preset", "ultrafast",
           "-crf", "26", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "96k", "-shortest",
           os.path.join(out, name)]
    subprocess.run(cmd, check=True)
    return {"file": name, "kind": "clip", "capturedMs": int(dt.timestamp() * 1000), "captured": dt.isoformat()}


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else "test_footage"
    os.makedirs(out, exist_ok=True)
    idx = [make(out, *c, k) for k, c in enumerate(CLIPS)]
    json.dump(idx, open(os.path.join(out, "index.json"), "w"), indent=1)
    print(f"{len(idx)} clips de test dans {out}/")
