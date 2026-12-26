# Design system

The idea: a warm, dim dining room where the food is the brightest thing in it. Tokens live in `frontend/src/index.css`. Some keep older names, so check the meaning here.

## Colour

| Token | Hex | Use |
|---|---|---|
| `midnight` | `#17120F` Warm Espresso | Main background |
| `abyss` | `#211D16` Dark Roast | Navigation |
| `cocoa` | `#241B16` Deep Cocoa | Sections, dialogs |
| `plum` | `#2A211C` Cocoa Brown | Cards |
| `ocean` | `#33271F` Mocha | Raised panels |
| `line` | `#49382E` Muted Brown | Borders |
| `violet` | `#B23A2E` Terracotta | Every action that moves an order along |
| `gold`, `sky` | `#F5B52E`, `#FFD16A` | Prices, ratings, links, focus ring |
| `leaf` | `#6B7A3A` Olive | Diet marks and nothing else |
| `ivory` | `#FBF6EE` Warm Cream | Text |
| `oat`, `muted` | `#C8B7A9`, `#9D8B7C` | Secondary and quiet text |
| `coral` | `#EB8F7F` | Warning text. A lighter terracotta, because `#B23A2E` is too dark to read on brown |

The intro film and the opening screen it lands on keep their violet palace. Everything below and after them uses this palette.

`.paper` is a cocoa panel. It redefines `ink`, `ivory`, `paper`, `violet` and `chilli`, so components written for paper read correctly on it. `.torn`, the bill, sets them back: it is the one light surface, because it is the thing you are agreeing to.

## Type

**Cinzel** for headings, with Mukta behind it for ₹, which Cinzel lacks. **Mukta** for everything else. Both are SIL OFL and bundled. Body text is 17px. `.gilt` gives the largest headings a gold finish; put it on the element that holds the text, because a parent's gilt shows even when its children are hidden.

## Shape

The cusped arch is the signature. It is real geometry in the hall and a clip path (`.arch`) around kitchens. On the landing page each restaurant stands behind a doorway that lights up when you approach.

## Film and motion

**Only the intro moves.** Everywhere else there are no entrances, fades, transitions, hover zooms or 3D. Feedback is immediate: a colour change on hover, a disabled button while saving, a still outline while loading, and text that appears as the server sends it.

- The intro runs 18 seconds, in ten shots, from one table of times, `CUE` in `src/three/world/film.ts`. Camera, light, smoke and sound all read it. Nobody speaks. The shots themselves are `TAKES` in `CinematicCamera.tsx`.
- It plays once per browser session. A refresh or a return from another page does not replay it. "Replay the intro" does.
- Nothing makes a sound until the visitor chooses "Enter with sound". Mute and music are remembered.
- With reduced motion on there is no film, and scenes are drawn still. Without WebGL, pictures take their place.
- The hero scene stops when it leaves the screen. Resolution drops by itself when frames run slow.

Asset sources are in [ASSETS.md](ASSETS.md).
