import { Environment, Lightformer, MeshReflectorMaterial, useTexture } from '@react-three/drei'
import { useFrame } from '@react-three/fiber'
import { useEffect, useMemo, useRef } from 'react'
import * as THREE from 'three'
import { CUE, ease, FLOOR, pulse, seeded, useFilm } from './film'
import { archPanel, flutedShaft, lathe, turned } from './geometry'
import { FLAT, NOISE } from './glsl'
import { Many, type Place } from './Many'
import { lattice, sigilBand, sigilRing } from './patterns'

const SIDE = 5.8, BAY = 6, SPRING = 4.6
const ROWS = [33, 27, 21, 15, 9, 3, -3, -9, -15, -21]
const both = (f: (side: 1 | -1) => Place[]) => ([1, -1] as const).flatMap(f)
const additive = { transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, fog: false } as const

function useStone() {
  const maps = useTexture(['floor', 'pillar', 'wall'].flatMap((n) => ['', '-normal', '-rough'].map((k) => `/textures/${n}${k}.webp`)))
  return useMemo(() => {
    maps.forEach((t, i) => { t.wrapS = t.wrapT = THREE.RepeatWrapping; t.anisotropy = 8; if (i % 3 === 0) t.colorSpace = THREE.SRGBColorSpace; t.needsUpdate = true })
    const set = (i: number, x: number, y: number) => { const [map, normalMap, roughnessMap] = maps.slice(i * 3, i * 3 + 3).map((t) => { const c = t.clone(); c.repeat.set(x, y); return c }); return { map: map!, normalMap: normalMap!, roughnessMap: roughnessMap! } }
    return { floor: set(0, 9, 9), pillar: set(1, 2, 3), trim: set(1, 1, 1), wall: set(2, 0.16, 0.16), aisle: set(2, 9, 2) }
  }, [maps])
}

