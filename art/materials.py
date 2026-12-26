"""Packs the CC0 stone maps, the title glyphs and the lip-sync track.

  Stone: Poly Haven (CC0) marble_01, marble_rock_01 and large_sandstone_blocks at 1K, downloaded into <inputs>.
  Glyphs: Cinzel Bold (SIL OFL), only the letters in the title.
  Lip sync: loudness of the Genie recording, 30 values a second.

    pip install numpy pillow fonttools brotli imageio-ffmpeg
    python materials.py <inputs> ../frontend
"""
import json
import subprocess
import sys
from pathlib import Path

import imageio_ffmpeg
import numpy as np
from fontTools.pens.recordingPen import DecomposingRecordingPen
from fontTools.ttLib import TTFont
from PIL import Image

src, web = Path(sys.argv[1]), Path(sys.argv[2])
tex = web / "public" / "textures"; tex.mkdir(exist_ok=True)
for a, b in [("marble_01", "floor"), ("marble_rock_01", "pillar"), ("large_sandstone_blocks", "wall")]:
    # Colour becomes near-neutral, because the palace gets its colour from light.
    c = np.asarray(Image.open(src / f"{a}_Diffuse.jpg").convert("RGB"), float) / 255; g = c.mean(2, keepdims=True)
    c = (g * .75 + c * .25); c = c / c.mean() * .42
    Image.fromarray((c.clip(0, 1) * 255).astype(np.uint8)).resize((1024, 1024)).save(tex / f"{b}.webp", quality=78, method=6)
    Image.open(src / f"{a}_nor_gl.jpg").convert("RGB").resize((1024, 1024)).save(tex / f"{b}-normal.webp", quality=86, method=6)
    Image.open(src / f"{a}_Rough.jpg").convert("RGB").resize((512, 512)).save(tex / f"{b}-rough.webp", quality=74, method=6)
print("textures", sum(f.stat().st_size for f in tex.iterdir()) // 1024, "KB")

f = TTFont(web / "node_modules/@fontsource/cinzel/files/cinzel-latin-700-normal.woff2"); gs, cmap, up = f.getGlyphSet(), f.getBestCmap(), f["head"].unitsPerEm
glyphs = {}
for ch in sorted(set("TWIGGY GENIE")):
    pen = DecomposingRecordingPen(gs); gs[cmap[ord(ch)]].draw(pen); o = []; r = lambda p: f"{round(p[0])} {round(p[1])}"
    for op, pts in pen.value:   # three.js wants the end point before the control points
        if op == "moveTo": o.append("m " + r(pts[0])); start = cur = pts[0]
        elif op == "lineTo": o.append("l " + r(pts[0])); cur = pts[0]
        elif op == "curveTo": o.append(f"b {r(pts[2])} {r(pts[0])} {r(pts[1])}"); cur = pts[2]
        elif op == "qCurveTo":
            for i, p in enumerate(pts[:-1]):
                e = pts[-1] if i == len(pts) - 2 else ((p[0] + pts[i + 1][0]) / 2, (p[1] + pts[i + 1][1]) / 2); o.append(f"q {r(e)} {r(p)}")
        elif op == "closePath": o.append("l " + r(start))
    glyphs[ch] = {"ha": gs[cmap[ord(ch)]].width, "o": " ".join(o)}
gen = web / "src" / "assets"; gen.mkdir(exist_ok=True)
(gen / "title-font.json").write_text(json.dumps({"glyphs": glyphs, "familyName": "Cinzel", "ascender": f["hhea"].ascent, "descender": f["hhea"].descent, "underlinePosition": -100, "underlineThickness": 50,
    "boundingBox": {"xMin": 0, "xMax": up, "yMin": 0, "yMax": up}, "resolution": up, "original_font_information": {}}, separators=(",", ":")))
