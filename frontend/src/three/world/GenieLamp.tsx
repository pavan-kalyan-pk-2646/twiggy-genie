import { useFrame } from '@react-three/fiber'
import { useEffect, useMemo, useRef } from 'react'
import * as THREE from 'three'
import { CUE, ease, PLINTH, pulse, useFilm } from './film'
import { lathe } from './geometry'
import { engraving } from './patterns'

const curve = (p: number[][]) => new THREE.CatmullRomCurve3(p.map(([x, y]) => new THREE.Vector3(x, y, 0)))
/** A tube whose thickness changes along its length. */
function horn(p: number[][], radius: (k: number) => number, segments = 90) {
  const line = curve(p), g = new THREE.TubeGeometry(line, segments, 1, 28), a = g.attributes.position as THREE.BufferAttribute, c = new THREE.Vector3(), v = new THREE.Vector3()
  for (let i = 0; i <= segments; i++) { line.getPointAt(i / segments, c); const s = radius(i / segments); for (let j = 0; j <= 28; j++) { const k = i * 29 + j; v.fromBufferAttribute(a, k).sub(c).multiplyScalar(s).add(c); a.setXYZ(k, v.x, v.y, v.z) } }
  g.computeVertexNormals()
  return g
}

/** Where smoke leaves the spout, in world space. */
export const SPOUT = new THREE.Vector3(-1.52, PLINTH + 1.0, 0)

