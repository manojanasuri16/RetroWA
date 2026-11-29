#!/usr/bin/env python3
"""Builds RetroWA's emoji sprite sheets from Twemoji (CC-BY 4.0, by Twitter
and contributors: https://github.com/twitter/twemoji). Adapted from
RetroTele's tools/emoji/make_emoji.py; it reuses RetroTele's emoji list
(assets/emoji.txt, one hex codepoint per sheet cell) and its download cache,
so both apps index emoji the same way.

PNG transparency can't be relied on in PyS60 1.4.5, so each sheet is
pre-blended on the background it is drawn on. Two themes (WhatsApp colours):
  emoji16_d_bg / _d_in / _d_out / _d_pan   dark: page, incoming bubble,
                                           outgoing bubble, panels/selection
  emoji16_l_bg / _l_out / _l_pan           light: page and incoming bubble
                                           (both white), outgoing, panels
  emoji24_d / emoji24_l                    big cells (reaction strip, emoji
                                           grid, sticker placeholder) on the
                                           panel colour

    python3 tools/make_emoji.py [retrotele_dir]
"""
import os
import sys
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
RT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "..", "..", "..", "retrotele")
CACHE = os.path.join(RT, "tools", "emoji", "cache")
INDEX = os.path.join(RT, "pys60", "assets", "emoji.txt")
OUT = os.path.join(HERE, "..", "assets")
SHEETS = [(16, "d_bg", 0x0A1014), (16, "d_in", 0x1F2A30), (16, "d_out", 0x144D37),
          (16, "d_pan", 0x23282C), (16, "l_bg", 0xFFFFFF), (16, "l_out", 0xD9FDD3),
          (16, "l_pan", 0xF0F2F5), (24, "d", 0x23282C), (24, "l", 0xF0F2F5)]
COLS = 20
COLOURS = 160


def main():
    cps = [int(l.strip(), 16) for l in open(INDEX) if l.strip()]
    images = []
    for cp in cps:
        p = os.path.join(CACHE, "%x.png" % cp)
        images.append(Image.open(p).convert("RGBA"))
    os.makedirs(OUT, exist_ok=True)
    rows = (len(images) + COLS - 1) // COLS
    for size, name, c in SHEETS:
        sheet = Image.new("RGB", (COLS * size, rows * size),
                          ((c >> 16) & 255, (c >> 8) & 255, c & 255))
        for i, im in enumerate(images):
            small = im.resize((size, size), Image.LANCZOS)
            sheet.paste(small, ((i % COLS) * size, (i // COLS) * size), small)
        sheet = sheet.quantize(COLOURS, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
        sheet.save(os.path.join(OUT, "emoji%d_%s.png" % (size, name)), optimize=True)
    with open(os.path.join(OUT, "emoji.txt"), "w") as f:
        f.write("\n".join("%x" % cp for cp in cps) + "\n")
    print("%d emoji, %d columns, %d rows" % (len(cps), COLS, rows))


if __name__ == "__main__":
    main()
