import { createContext, useContext } from 'react'
import * as THREE from 'three'

/** The film clock. Scenes read it every frame, so time passes without re-rendering React. */
export interface Film {
  /** Seconds since the first frame. */
  t: number
  /** 0 black, 1 fully exposed. */
  fade: number
  /** Distance from the lens that is sharp. */
  focus: number
  /** How shallow the focus is. 0 keeps everything sharp and skips the lens pass. */
  blur: number
}
export type FilmRef = { current: Film }

export const FilmContext = createContext<FilmRef>({ current: { t: 0, fade: 1, focus: 10, blur: 0 } })
export const useFilm = () => useContext(FilmContext)

/** The whole film, in seconds. Everything is timed from this table. No one speaks: light, smoke and music tell it. */
export const CUE = {
  low: 2.1, macro: 3.6, side: 5.0, wake: 6.4, ignite: 7.2, emerge: 7.6, formed: 9.7, reveal: 10.0, orbit: 12.4,
  swarm: 12.6, title: 13.8, leave: 16.4, hero: 17.2, end: 18.0,
} as const

export const FLOOR = -2.9
/** Top of the stone platform, where the lamp stands. */
export const PLINTH = FLOOR + 0.92
/** Where the smoke leaves the lamp. */
export const MOUTH = new THREE.Vector3(0, PLINTH + 0.98, 0)

/** 0 before a, 1 after b, smooth between. */
export const ease = (t: number, a: number, b: number) => { const x = Math.min(1, Math.max(0, (t - a) / (b - a))); return x * x * (3 - 2 * x) }
/** Rises to 1 at `at`, then falls away. */
export const pulse = (t: number, at: number, up: number, down: number) => ease(t, at - up, at) * (1 - ease(t, at, at + down))
/** 1 between a and b, with soft ends. */
export const during = (t: number, a: number, b: number, soft = 0.6) => ease(t, a, a + soft) * (1 - ease(t, b - soft, b))

export const seeded = (n: number) => { const x = Math.sin(n * 127.1 + 3.7) * 43758.5453; return x - Math.floor(x) }