/** Hall of fluted pillars and cusped arches, running from the entrance to the far gate. Real geometry, instanced. */
export function PalaceEnvironment({ rich, reflections = rich }: { rich: boolean; reflections?: boolean }) {
  const film = useFilm(), stone = useStone()
  const geo = useMemo(() => ({
    shaft: flutedShaft(0.72, SPRING - FLOOR - 1.9),
    base: turned([[0, 0], [1.16, 0], [1.16, 0.28], [1.04, 0.34], [1.04, 0.5], [1.1, 0.56], [1.08, 0.66], [0.9, 0.74], [0.86, 0.84], [0.92, 0.9], [0.88, 0.98], [0.74, 1.02]]),
    capital: turned([[0.62, 0], [0.76, 0.05], [0.76, 0.13], [0.66, 0.19], [0.7, 0.3], [0.92, 0.5], [1.0, 0.56], [1.0, 0.64], [0.9, 0.7], [1.14, 0.82], [1.14, 0.98], [0, 0.98]]),
    ring: new THREE.TorusGeometry(0.76, 0.05, 10, 56), band: new THREE.CylinderGeometry(0.735, 0.735, 0.36, 56, 1, true),
    side: archPanel(BAY / 2, 2.12, 4.6, 0.9), rib: archPanel(SIDE + 0.4, 4.75, 7.2, 0.62, 0.92), gate: archPanel(11, 3.7, 13, 1.4, 1.2),
    window: new THREE.PlaneGeometry(2.6, 5.4), post: new THREE.BoxGeometry(1, 1, 1),
  }), [])
  const mat = useMemo(() => {
    const rock = (o: THREE.MeshStandardMaterialParameters) => new THREE.MeshStandardMaterial({ roughness: 0.62, metalness: 0.12, normalScale: new THREE.Vector2(1.1, 1.1), envMapIntensity: 0.7, ...o })
    return {
      pillar: rock({ ...stone.pillar, color: '#a08fa6', roughness: 0.5 }), carved: rock({ ...stone.trim, color: '#a08f9e' }), wall: rock({ ...stone.wall, color: '#7d759f' }), aisle: rock({ ...stone.aisle, color: '#5a5478' }),
      gold: new THREE.MeshStandardMaterial({ color: '#c8892c', metalness: 1, roughness: 0.3, envMapIntensity: 1.3 }),
      band: new THREE.MeshStandardMaterial({ color: '#0c0818', metalness: 0.6, roughness: 0.4, emissive: '#5a7dff', emissiveMap: sigilBand(), emissiveIntensity: 0 }),
      glow: new THREE.MeshBasicMaterial({ ...additive, map: lattice(), color: '#ff9a3c' }),
    }
  }, [stone])
  useEffect(() => () => { Object.values(geo).forEach((g) => ('stone' in g ? Object.values(g).forEach((x) => x.dispose()) : g.dispose())); Object.values(mat).forEach((m) => m.dispose()) }, [geo, mat])

  const at = useMemo(() => {
    const rows = rich ? ROWS : ROWS.filter((z) => z < 28)
    const col = (y: number): Place[] => both((s) => rows.map((z) => [s * SIDE, y, z]))
    const shaftY = FLOOR + 1.0 + (SPRING - FLOOR - 1.9) / 2
    return {
      base: col(FLOOR), shaft: col(shaftY), capital: col(SPRING - 0.94), band: [...col(FLOOR + 1.35), ...col(SPRING - 1.35)],
      rings: [1.1, 1.6, SPRING - FLOOR - 1.6, SPRING - FLOOR - 1.1].flatMap((h) => col(FLOOR + h)).map((p) => [p[0], p[1], p[2], 0, 1, Math.PI / 2] as Place),
      side: both((s) => rows.slice(1).map((z) => [s * SIDE, SPRING, z + BAY / 2, Math.PI / 2])),
      rib: rows.map((z) => [0, SPRING + 1.2, z] as Place),
      window: both((s) => rows.slice(1).map((z) => [s * 9.55, 0.7, z + BAY / 2, -s * Math.PI / 2])),
    }
  }, [rich])

  const time = useRef(0)
  useFrame(({ scene }, dt) => {
    const t = film.current.t; time.current += Math.min(dt, 0.05)
    const lit = ease(t, 0, 1.5) * 0.5 + ease(t, CUE.ignite, CUE.emerge) * 0.2 + ease(t, CUE.leave, CUE.end) * 0.5
    mat.band.emissiveIntensity = (0.15 + 0.85 * lit) * (0.8 + 0.2 * Math.sin(time.current * 1.4)) + 2 * pulse(t, CUE.ignite + 0.4, 0.3, 1.6)
    mat.glow.color.setRGB(1, 0.3, 0.05).multiplyScalar(0.08 + 0.34 * lit)
    scene.environmentIntensity = 0.12 + 0.55 * lit
  })

  return (
    <>
      <color attach="background" args={['#04020b']} /><fogExp2 attach="fog" args={['#0b0720', 0.031]} />
      <Environment resolution={128} frames={1}>
        <color attach="background" args={['#070314']} />
        <Lightformer intensity={7} color="#ffd9a0" position={[-3, 3, 4]} scale={[2.5, 1.4, 1]} /><Lightformer intensity={5} color="#7a3dff" position={[4, 1, -1]} scale={[1.4, 5, 1]} />
        <Lightformer intensity={5} color="#2f7dff" position={[-4, 0, -2]} scale={[1.2, 5, 1]} /><Lightformer intensity={4} color="#ff9a3a" position={[0, -3, 2]} scale={[4, 0.7, 1]} /><Lightformer intensity={3} color="#ffe6bd" position={[2, 4, 1]} scale={[0.6, 0.6, 1]} />
      </Environment>

      <Many geometry={geo.base} material={mat.carved} at={at.base} /><Many geometry={geo.shaft} material={mat.pillar} at={at.shaft} /><Many geometry={geo.capital} material={mat.carved} at={at.capital} />
      <Many geometry={geo.ring} material={mat.gold} at={at.rings} /><Many geometry={geo.band} material={mat.band} at={at.band} />
      <Many geometry={geo.side.stone} material={mat.wall} at={at.side} /><Many geometry={geo.side.trim} material={mat.gold} at={at.side} /><Many geometry={geo.side.back} material={mat.gold} at={at.side} />
      <Many geometry={geo.rib.stone} material={mat.wall} at={at.rib} /><Many geometry={geo.rib.trim} material={mat.gold} at={at.rib} />
      <Many geometry={geo.window} material={mat.glow} at={at.window} />
      {[-1, 1].map((s) => <mesh key={s} position={[s * 9.8, 4, 4]} rotation={[0, -s * Math.PI / 2, 0]} material={mat.aisle}><planeGeometry args={[66, 14]} /></mesh>)}
      <group position={[0, 0.6, -26]}>
        <mesh geometry={geo.gate.stone} material={mat.wall} /><mesh geometry={geo.gate.trim} material={mat.gold} />
        {[-1, 1].map((s) => <mesh key={s} position={[s * 7.35, FLOOR - 0.6 + 1.75, 0]} scale={[7.3, 3.5, 1.4]} geometry={geo.post} material={mat.carved} />)}
      </group>
      <Gate />
      <mesh position={[0, FLOOR, 4]} rotation={[-Math.PI / 2, 0, 0]} receiveShadow>
        <planeGeometry args={[30, 66]} />
        {reflections
          ? <MeshReflectorMaterial resolution={640} mirror={0.6} mixBlur={3.2} mixStrength={3.4} blur={[180, 60]} depthScale={0.5} minDepthThreshold={0.4} maxDepthThreshold={1.3} color="#4b4468" metalness={0.45} roughness={0.7} {...stone.floor} normalScale={new THREE.Vector2(0.35, 0.35)} />
          : <meshStandardMaterial color="#4b4468" metalness={0.55} roughness={0.5} {...stone.floor} />}
      </mesh>
      <Mist rich={rich} />
      <Platform stone={mat.carved} gold={mat.gold} />
      <Treasure rich={rich} gold={mat.gold} />
      {([[-4.35, 0.2, 1], [4.35, 0.2, 1], [-4.35, 12, 0], [4.35, 12, 0], [-4.35, 24, 0], [4.35, 24, 0]] as const).filter(([, z]) => rich || z < 20).map(([x, z, light], i) => <Brazier key={i} x={x} z={z} light={!!light} seed={i} metal={mat.gold} />)}
    </>
  )
}

