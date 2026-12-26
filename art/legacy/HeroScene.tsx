import { useTexture } from '@react-three/drei'
import { useFrame, useThree } from '@react-three/fiber'
import gsap from 'gsap'
import { useEffect, useMemo, useRef } from 'react'
import * as THREE from 'three'
import { useReducedMotion } from '../lib/format'
import { GenieModel } from './GenieModel'
import { PalaceLight, Smoke, Sparks, type Reveal } from './magic'
import { quality } from './support'

/** The same cusped arch as the CSS clip path, as real extruded stone with gold piping. */
function useArch() {
  return useMemo(() => {
    const pts = new THREE.Path()
    pts.moveTo(-1, -3.4); pts.lineTo(-1, 0)
    const lobes = 7, top = 1.25
    for (let i = 0; i < lobes; i++) {
      const at = (k: number) => { const a = Math.PI * (1 - k / lobes); return [Math.cos(a), Math.sin(a) * top * (k > 0 && k < lobes ? 1 + 0.1 * Math.exp(-(((a - Math.PI / 2) / 0.3) ** 2)) : 1)] as const }
      const [x1, y1] = at(i + 1), [mx, my] = at(i + 0.5)
      if (i === 3) { pts.quadraticCurveTo(-0.1, top * 1.05, 0, top * 1.24); pts.quadraticCurveTo(0.1, top * 1.05, x1, y1) } else pts.quadraticCurveTo(mx * 1.14, my * 1.14, x1, y1)
    }
    pts.lineTo(1, -3.4)
    const shape = new THREE.Shape([[-6, -3.4], [6, -3.4], [6, 4], [-6, 4]].map(([x, y]) => new THREE.Vector2(x, y)))
    const hole = new THREE.Path(pts.getPoints(14)); hole.closePath(); shape.holes.push(hole)
    const stone = new THREE.ExtrudeGeometry(shape, { depth: 0.05, bevelEnabled: true, bevelSize: 0.012, bevelThickness: 0.02, bevelSegments: 2, curveSegments: 1 })
    const line = new THREE.CatmullRomCurve3(pts.getPoints(14).map((p) => new THREE.Vector3(p.x, p.y, 0.075)), false, 'centripetal')
    return { stone, trim: new THREE.TubeGeometry(line, 260, 0.011, 8), trim2: new THREE.TubeGeometry(line, 260, 0.006, 6) }
  }, [])
}

function Arch() {
  const { stone, trim, trim2 } = useArch()
  const { viewport } = useThree()
  useEffect(() => () => { stone.dispose(); trim.dispose(); trim2.dispose() }, [stone, trim, trim2])
  const v = viewport.getCurrentViewport(undefined, [0, 0, 2.6])
  const wide = v.aspect > 1
  const s = wide ? v.width * 0.47 : v.width * 0.49
  return (
    <group position={[0, wide ? -s * 0.02 : v.height * 0.12, 2.6]} scale={[s, wide ? s * 0.62 : s * 1.1, s]}>
      <mesh geometry={stone}><meshStandardMaterial color="#1c0d4d" roughness={0.75} metalness={0.1} envMapIntensity={0.45} /></mesh>
      <mesh geometry={trim}><meshStandardMaterial color="#F3A629" metalness={1} roughness={0.22} /></mesh>
      <mesh geometry={trim2} scale={[1.035, 1.03, 1]}><meshStandardMaterial color="#F3A629" metalness={1} roughness={0.3} /></mesh>
    </group>
  )
}

