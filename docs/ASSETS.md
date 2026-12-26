# Assets

Where every picture, model and sound comes from.

## 3D

| Asset | Source |
|---|---|
| `public/models/genie-relief.glb`, `genie-relief.webp` | Built by `art/relief.py` from the project's own painting, `public/scene/genie.jpeg` |
| Palace, lamp, treasure, braziers | Geometry in code: `src/three/world/` |
| Title letters | `src/assets/title-font.json`, outlines of Cinzel Bold (SIL Open Font License) |
| `public/textures/*` | Poly Haven `marble_01`, `marble_rock_01`, `large_sandstone_blocks` (CC0), resized by `art/materials.py` |

**What the Genie is.** A skinned mesh with ten bones: 9,267 vertices, 17,694 triangles. Its surface is a relief, sculpted from the depth estimated in one painting. It takes real light, turns its head and moves its arms, but it has no back and no separate fingers or tongue. The jaw and eyelids are moved in the shader. Cameras stay within about 35 degrees of the front. A fully modelled Genie could replace it: give a GLB the same bone names and swap the material in `GenieCharacter.tsx`.

To rebuild it: `python art/relief.py art/relief-inputs frontend/public` (needs numpy, scipy and pillow).

**Dishes in the 3D scenes** are pictures on cards that face the camera, not models.

## Logo

`art/brand/twiggy-genie-original.png` is the official Twiggy Genie logo, supplied by the project owner and kept unchanged. `node art/brand/build.mjs` makes everything in `frontend/public/brand/` from it: the full banner in three sizes, the lettering for the navigation bar, the mascot, and the icons. Nothing is redrawn. The earlier `favicon.svg` and `scene/genie.webp` are still in the repository but no longer shown, except that the optional intro film keeps its own earlier Genie.

## Food photographs

`public/images/food/dishes/` holds 90 photographs, most from Wikimedia Commons and a few from Flickr, all under CC BY, CC BY-SA, CC0 or public-domain terms. Each was chosen by looking at it **and** reading its title: the best-looking "kathi roll" turned out to be pork, and one "egg biryani" was shrimp. `art/photos/commons.json` records the page, author, licence and crop of each one, and the site shows them at `/photo-credits`. `node art/photos/publish-commons.mjs` rebuilds the files.

`public/images/food/burgers/` holds three pictures generated for this project.

- They cover every official dish name, so all 3,000 dishes, and every demo dish. `backend/app/data/dish_photos.json` ties each dish id to its photo; `python -m scripts.map_photos` writes it and the audit in [test-results/images](../test-results/images/report.md).
- Five official photos were replaced on 26 December 2026 because they did not show the dish well enough. The reasons are in `art/photos/review.json`.
- A restaurant is pictured by a dish it serves, because the dataset has no pictures of the restaurants.
- `art/photos/generate.py` made the three burgers. It is not used any more: the laptop rebooted unexpectedly while it ran.

## Pictures

| Asset | Source |
|---|---|
| `public/food/*`, now used only in the intro film | Modelled and ray-traced by `art/food.py`. Illustrations of a dish type, not photos of a restaurant's plate. The backdrop was recoloured from violet to brown on 26 December; the originals are in `art/legacy/purple-food/` |
| `public/scene/hero.webp`, `hero-tall.webp`, `palace.webp`, `lamp.webp` | Screenshots of the 3D scenes. Shown while 3D loads, and instead of it when WebGL is missing. In development, `window.__film.current.t = 18` jumps to the hero |
| `public/scene/genie.webp` | The painting with its background removed |

## Sound

| Asset | Source |
|---|---|
| The `.mp3` files | Synthesised by `art/sound.py`. No samples or existing music |

`art/legacy/` holds the earlier landing page, 3D scenes, model and backdrops. `art/legacy/round2-intro/` holds what the 25 December re-cut took out, including the supplied voice recording. The site uses none of it.