/** Moonlit haze beyond the far gate, with shafts of light coming through it. */
function Gate() {
  const film = useFilm()
  const [far, near] = useMemo(() => [1.7, 0.25].map((b) => new THREE.ShaderMaterial({ ...additive, uniforms: { t: { value: 0 }, a: { value: 0 }, b: { value: b } }, vertexShader: FLAT, fragmentShader: `uniform float t,a,b;varying vec2 vUv;${NOISE}
    void main(){vec2 u=vUv;float f=fbm(u*vec2(3.,2.)+vec2(t*.02,-t*.03));float rays=n(vec2((u.x-.5)/(1.25-u.y)*9.+t*.05,1.))*n(vec2((u.x-.5)/(1.25-u.y)*21.-t*.04,4.));
    vec3 c=mix(vec3(.01,.05,.20),vec3(.09,.02,.30),u.y+f*.4)*(.25+f)*b+vec3(.30,.17,.62)*rays*.62*u.y*u.y;gl_FragColor=vec4(c*smoothstep(0.,.35,u.y)*smoothstep(1.,.6,u.y)*smoothstep(.0,.42,u.x)*smoothstep(1.,.58,u.x),a);}` })) as [THREE.ShaderMaterial, THREE.ShaderMaterial], [])
  useEffect(() => () => { far.dispose(); near.dispose() }, [far, near])
  useFrame((_, dt) => { for (const m of [far, near]) { m.uniforms.t!.value += Math.min(dt, 0.05); m.uniforms.a!.value = 0.25 + 0.75 * ease(film.current.t, 0.5, 4) } })
  return <><mesh position={[0, 1.4, -27.4]} material={far}><planeGeometry args={[13, 11]} /></mesh><mesh position={[0, 1.2, -17]} scale={[1.7, 1.3, 1]} material={near}><planeGeometry args={[9, 9]} /></mesh></>
}

