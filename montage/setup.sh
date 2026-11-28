#!/usr/bin/env bash
# Prépare la machine de montage : bibliothèques Python et polices (OFL, via npm).
set -euo pipefail
cd "$(dirname "$0")"
pip install -q numpy scipy opencv-python-headless pillow fonttools brotli soundfile
mkdir -p fonts build
tmp=$(mktemp -d)
( cd "$tmp" && for p in @fontsource/comfortaa@5.0.20 @fontsource/inter@5.0.18 @fontsource/space-mono@5.0.20; do npm pack -q "$p" >/dev/null; done && for f in *.tgz; do mkdir -p "${f%.tgz}" && tar xzf "$f" -C "${f%.tgz}"; done )
python3 - "$tmp" <<'PY'
import sys
from fontTools.ttLib import TTFont
b = sys.argv[1] + '/'
m = {'Comfortaa-Bold.ttf': 'fontsource-comfortaa-5.0.20/package/files/comfortaa-latin-700-normal.woff2',
     'Inter-ExtraBold.ttf': 'fontsource-inter-5.0.18/package/files/inter-latin-800-normal.woff2',
     'Inter-SemiBold.ttf': 'fontsource-inter-5.0.18/package/files/inter-latin-600-normal.woff2',
     'Inter-Light.ttf': 'fontsource-inter-5.0.18/package/files/inter-latin-300-normal.woff2',
     'SpaceMono-Regular.ttf': 'fontsource-space-mono-5.0.20/package/files/space-mono-latin-400-normal.woff2',
     'SpaceMono-Bold.ttf': 'fontsource-space-mono-5.0.20/package/files/space-mono-latin-700-normal.woff2'}
for out, src in m.items():
    f = TTFont(b + src); f.flavor = None; f.save('fonts/' + out)
PY
rm -rf "$tmp"
echo "ok : polices dans fonts/, sorties dans build/"
