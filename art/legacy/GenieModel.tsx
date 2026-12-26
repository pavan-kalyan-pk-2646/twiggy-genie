import { useGLTF } from '@react-three/drei'
import { useFrame } from '@react-three/fiber'
import { useMemo, useRef } from 'react'
import * as THREE from 'three'
import type { RevealRef } from './magic'
import type { GenieMode } from './support'

const URL = '/models/genie.glb'
type V3 = [number, number, number]
interface Pose { armL: V3; foreL: V3; armR: V3; foreR: V3; head: V3; lean: number }
const REST: V3 = [0, 0, 0]
// Offsets, in radians, from the sculpted pose (left hand raised in greeting, right hand at the waist).
const POSES: Record<GenieMode, Pose> = {
  idle: { armL: REST, foreL: REST, armR: REST, foreR: REST, head: REST, lean: 0 },
  listening: { armL: [0.1, 0, 0.22], foreL: [-0.1, -0.35, 0.35], armR: [0, 0, 0], foreR: REST, head: [0.1, 0.12, -0.17], lean: 0.1 },
  thinking: { armL: [0.35, 0, -0.35], foreL: [0.35, 0, -0.2], armR: [-0.35, 0.15, 0.1], foreR: [-0.2, 0.2, 1.0], head: [-0.17, -0.24, 0.1], lean: -0.03 },
  tool: { armL: [-0.45, 0, 0.35], foreL: [0.1, 0, -0.35], armR: [-0.5, 0, -0.35], foreR: [-0.35, -0.75, 0.55], head: [-0.08, 0, 0], lean: -0.05 },
  speaking: { armL: [-0.12, 0, 0.06], foreL: [0.15, 0.1, -0.12], armR: [-0.12, -0.1, 0], foreR: [-0.15, -0.35, 0.2], head: [0.03, 0, 0], lean: 0.03 },
}

export function GenieModel({ mode, reveal, scale = 1, position = [0, 0, 0], follow = true }: { mode: GenieMode; reveal: RevealRef; scale?: number; position?: V3; follow?: boolean }) {
  const { scene } = useGLTF(URL, false, true)
  const { root, part, base } = useMemo(() => {
    const root = scene.clone(true)
    const part: Record<string, THREE.Object3D> = {}
    root.traverse((o) => { if (o.name) part[o.name] = o })
    const base = Object.fromEntries(Object.entries(part).map(([k, o]) => [k, { r: o.rotation.clone(), s: o.scale.clone() }]))
    return { root, part, base }
  }, [scene])
  const outer = useRef<THREE.Group>(null)
  const live = useRef({ t: 0, blink: 2, pose: structuredClone(POSES.idle), mouth: 1 })

  useFrame(({ pointer }, rawDt) => {
    const dt = Math.min(rawDt, 0.05), L = live.current, P = POSES[mode], k = 5
    L.t += dt
    const t = L.t, d = THREE.MathUtils.damp
    for (const key of ['armL', 'foreL', 'armR', 'foreR', 'head'] as const) for (const i of [0, 1, 2] as const) L.pose[key][i] = d(L.pose[key][i], P[key][i], k, dt)
    L.pose.lean = d(L.pose.lean, P.lean, k, dt)

    const turn = (name: string, x: number, y: number, z: number) => {
      const o = part[name], b = base[name]
      if (o && b) o.rotation.set(b.r.x + x, b.r.y + y, b.r.z + z)
    }
    const s = Math.sin, talk = mode === 'speaking' ? 1 : 0, work = mode === 'tool' ? 1 : 0
    const p = L.pose
    turn('ArmL', p.armL[0] + s(t * 1.3) * 0.03, p.armL[1], p.armL[2] + s(t * 1.1) * 0.04 + work * s(t * 5) * 0.06)
    turn('ForeL', p.foreL[0] + talk * s(t * 4.1) * 0.13, p.foreL[1], p.foreL[2] + s(t * 1.7) * 0.05 + (mode === 'idle' ? Math.max(0, s(t * 0.7)) * s(t * 7) * 0.12 : 0))
    turn('ArmR', p.armR[0], p.armR[1], p.armR[2] - s(t * 1.2 + 1) * 0.03 - work * s(t * 5 + 1) * 0.06)
    turn('ForeR', p.foreR[0] + talk * s(t * 3.3 + 1) * 0.12, p.foreR[1], p.foreR[2] + s(t * 1.5) * 0.03)
    turn('Head', p.head[0] + s(t * 0.9) * 0.025 + talk * s(t * 5.3) * 0.035 - (follow ? pointer.y * 0.12 : 0), p.head[1] + s(t * 0.6) * 0.05 + (follow ? pointer.x * 0.28 : 0), p.head[2] + s(t * 0.75) * 0.02)
    turn('Feather', s(t * 2.1) * 0.06, 0, s(t * 1.6) * 0.07)
    turn('EarringL', s(t * 2) * 0.12, 0, 0)

    L.blink -= dt
    if (L.blink < -0.16) L.blink = 2.2 + (Math.abs(s(t * 91)) * 3)
    const shut = L.blink < 0 ? s((-L.blink / 0.16) * Math.PI) : 0
    turn('LidL', shut * 1.25, 0, 0); turn('LidR', shut * 1.25, 0, 0)

    L.mouth = d(L.mouth, talk ? 0.75 + 0.75 * Math.abs(s(t * 9.5) * s(t * 4.3 + 1)) : mode === 'listening' ? 0.7 : 1, 18, dt)
    if (part.Mouth) part.Mouth.scale.y = base.Mouth!.s.y * L.mouth

    if (outer.current) {
      const g = reveal.current.genie
      outer.current.visible = g > 0.002
      outer.current.scale.set(scale * g, scale * (0.35 + 0.65 * g) * Math.min(1, g * 1.4), scale * g)
      outer.current.position.set(position[0], position[1] + s(t * 1.15) * 0.07 - (1 - g) * 1.5, position[2])
      outer.current.rotation.set(p.lean, (1 - g) * 5 + s(t * 0.5) * 0.06, s(t * 0.8) * 0.02)
    }
  })
  return <group ref={outer}><primitive object={root} /></group>
}
useGLTF.preload(URL, false, true)