/** Fog lying along the floor. */
function Mist({ rich }: { rich: boolean }) {
  const m = useMemo(() => new THREE.ShaderMaterial({ transparent: true, depthWrite: false, uniforms: { t: { value: 0 } }, vertexShader: FLAT, fragmentShader: `uniform float t;varying vec2 vUv;${NOISE}
    void main(){vec2 u=vUv;float f=fbm(u*vec2(6.,1.6)+vec2(t*.05,-t*.015)+fbm(u*3.-t*.03));float d=smoothstep(.36,.8,f)*smoothstep(1.,.1,u.y)*smoothstep(0.,.14,u.y)*smoothstep(0.,.12,u.x)*smoothstep(1.,.88,u.x);
    gl_FragColor=vec4(mix(vec3(.012,.008,.05),vec3(.012,.035,.09),f),d*.5);}` }), [])
  useEffect(() => () => m.dispose(), [m])
  useFrame((_, dt) => { m.uniforms.t!.value += Math.min(dt, 0.05) })
  return <>{(rich ? [22, 14, 7, -4, -11, -19] : [10, -5, -16]).map((z, i) => <mesh key={z} position={[i % 2 ? 0.8 : -0.8, FLOOR + 1.05, z]} material={m} renderOrder={1}><planeGeometry args={[19, 2.3]} /></mesh>)}</>
}

/** Stepped stone dais with a ring of sigils that wakes with the lamp. */
function Platform({ stone, gold }: { stone: THREE.Material; gold: THREE.Material }) {
  const film = useFilm(), spin = useRef<THREE.Mesh>(null)
  const ring = useMemo(() => new THREE.MeshBasicMaterial({ ...additive, map: sigilRing(), color: '#000' }), [])
  const edge = useMemo(() => { const map = sigilBand().clone(); map.repeat.set(2, 1); return new THREE.MeshBasicMaterial({ ...additive, map, color: '#000' }) }, [])
  useEffect(() => () => { ring.dispose(); edge.map?.dispose(); edge.dispose() }, [ring, edge])
  useFrame((_, dt) => {
    const t = film.current.t, on = 0.12 * ease(t, 0, 2) + 0.8 * ease(t, CUE.wake, CUE.ignite) + 2.2 * pulse(t, CUE.ignite + 0.2, 0.3, 1.5)
    const warm = 1 - ease(t, CUE.ignite, CUE.formed) * 0.75
    ring.color.setRGB(0.35 + 0.65 * warm, 0.42 + 0.1 * warm, 1.1 - warm * 0.95).multiplyScalar(on); edge.color.copy(ring.color)
    if (spin.current) spin.current.rotation.z += Math.min(dt, 0.05) * 0.12
  })
  return (
    <group position={[0, FLOOR, 0]}>
      {[[2.55, 0.3, 0.15], [2.1, 0.3, 0.45], [1.68, 0.32, 0.76]].map(([r, h, y]) => <mesh key={r} position={[0, y!, 0]} rotation={[0, Math.PI / 8, 0]} material={stone} castShadow receiveShadow><cylinderGeometry args={[r! * 0.985, r!, h!, 8]} /></mesh>)}
      {[[2.52, 0.3], [2.07, 0.6], [1.66, 0.92]].map(([r, y]) => <mesh key={r} position={[0, y!, 0]} rotation={[Math.PI / 2, 0, Math.PI / 8]} material={gold}><torusGeometry args={[r!, 0.022, 8, 8]} /></mesh>)}
      <mesh position={[0, 0.76, 0]} rotation={[0, Math.PI / 8, 0]} material={edge}><cylinderGeometry args={[1.685, 1.7, 0.24, 8, 1, true]} /></mesh>
      <mesh ref={spin} position={[0, 0.935, 0]} rotation={[-Math.PI / 2, 0, 0]} material={ring}><planeGeometry args={[3, 3]} /></mesh>
    </group>
  )
}