/** Antique gold oil lamp: turned body, chased relief, jewelled girdle. It trembles, glows from inside and lifts its lid. */
export function GenieLamp({ still }: { still?: boolean }) {
  const film = useFilm(), body = useRef<THREE.Group>(null), lid = useRef<THREE.Group>(null)
  const geo = useMemo(() => ({
    foot: lathe([[0, 0], [0.5, 0], [0.53, 0.04], [0.5, 0.09], [0.36, 0.13], [0.2, 0.2], [0.13, 0.29], [0.17, 0.35], [0.13, 0.4]], 80, 80),
    bowl: lathe([[0.13, 0.38], [0.3, 0.42], [0.56, 0.51], [0.71, 0.62], [0.74, 0.7], [0.66, 0.79], [0.46, 0.87], [0.33, 0.9], [0.3, 0.93]], 112, 90),
    lid: lathe([[0.33, 0], [0.35, 0.025], [0.3, 0.07], [0.21, 0.15], [0.14, 0.26], [0.07, 0.31], [0.05, 0.35], [0.1, 0.39], [0.1, 0.42], [0.045, 0.46], [0.065, 0.51], [0.03, 0.57], [0.012, 0.68], [0, 0.7]], 72, 100),
    spout: horn([[-0.46, 0.63], [-0.78, 0.62], [-1.06, 0.72], [-1.3, 0.9], [-1.54, 0.98]], (k) => 0.2 * (1 - 0.72 * k ** 0.75) + (k > 0.9 ? (k - 0.9) * 0.32 : 0)),
    grip: horn([[0.56, 0.72], [0.84, 0.92], [1.08, 1.14], [1.34, 1.06], [1.36, 0.76], [1.14, 0.62], [0.96, 0.72], [1.02, 0.86], [1.13, 0.83]], (k) => 0.062 - 0.036 * k),
    curl: horn([[1.33, 1.0], [1.5, 1.14], [1.46, 1.3], [1.34, 1.26], [1.37, 1.18]], (k) => 0.034 - 0.022 * k, 40),
    bead: new THREE.SphereGeometry(0.036, 16, 12), jewel: new THREE.SphereGeometry(0.05, 20, 14),
  }), [])
  const mat = useMemo(() => {
    const relief = engraving(), band = relief.clone(); band.repeat.set(2, 1)
    const long = relief.clone(); long.repeat.set(1.5, 0.5); long.rotation = Math.PI / 2
    const metal = (map: THREE.Texture, bump: number) => new THREE.MeshStandardMaterial({ map, bumpMap: map, bumpScale: bump, color: new THREE.Color('#c9862a').multiplyScalar(1.75), metalness: 1, roughness: 0.27, envMapIntensity: 1.7, emissive: '#ff7a1c', emissiveMap: map, emissiveIntensity: 0 })
    return { chased: metal(band, 3.2), long: metal(long, 1.6), plain: new THREE.MeshStandardMaterial({ color: '#d99a38', metalness: 1, roughness: 0.22, envMapIntensity: 1.6 }),
      ruby: new THREE.MeshPhysicalMaterial({ color: '#c00f2a', roughness: 0.06, clearcoat: 1, emissive: '#7a0418', emissiveIntensity: 0.7, envMapIntensity: 2 }), azure: new THREE.MeshPhysicalMaterial({ color: '#0a6fd0', roughness: 0.06, clearcoat: 1, emissive: '#053a8a', emissiveIntensity: 0.8, envMapIntensity: 2 }) }
  }, [])
  useEffect(() => () => { Object.values(geo).forEach((g) => g.dispose()); mat.chased.map!.dispose(); mat.long.map!.dispose(); Object.values(mat).forEach((m) => m.dispose()) }, [geo, mat])

  useFrame(() => {
    const t = still ? 100 : film.current.t
    const shake = ease(t, CUE.wake, CUE.ignite) * (1 - ease(t, CUE.ignite + 0.3, CUE.ignite + 1.4)), open = ease(t, CUE.ignite, CUE.ignite + 1.2) * (1 - ease(t, CUE.leave, CUE.end))
    if (body.current) { body.current.position.set(Math.sin(t * 71) * 0.012 * shake, PLINTH + Math.abs(Math.sin(t * 53)) * 0.014 * shake, Math.sin(t * 61) * 0.01 * shake); body.current.rotation.z = Math.sin(t * 47) * 0.022 * shake }
    if (lid.current) { lid.current.position.set(0.28 * open, 0.93 + open * (0.34 + 0.04 * Math.sin(t * 2.1)) + Math.abs(Math.sin(t * 67)) * 0.02 * shake, 0.1 * open); lid.current.rotation.set(0.15 * open, t * 0.25 * open, -0.5 * open) }
    const heat = 0.5 * ease(t, CUE.wake, CUE.ignite) * (1 - 0.72 * ease(t, CUE.emerge, CUE.formed)) + 0.55 * pulse(t, CUE.ignite + 0.1, 0.25, 1.2)
    mat.chased.emissiveIntensity = mat.long.emissiveIntensity = (still ? 0.03 : heat) * (1 + 0.15 * Math.sin(t * 19))
  })
  return (
    <group ref={body} position={[0, PLINTH, 0]}>
      <mesh geometry={geo.foot} material={mat.chased} castShadow /><mesh geometry={geo.bowl} material={mat.chased} castShadow receiveShadow />
      <mesh geometry={geo.spout} material={mat.long} castShadow /><mesh geometry={geo.grip} material={mat.plain} castShadow /><mesh geometry={geo.curl} material={mat.plain} />
      {[[0.745, 0.67], [0.75, 0.73], [0.5, 0.86]].map(([r, y]) => <mesh key={y} position={[0, y!, 0]} rotation={[Math.PI / 2, 0, 0]} material={mat.plain}><torusGeometry args={[r!, 0.013, 10, 110]} /></mesh>)}
      {Array.from({ length: 16 }, (_, i) => { const a = (i / 16) * Math.PI * 2; return <mesh key={i} geometry={i % 2 ? geo.bead : geo.jewel} material={i % 2 ? mat.plain : i % 4 ? mat.azure : mat.ruby} position={[Math.cos(a) * 0.748, 0.7, Math.sin(a) * 0.748]} /> })}
      <group ref={lid} position={[0, 0.93, 0]}><mesh geometry={geo.lid} material={mat.chased} castShadow /></group>
    </group>
  )
}
