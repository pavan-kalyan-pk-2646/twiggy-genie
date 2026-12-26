"""Turns the generated PNGs into website pictures and writes the manifest.

    python publish.py <folder of PNGs>

Each picture is saved at its own size (640, or 768 for the first few) and at 480. The site never shows one wider than 640. Nothing is published unless its PNG exists.
"""
import hashlib
import json
import sys
from pathlib import Path

from PIL import Image

src = Path(sys.argv[1])
root = Path(__file__).resolve().parents[2]
web = root / "frontend/public/images/food"
dishes = json.loads((Path(__file__).parent / "dishes.json").read_text("utf-8"))
manifest, seen = [], {}
for group, slug, name, _ in dishes:
    png = src / group / f"{slug}.png"
    if not png.exists():
        print("missing", slug)
        continue
    im = Image.open(png).convert("RGB")
    digest = hashlib.sha256(im.resize((64, 64)).tobytes()).hexdigest()
    if digest in seen:
        sys.exit(f"{slug} is the same picture as {seen[digest]}")
    seen[digest] = slug
    (web / group).mkdir(parents=True, exist_ok=True)
    for size, tail, q in ((im.width, "", 88), (480, "-480", 80)):
        im.resize((size, size), Image.LANCZOS).save(web / group / f"{slug}{tail}.webp", quality=q, method=6)
    manifest.append({"dish": name, "category": group, "image": f"/images/food/{group}/{slug}.webp", "thumbnail": f"/images/food/{group}/{slug}-480.webp"})
    print(slug, flush=True)
(web / "manifest.json").write_text(json.dumps({"about": "AI-generated pictures made for this project with Z-Image-Turbo on a local computer. They show the kind of dish, not a restaurant's own plate.", "count": len(manifest), "images": manifest}, indent=1) + "\n", "utf-8")
(root / "frontend/src/lib/food-photos.json").write_text(json.dumps({m["dish"].lower(): m["image"] for m in manifest}, indent=1) + "\n", "utf-8")
print(f"{len(manifest)} of {len(dishes)} published")
