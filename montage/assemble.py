#!/usr/bin/env python3
"""Recolle les vidéos envoyées depuis la page de dépôt.

La page découpe chaque vidéo en morceaux de 19 Mio (limite de 20 Mio par
fichier) et note dans sa base, pour chaque vidéo, la liste ordonnée des
morceaux. Claude exporte cette base en JSON (manifest) et télécharge les
morceaux dans un dossier, nommés <id>.<ext>. Ce script les recolle.

    python3 assemble.py manifest.json chunks/ footage/
"""
import json
import os
import sys
import glob


def load_manifest(path):
    data = json.load(open(path))
    # accepte une liste de documents, ou {"documents": [...]}, ou {id: doc}
    if isinstance(data, dict) and "documents" in data:
        data = data["documents"]
    if isinstance(data, dict):
        data = [dict(v, id=k) for k, v in data.items()]
    docs = []
    for d in data:
        body = d.get("data", d)
        body = dict(body, id=d.get("id", body.get("id")))
        docs.append(body)
    return docs


def find_chunk(chunk_dir, cid):
    hits = glob.glob(os.path.join(chunk_dir, cid + "*"))
    return hits[0] if hits else None


def main(manifest, chunk_dir, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    index = []
    missing = []
    for d in sorted(load_manifest(manifest), key=lambda d: d.get("capturedMs", 0)):
        if not d.get("done"):
            print(f"incomplet, ignoré : {d.get('name')}")
            continue
        name = os.path.basename(d["name"])
        if d.get("kind") == "music":
            name = "music_" + name
        dst = os.path.join(out_dir, name)
        if not (os.path.exists(dst) and os.path.getsize(dst) == d["size"]):
            parts = [find_chunk(chunk_dir, c) for c in d["chunks"]]
            if not all(parts):
                missing += [c for c, p in zip(d["chunks"], parts) if not p]
                print(f"morceaux manquants pour {name}")
                continue
            with open(dst + ".part", "wb") as w:
                for p in parts:
                    with open(p, "rb") as r:
                        w.write(r.read())
            if os.path.getsize(dst + ".part") != d["size"]:
                print(f"taille incorrecte pour {name} : {os.path.getsize(dst + '.part')} au lieu de {d['size']}")
                os.remove(dst + ".part")
                continue
            os.replace(dst + ".part", dst)
        index.append({"file": name, "kind": d.get("kind", "clip"), "capturedMs": d.get("capturedMs"),
                      "captured": d.get("captured"), "size": d["size"]})
    json.dump(index, open(os.path.join(out_dir, "index.json"), "w"), indent=1)
    print(f"{len(index)} fichiers prêts dans {out_dir}" + (f", {len(missing)} morceaux manquants" if missing else ""))
    if missing:
        json.dump(missing, open(os.path.join(out_dir, "missing_chunks.json"), "w"))


if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    main(*sys.argv[1:])
