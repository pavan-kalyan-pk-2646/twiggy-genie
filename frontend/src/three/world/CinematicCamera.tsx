import { useFrame, useThree } from '@react-three/fiber'
import { useMemo, useRef } from 'react'
import * as THREE from 'three'
import { CUE, ease, FLOOR, pulse, useFilm } from './film'

// time, camera x y z, look-at x y z, lens in degrees, focus distance, depth-of-field strength
export type Shot = readonly [number, number, number, number, number, number, number, number, number, number]
/** Each list is one take. The film cuts between lists and never cuts inside one. The Genie has no back, so cameras stay within 30 degrees of his front. */
export const TAKES: readonly (readonly Shot[])[] = [
  // 1. Extreme wide: the hall, one lamp in the centre, slow dolly in
  [[0, -1.1, -1.5, 21.5, 0.2, 0.5, 0, 42, 20, 0], [CUE.low, 0.2, -1.7, 17, 0, -0.1, 0, 39, 17, 0]],
  // 2. Low angle: the lamp stands over the lens
  [[CUE.low, -2.2, -2.3, 4.5, -0.25, -1.2, 0, 34, 4.7, 0.7], [CUE.macro, -1.5, -2.2, 3.9, -0.2, -1.25, 0, 32, 4.0, 0.8]],
  // 3. Macro: focus travels from the far shoulder of the bowl to the jewels in front
  [[CUE.macro, -0.62, -1.08, 1.72, 0.12, -1.24, 0.3, 27, 1.75, 1.5], [CUE.macro + 0.45, -0.4, -1.1, 1.7, 0.08, -1.25, 0.35, 27, 1.7, 1.5], [CUE.side, 0.1, -1.12, 1.64, 0, -1.27, 0.4, 26, 0.93, 1.5]],
  // 4 to 10. One unbroken move: round the lamp, up with the smoke, round the Genie, onto the title, into the website
  [
    [CUE.side, 3.2, -1.2, 1.9, -0.05, -1.35, 0, 35, 3.7, 0.7], [CUE.wake - 0.3, 1.4, -1.25, 3.4, -0.15, -1.35, 0, 34, 3.7, 0.6], [CUE.ignite, -1.1, -1.45, 3.9, -0.3, -1.25, 0, 35, 4.1, 0.4],
    [CUE.emerge + 0.9, -2.0, -1.9, 6.6, 0, 0, 0, 40, 7, 0], [CUE.formed, -1.7, -2.1, 7.6, 0, 0.75, 0, 39, 8, 0], [CUE.reveal + 1, 0.4, -1.4, 7.7, 0, 0.95, 0, 37, 8, 0],
    [CUE.orbit, 3.5, 0.5, 7.6, 0, 0.75, 0, 36, 8, 0], [CUE.title, 1.3, 0.35, 11.3, 0, 0.3, 0, 34, 11, 0], [CUE.leave, 0.1, 0.25, 12.4, 0, 0.35, 0, 34, 12, 0], [CUE.end, 0, 0.25, 11.6, 0, 0.4, 0, 34, 12, 0],
  ],
]

/** Hermite curve through one take. The camera is already moving when a take begins and still moving when it is cut; only the last one settles. */
export function shotAt(t: number, out: number[]) {
  let n = TAKES.length - 1
  while (n > 0 && t < TAKES[n]![0]![0]) n--
  const keys = TAKES[n]!
  let i = 0
  while (i < keys.length - 2 && t > keys[i + 1]![0]) i++
  const a = keys[i]!, b = keys[i + 1]!, p = keys[i - 1] ?? a, q = keys[i + 2] ?? b, d = b[0] - a[0], u = Math.min(1, Math.max(0, (t - a[0]) / d)), u2 = u * u, u3 = u2 * u
  const settles = q === b && n === TAKES.length - 1
  for (let k = 1; k < 10; k++) {
    const m0 = ((b[k]! - p[k]!) / (b[0] - p[0])) * d, m1 = settles ? 0 : ((q[k]! - a[k]!) / (q[0] - a[0])) * d
    out[k] = (2 * u3 - 3 * u2 + 1) * a[k]! + (u3 - 2 * u2 + u) * m0 + (-2 * u3 + 3 * u2) * b[k]! + (u3 - u2) * m1
  }
}

/** Shoots the film, then settles into the landing-page framing and follows the pointer and the scroll. */
export function CinematicCamera() {
  const film = useFilm(), { size } = useThree(), look = useMemo(() => new THREE.Vector3(), [])
  const o = useRef<number[]>([]), drift = useRef({ x: 0, y: 0, s: 0 })
  useFrame(({ camera, pointer }, raw) => {
    const t = film.current.t, dt = Math.min(raw, 0.05), k = o.current, aspect = size.width / size.height, wide = size.width >= 1024
    shotAt(t, k)
    // A tall window sees less sideways, so step back until the subject fits. Not in the close-up, which should fill the frame.
    const crowd = aspect < 1.25 ? Math.min(2.1, 1.25 / aspect) : 1, close = t >= CUE.macro && t < CUE.side
    const step = close ? 1 : 1 + (crowd - 1) * (0.45 + 0.27 * ease(t, CUE.ignite, CUE.formed))
    for (const i of [1, 2, 3]) k[i] = k[i + 3]! + (k[i]! - k[i + 3]!) * step
    film.current.focus = k[8]! * step; film.current.blur = Math.max(0, k[9]!)
    const home = ease(t, CUE.leave, CUE.end)
    if (home > 0) { // text sits on the left on wide screens and underneath on narrow ones
      const side = wide ? -Math.min(2.9, aspect * 1.6) : 0, back = wide ? Math.max(0, 1.75 - aspect) * 3 : Math.max(0, 1.5 - aspect) * 9.5
      k[1] = k[1]! + side * home; k[4] = k[4]! + side * home; k[3] = k[3]! + back * home
      if (!wide) { k[2] = k[2]! - 1.5 * home; k[5] = k[5]! - (1.5 + Math.max(0, 1 - aspect) * 1.9) * home }
    }
    const d = drift.current, scroll = Math.min(1, window.scrollY / Math.max(1, window.innerHeight)) * home
    d.x = THREE.MathUtils.damp(d.x, pointer.x * 0.42 * home, 2.5, dt); d.y = THREE.MathUtils.damp(d.y, pointer.y * 0.2 * home, 2.5, dt); d.s = THREE.MathUtils.damp(d.s, scroll, 6, dt || 1)
    const shake = 0.035 * pulse(t, CUE.ignite + 0.1, 0.08, 0.6), hand = close ? 0.003 : 0.014 * (1 - home)
    camera.position.set(k[1]! + d.x + Math.sin(t * 0.83) * hand + Math.sin(t * 61) * shake, Math.max(FLOOR + 0.3, k[2]! + d.y + d.s * 0.7 + Math.sin(t * 1.1) * hand + Math.sin(t * 73) * shake), k[3]! - d.s * 2.2)
    const c = camera as THREE.PerspectiveCamera
    c.fov = k[7]!; c.updateProjectionMatrix(); c.lookAt(look.set(k[4]!, k[5]!, k[6]!))
  })
  return null
}