const CHESTS = [[-3.35, 0.9, 0.5], [3.35, 0.9, -0.5]] as const
/** Coins heaped against the dais, two open chests, and cut stones. */
function Treasure({ rich, gold }: { rich: boolean; gold: THREE.Material }) {
  const g = useMemo(() => ({ coin: new THREE.CylinderGeometry(0.085, 0.085, 0.018, rich ? 18 : 10), gem: new THREE.OctahedronGeometry(0.1, 0), box: new THREE.BoxGeometry(1, 1, 1), lid: new THREE.CylinderGeometry(0.5, 0.5, 1, 20, 1, false, 0, Math.PI), strap: new THREE.CylinderGeometry(0.5, 0.5, 1, 20, 1, true, 0, Math.PI) }), [rich])
  const m = useMemo(() => ({
    wood: new THREE.MeshStandardMaterial({ side: THREE.DoubleSide, color: '#4a2817', roughness: 0.55, metalness: 0.15 }), coin: new THREE.MeshStandardMaterial({ color: '#ffffff', metalness: 1, roughness: 0.28, envMapIntensity: 1.5 }),
    gem: new THREE.MeshPhysicalMaterial({ color: '#ffffff', roughness: 0.05, metalness: 0.1, clearcoat: 1, envMapIntensity: 2.4, flatShading: true }),
  }), [])
  useEffect(() => () => { Object.values(g).forEach((x) => x.dispose()); Object.values(m).forEach((x) => x.dispose()) }, [g, m])
  const { coins, gems } = useMemo(() => {
    const r = seeded, coins: Place[] = [], gems: Place[] = [], n = rich ? 2100 : 700
    const heap = (x: number, z: number) => FLOOR + Math.max(0, 0.62 * Math.exp(-((Math.hypot(x, z) - 2.2) ** 2) / 0.55) * (0.55 + 0.45 * Math.sin(Math.atan2(z, x) * 3 + 1)))
    for (let i = 0; i < n; i++) {
      const a = r(i) * Math.PI * 2, d = 2.15 + 2.1 * r(i + 0.31) ** 1.9, x = Math.cos(a) * d, z = Math.sin(a) * d
      coins.push([x, heap(x, z) * 1 + 0.012 + r(i + 0.5) * 0.03, z, r(i + 0.7) * 6, 1, (r(i + 0.2) - 0.5) * 1.5, (r(i + 0.9) - 0.5) * 1.5])
      if (i % 26 === 0) gems.push([x, heap(x, z) + 0.07, z, r(i + 0.4) * 6, 0.7 + r(i + 0.6) * 0.9, r(i + 0.1), 0])
    }
    for (const [cx, cz, turn] of CHESTS) for (let i = 0; i < (rich ? 230 : 90); i++) {
      const u = (r(i + cx) - 0.5) * 1.15, v = (r(i + cx + 0.4) - 0.5) * 0.62, y = FLOOR + 0.62 + 0.24 * (1 - (u / 0.6) ** 2) * (1 - (v / 0.36) ** 2) * (0.7 + 0.3 * r(i + 0.8)), c = Math.cos(turn), s = Math.sin(turn)
      const p: Place = [cx + u * c + v * s, y, cz - u * s + v * c, r(i) * 6, 1, (r(i + 0.2) - 0.5) * 2, (r(i + 0.9) - 0.5) * 2]
      if (i % 5) coins.push(p); else gems.push([p[0], p[1] + 0.05, p[2], p[3], 0.8 + r(i) * 0.5, r(i + 0.2)])
    }
    return { coins, gems }
  }, [rich])
  const coinTint = useMemo(() => (i: number) => new THREE.Color().setHSL(0.095 + seeded(i) * 0.022, 0.78, 0.4 + seeded(i + 0.5) * 0.16), [])
  const gemTint = useMemo(() => (i: number) => ['#d0123a', '#0a8fd0', '#12b27a', '#8a3cff', '#ffb52e'][i % 5]!, [])
  return (
    <>
      <Many geometry={g.coin} material={m.coin} at={coins} tint={coinTint} /><Many geometry={g.gem} material={m.gem} at={gems} tint={gemTint} />
      {CHESTS.map(([x, z, turn]) => (
        <group key={x} position={[x, FLOOR, z]} rotation={[0, turn, 0]}>
          <mesh geometry={g.box} material={m.wood} position={[0, 0.33, 0]} scale={[1.36, 0.66, 0.8]} castShadow />
          <group position={[0, 0.68, -0.4]} rotation={[-1.75, 0, 0]}><mesh geometry={g.lid} material={m.wood} position={[0, 0, 0.4]} rotation={[0, 0, Math.PI / 2]} scale={[0.8, 1.36, 0.8]} />{[-0.6, 0, 0.6].map((k) => <mesh key={k} geometry={g.strap} material={gold} position={[k, 0, 0.4]} rotation={[0, 0, Math.PI / 2]} scale={[0.81, 0.07, 0.81]} />)}</group>
          {[-0.62, 0, 0.62].map((k) => <mesh key={k} geometry={g.box} material={gold} position={[k, 0.33, 0]} scale={[0.07, 0.68, 0.83]} />)}
          {[0.03, 0.64].map((k) => <mesh key={k} geometry={g.box} material={gold} position={[0, k, 0]} scale={[1.4, 0.05, 0.84]} />)}
          <mesh geometry={g.box} material={gold} position={[0, 0.5, 0.42]} scale={[0.2, 0.22, 0.05]} />
        </group>
      ))}
    </>
  )
}

