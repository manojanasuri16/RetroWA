#!/bin/sh
# Renders RetroWA's screens to PNGs (needs python3 + Pillow and Noto Sans).
#   sh tests/preview/preview.sh [out_dir]
set -e
cd "$(dirname "$0")"
OUT=${1:-/tmp/retrowa-preview}
mkdir -p "$OUT"
OUT=$(cd "$OUT" && pwd)
python3 widths.py "$OUT/widths.json"
python3 -c "
from PIL import Image, ImageDraw
im = Image.new('RGB', (320, 240), (40, 60, 90)); d = ImageDraw.Draw(im)
d.rectangle([100, 30, 220, 210], fill=(25, 25, 30)); d.rectangle([110, 45, 210, 130], fill=(120, 190, 240))
for i in range(12): d.ellipse([118 + (i % 3) * 30, 140 + (i // 3) * 16, 132 + (i % 3) * 30, 152 + (i // 3) * 16], fill=(200, 200, 205))
im.resize((120, 90)).save('$OUT/sample.jpg', quality=85)
a = Image.new('RGB', (64, 64), (230, 190, 150)); d = ImageDraw.Draw(a)
d.ellipse([18, 8, 46, 36], fill=(120, 80, 60)); d.ellipse([8, 38, 56, 90], fill=(60, 110, 170))
a.save('$OUT/avatar.jpg', quality=85)
s = Image.new('RGBA', (96, 96), (0, 0, 0, 0)); d = ImageDraw.Draw(s)
d.ellipse([6, 6, 90, 90], fill=(255, 204, 77)); d.ellipse([28, 30, 40, 44], fill=(60, 40, 20))
d.ellipse([56, 30, 68, 44], fill=(60, 40, 20)); d.arc([26, 40, 70, 74], 20, 160, fill=(60, 40, 20), width=5)
s.save('$OUT/sticker.png')"
RW_PHOTO="$OUT/sample.jpg" RW_AVATAR="$OUT/avatar.jpg" RW_STICKER="$OUT/sticker.png" RW_WIDTHS="$OUT/widths.json" RW_OUT="$OUT" ../../tools/ptools/mamba/py27/bin/python2 preview.py
python3 render.py "$OUT/screens.json" "$OUT"