const DISHES = ['biryani', 'dosa', 'pizza', 'dessert', 'beverage'] as const
function Dishes({ count, centre, reveal, radius }: { count: number; centre: [number, number]; reveal: { current: Reveal }; radius: number }) {
  const tex = useTexture(DISHES.slice(0, count).map((d) => `/food/${d}-cut.webp`), (t) => { for (const x of [t].flat()) x.colorSpace = THREE.SRGBColorSpace })
  const g = useRef<THREE.Group>(null), t = useRef(0)
  useFrame((_, dt) => {
    t.current += Math.min(dt, 0.05)
    g.current?.children.forEach((o, i) => {
      const a = (i / count) * Math.PI * 2 + t.current * 0.16, z = Math.sin(a)
      o.position.set(centre[0] + Math.cos(a) * radius, centre[1] - 0.35 + Math.sin(t.current * 0.9 + i * 2) * 0.12 - z * 0.42, z * 1.15)
      o.scale.set(1.25, 1, 1).multiplyScalar((1.12 + z * 0.2) * reveal.current.genie)
      o.rotation.z = Math.sin(t.current * 0.6 + i) * 0.05
      o.renderOrder = z > 0 ? 3 : 0
    })
  })
  return <group ref={g}>{tex.map((m, i) => <mesh key={i}><planeGeometry /><meshBasicMaterial map={m} transparent alphaTest={0.02} depthWrite={false} toneMapped={false} /></mesh>)}</group>
}

export default function HeroScene() {
  const reveal = useRef<Reveal>({ portal: 0, smoke: 0, genie: 0, energy: 0.2 })
  const reduced = useReducedMotion()
  const { viewport, invalidate } = useThree()
  const palace = useTexture('/scene/palace.webp', (t) => { t.colorSpace = THREE.SRGBColorSpace })
  const far = useRef<THREE.Mesh>(null)
  const q = quality()
  const wide = viewport.aspect > 1
  const x = wide ? Math.min(2.35, viewport.width * 0.235) : 0
  const size = wide ? 0.88 : 0.5, y = wide ? -0.22 : 1.22

  useEffect(() => {
    if (reduced) { Object.assign(reveal.current, { portal: 1, smoke: 1, genie: 1 }); invalidate(); return }
    const tl = gsap.timeline()
    tl.to(reveal.current, { portal: 1, smoke: 1, duration: 1.6 }, 0.2).to(reveal.current, { genie: 1, duration: 1.6, ease: 'back.out(1.2)' }, 0.7)
    return () => { tl.kill() }
  }, [reduced, invalidate])

  useFrame(({ camera, pointer }, dt) => {
    const t = Math.min(dt, 0.05), down = Math.min(1, window.scrollY / Math.max(1, window.innerHeight))
    camera.position.x = THREE.MathUtils.damp(camera.position.x, pointer.x * 0.3, 3, t)
    camera.position.y = THREE.MathUtils.damp(camera.position.y, 0.1 + pointer.y * 0.15 + down * 0.5, 3, t)
    camera.position.z = THREE.MathUtils.damp(camera.position.z, 9 - down * 1.6, 4, t)
    camera.lookAt(0, 0.05, 0)
  })
  const back = viewport.getCurrentViewport(undefined, [0, 0, -10]) // cover the view with a margin for camera drift
  const bg = Math.max(back.width, back.height * (16 / 9)) * 1.16
  return (
    <>
      <PalaceLight />
      <mesh ref={far} position={[0, wide ? 0.3 : 1.2, -10]} scale={[bg, bg * 0.5625, 1]}><planeGeometry /><meshBasicMaterial map={palace} toneMapped={false} /></mesh>
      <Arch />
      <group position={[x, y, 0]} scale={size}><GenieModel mode="idle" reveal={reveal} /></group>
      <Dishes count={q.dishes} centre={[x, y]} radius={wide ? 1.85 : 1.1} reveal={reveal} />
      <group position={[x * 0.6, wide ? 0 : 0.6, 0.4]}><Smoke count={q.smoke} reveal={reveal} spread={wide ? 4.6 : 2} y={-2.2} /></group>
      <group position={[x, y, 0]}><Sparks count={Math.round(q.particles * 0.6)} reveal={reveal} radius={2.4} height={5.5} /></group>
    </>
  )
}