function Brazier({ x, z, light, seed, metal }: { x: number; z: number; light: boolean; seed: number; metal: THREE.Material }) {
  const film = useFilm(), lamp = useRef<THREE.PointLight>(null), flames = useRef<THREE.Group>(null)
  const body = useMemo(() => lathe([[0, 0], [0.42, 0], [0.44, 0.08], [0.2, 0.2], [0.12, 0.45], [0.2, 0.62], [0.11, 0.8], [0.12, 1.15], [0.24, 1.3], [0.5, 1.46], [0.62, 1.64], [0.64, 1.72], [0.56, 1.7], [0.3, 1.56], [0, 1.52]], 36, 60), [])
  const fire = useMemo(() => new THREE.ShaderMaterial({ ...additive, side: THREE.DoubleSide, uniforms: { t: { value: seed * 3.1 }, a: { value: 0 } }, vertexShader: FLAT, fragmentShader: `uniform float t,a;varying vec2 vUv;${NOISE}
    void main(){vec2 u=vec2((vUv.x-.5)*2.,vUv.y);float f=fbm(vec2(u.x*2.6,u.y*2.2-t*1.7));u.x+=(f-.5)*1.1*u.y;float w=.72*pow(1.-u.y,.75)*(.55+f*.7);float d=smoothstep(w,w*.1,abs(u.x))*smoothstep(0.,.07,u.y)*smoothstep(1.,.35,u.y+f*.28);
    vec3 c=mix(vec3(1.,.07,.005),vec3(1.,.46,.08),smoothstep(.2,1.,d));gl_FragColor=vec4(c*(.7+1.1*d),d*a);}` }), [seed])
  useEffect(() => () => { body.dispose(); fire.dispose() }, [body, fire])
  useFrame(({ camera }, dt) => {
    const t = film.current.t, on = ease(t, 0.8 + (24 - z) * 0.08, 2.4 + (24 - z) * 0.08); fire.uniforms.t!.value += Math.min(dt, 0.05); fire.uniforms.a!.value = on
    const k = fire.uniforms.t!.value
    if (lamp.current) lamp.current.intensity = on * 26 * (1 + 0.14 * Math.sin(k * 13) + 0.1 * Math.sin(k * 21 + 1))
    if (flames.current) flames.current.rotation.y = Math.atan2(camera.position.x - x, camera.position.z - z)
  })
  return (
    <group position={[x, FLOOR, z]}>
      <mesh geometry={body} material={metal} castShadow />
      <group ref={flames} position={[0, 2.3, 0]}><mesh material={fire} renderOrder={2}><planeGeometry args={[1.15, 1.5]} /></mesh><mesh material={fire} position={[0.1, -0.16, 0.12]} scale={[0.7, 0.7, 1]} renderOrder={2}><planeGeometry args={[1.15, 1.5]} /></mesh></group>
      {light && <pointLight ref={lamp} position={[0, 2.4, 0.3]} color="#ff8a32" distance={13} decay={1.8} />}
    </group>
  )
}
