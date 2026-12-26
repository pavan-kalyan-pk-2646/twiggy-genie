import { useTexture } from '@react-three/drei'
import { useFrame, useThree } from '@react-three/fiber'
import gsap from 'gsap'
import { useEffect, useRef } from 'react'
import * as THREE from 'three'
import { useReducedMotion } from '../lib/format'
import { GenieModel } from './GenieModel'
import { PalaceLight, Portal, Smoke, Sparks, type Reveal } from './magic'
import { quality, type GenieMode } from './support'

const ENERGY: Record<GenieMode, number> = { idle: 0, listening: 0.25, thinking: 0.6, tool: 1, speaking: 0.35 }

/** Portal forms -> smoke -> sparks spiral -> Genie materialises while the camera pushes in. Then `onArrived` unfolds the chat. */
export default function GenieScene({ mode, onArrived, brief }: { mode: GenieMode; onArrived: () => void; brief: boolean }) {
  const reveal = useRef<Reveal>({ portal: 0, smoke: 0, genie: 0, energy: 0 })
  const cam = useRef({ z: 11.5, y: 1.7, x: -1.4 })
  const { invalidate, viewport } = useThree()
  const reduced = useReducedMotion()
  const palace = useTexture('/scene/palace.webp', (t) => { t.colorSpace = THREE.SRGBColorSpace })
  const q = quality()
  const arrived = useRef(onArrived)
  arrived.current = onArrived

  useEffect(() => {
    const r = reveal.current, c = cam.current
    if (reduced) {
      Object.assign(r, { portal: 1, smoke: 1, genie: 1 }); Object.assign(c, { z: 8.2, y: 0.55, x: 0 })
      arrived.current(); invalidate()
      return
    }
    const k = brief ? 0.45 : 1
    const tl = gsap.timeline()
    tl.to(r, { portal: 1, duration: 1.5 * k, ease: 'back.out(1.3)' }, 0.1)
      .to(r, { smoke: 1, duration: 1.6 * k, ease: 'power2.out' }, 0.7 * k)
      .to(r, { energy: 1, duration: 0.9 * k, ease: 'power2.in' }, 0.7 * k)
      .to(c, { z: 8.2, y: 0.55, x: 0, duration: 3.4 * k, ease: 'power3.inOut' }, 0)
      .to(r, { genie: 1, duration: 1.5 * k, ease: 'back.out(1.25)' }, 1.7 * k)
      .to(r, { energy: 0, duration: 1.1 * k }, 2.9 * k)
      .call(() => arrived.current(), undefined, 2.7 * k)
    return () => { tl.kill() }
  }, [reduced, brief, invalidate])

  useEffect(() => {
    const tw = gsap.to(reveal.current, { energy: ENERGY[mode], duration: 0.6, delay: reveal.current.genie < 1 ? 3 : 0, overwrite: false, onUpdate: invalidate })
    return () => { tw.kill() }
  }, [mode, invalidate])

  useFrame(({ camera, pointer }, dt) => {
    const c = cam.current, t = Math.min(dt, 0.05)
    // A narrow stage needs more distance to keep the whole figure in view.
    const back = Math.max(0, 1.05 - viewport.aspect) * 4.6
    camera.position.x = THREE.MathUtils.damp(camera.position.x, c.x + pointer.x * 0.35, 4, t)
    camera.position.y = THREE.MathUtils.damp(camera.position.y, c.y + pointer.y * 0.18, 4, t)
    camera.position.z = c.z + back
    camera.lookAt(0, 0.42, 0)
  })

  // Wide enough for the furthest camera position, whatever shape the stage is.
  const tall = 2 * 25.5 * Math.tan(THREE.MathUtils.degToRad(33 / 2)), wide = Math.max(tall * viewport.aspect, tall * (16 / 9)) * 1.32

  return (
    <>
      <PalaceLight />
      <mesh position={[0, 0.3, -14]} scale={[wide, wide * 0.5625, 1]}><planeGeometry /><meshBasicMaterial map={palace} color="#8d86b8" toneMapped={false} /></mesh>
      <Portal reveal={reveal} />
      <GenieModel mode={mode} reveal={reveal} />
      <Smoke count={q.smoke} reveal={reveal} spread={2.6} y={-2.0} z={0.2} />
      <Sparks count={q.particles} reveal={reveal} />
    </>
  )
}
