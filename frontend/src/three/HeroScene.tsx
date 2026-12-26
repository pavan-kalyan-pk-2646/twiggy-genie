import { useTexture } from '@react-three/drei'
import { useFrame, useThree } from '@react-three/fiber'
import { useEffect, useMemo, useRef } from 'react'
import * as THREE from 'three'
import { audio } from '../audio/AudioController'
import { useReducedMotion } from '../lib/format'
import { CinematicCamera } from './world/CinematicCamera'
import { CUE, ease, FilmContext, pulse, useFilm, type Film, type FilmRef } from './world/film'
import { GenieCharacter, type Direction, type PoseName } from './world/GenieCharacter'
import { GenieLamp, SPOUT } from './world/GenieLamp'
import { GenieSmoke } from './world/GenieSmoke'
import { FLAT } from './world/glsl'
import { Dust, Embers } from './world/MagicParticles'
import { PalaceEnvironment } from './world/PalaceEnvironment'
import { PostFX } from './world/PostFX'
import { Title3D } from './world/Title3D'
import { quality } from './support'

export type Phase = 'film' | 'title' | 'leave' | 'hero'
export interface FilmProps {
  /** Play from the start, or open on the finished hall. */
  play: boolean
  /** Wait in the dark until the visitor begins. */
  hold: boolean
  /** Goes up by one each time the visitor skips. */
  skip: number
  /** Goes up by one to start the film again. */
  take: number
  onPhase: (p: Phase) => void
  /** The scene is loaded and its shaders are built. */
  onReady: () => void
}

/** Runs the clock and fires each sound once. */
function Director({ play, hold, skip, take, onPhase, film }: FilmProps & { film: FilmRef }) {
  const reduced = useReducedMotion(), said = useRef({ phase: '' as Phase | '', skip: 0, take: 0, last: play ? -1 : Infinity })
  const cues = useMemo<[number, () => void][]>(() => [
    [CUE.wake, () => void audio.effect('wake')], [CUE.ignite, () => void audio.effect('ignite')], [CUE.emerge - 0.2, () => void audio.effect('emerge')], [CUE.title - 2.1, () => void audio.effect('title')],
  ], [])
  // Lets a developer (and the poster script) jump to a moment: window.__film.current.t = 20
  useEffect(() => { if (import.meta.env.DEV) (window as unknown as { __film?: FilmRef }).__film = film }, [film])
  useFrame((_, raw) => {
    const f = film.current, S = said.current
    if (skip !== S.skip) { S.skip = skip; f.t = Math.max(f.t, CUE.end); f.fade = 0; S.last = Infinity }
    if (take !== S.take) { S.take = take; f.t = f.fade = 0; S.last = -1 }
    if (hold) { f.fade = 0; return }
    f.fade = reduced ? 1 : Math.min(1, f.fade + Math.min(raw, 0.05) * 1.1)
    if (!reduced) f.t += Math.min(raw, 0.25)
    if (f.t > S.last) for (const [at, fire] of cues) if (at > S.last && at <= f.t) fire()
    if (S.last !== Infinity) S.last = Math.max(S.last, f.t)
    const phase: Phase = f.t < CUE.title - 0.2 ? 'film' : f.t < CUE.leave ? 'title' : f.t < CUE.hero ? 'leave' : 'hero'
    if (phase !== S.phase) onPhase(S.phase = phase)
  }, -2)
  return null
}

function Lights({ shadows }: { shadows: boolean }) {
  const film = useFilm(), lamp = useRef<THREE.PointLight>(null), key = useRef<THREE.SpotLight>(null), rimA = useRef<THREE.PointLight>(null), rimB = useRef<THREE.PointLight>(null), cool = useRef<THREE.PointLight>(null), warm = useRef<THREE.PointLight>(null), sky = useRef<THREE.HemisphereLight>(null)
  useFrame(({ camera }) => {
    const t = film.current.t, flick = 1 + 0.1 * Math.sin(t * 17) + 0.06 * Math.sin(t * 29), born = ease(t, CUE.emerge + 0.4, CUE.formed), full = ease(t, CUE.leave, CUE.end), walk = 1 - ease(t, CUE.low, CUE.emerge) * 0.8
    // He arrives as a silhouette: the lights behind him come up first, and the light on his face only at the reveal.
    const shown = ease(t, CUE.reveal, CUE.reveal + 1.7), dark = ease(t, CUE.emerge, CUE.emerge + 0.9) * (1 - shown)
    if (lamp.current) { lamp.current.intensity = (2.5 * ease(t, CUE.wake, CUE.ignite) + 9 * ease(t, CUE.ignite, CUE.ignite + 0.4) + 20 * pulse(t, CUE.ignite + 0.15, 0.12, 1)) * flick; lamp.current.color.setRGB(1, 0.55 - 0.1 * born, 0.22 + 0.5 * born) }
    if (key.current) key.current.intensity = (34 + 60 * (1 - ease(t, CUE.low - 0.1, CUE.low))) * ease(t, 0, 0.8) * (1 - 0.92 * dark) + 84 * shown * (1 - 0.35 * full)
    if (rimA.current) rimA.current.intensity = 8 * ease(t, 0, 1.6) + 70 * born * (1 - 0.62 * dark) * (1 - 0.3 * full)
    if (rimB.current) rimB.current.intensity = 8 * ease(t, 0, 1.6) + 62 * born * (1 - 0.62 * dark) * (1 - 0.3 * full)
    // Two lights travel with the camera, so the pillars it passes are always modelled by light.
    if (cool.current) { cool.current.position.set(camera.position.x - 4.2, 2.6, camera.position.z - 6); cool.current.intensity = (40 + 70 * (1 - ease(t, CUE.low - 0.1, CUE.low))) * walk * ease(t, 0, 0.8) * (1 - 0.7 * dark) + 22 * full }
    if (warm.current) { warm.current.position.set(camera.position.x + 4.4, 0.4, camera.position.z - 9); warm.current.intensity = (44 + 70 * (1 - ease(t, CUE.low - 0.1, CUE.low))) * walk * ease(t, 0, 0.8) * (1 - 0.7 * dark) + 40 * full }
    if (sky.current) sky.current.intensity = 0.22 + 0.75 * (1 - ease(t, CUE.low - 0.2, CUE.low)) + 0.5 * full
  })
  return (
    <>
      <hemisphereLight ref={sky} color="#7a70ff" groundColor="#2a1206" />
      <pointLight ref={lamp} position={[0, -0.75, 0.9]} distance={13} decay={1.7} />
      <spotLight ref={key} position={[-3.6, 5.4, 6.4]} angle={0.44} penumbra={1} color="#ffdcae" decay={1.8} distance={24} castShadow={shadows} shadow-mapSize={[1024, 1024]} shadow-bias={-0.0006} shadow-normalBias={0.03} />
      <pointLight ref={rimA} position={[3, 2.6, -2.2]} color="#7a48ff" decay={1.7} distance={17} /><pointLight ref={rimB} position={[-3.2, 1.6, -2]} color="#1f8dff" decay={1.7} distance={17} />
      <pointLight ref={cool} color="#5a78ff" decay={1.6} distance={19} /><pointLight ref={warm} color="#ff9348" decay={1.7} distance={16} />
    </>
  )
}

const DISHES = ['biryani', 'dosa', 'pizza', 'dessert', 'beverage', 'chaat']
/** Dishes that join him once the website opens. These are pictures on cards that always face you, not models. */
function Dishes({ count }: { count: number }) {
  const film = useFilm(), g = useRef<THREE.Group>(null)
  const tex = useTexture(DISHES.slice(0, count).map((d) => `/food/${d}-cut.webp`), (t) => { for (const x of [t].flat()) { x.colorSpace = THREE.SRGBColorSpace; x.anisotropy = 8 } })
  useFrame(({ camera }) => {
    const t = film.current.t
    g.current?.children.forEach((o, i) => {
      const lag = i * 0.12, on = ease(t, CUE.hero + lag, CUE.hero + 1.1 + lag)
      const a = (i / count) * Math.PI * 2 + t * 0.2, z = Math.sin(a), r = 2.9 - 0.4 * (1 - on)
      o.visible = on > 0.002; o.position.set(Math.cos(a) * r, -0.62 + Math.sin(t * 0.9 + i * 2) * 0.1 - z * 0.4 - (1 - on) * 0.9, z * 1.5 + 0.3); o.quaternion.copy(camera.quaternion)
      o.scale.set(1.25, 1, 1).multiplyScalar((1.02 + z * 0.14) * on); o.renderOrder = z > -0.15 ? 5 : 1
    })
  })
  return <group ref={g}>{tex.map((m, i) => <mesh key={i}><planeGeometry /><meshBasicMaterial map={m} color="#d6cbd2" transparent alphaTest={0.02} depthWrite={false} /></mesh>)}</group>
}

const act = (t: number): PoseName => (t < CUE.formed - 0.3 ? 'rise' : t < CUE.swarm - 0.5 ? 'idle' : t < CUE.title + 1.2 ? 'cast' : t < CUE.hero ? 'welcome' : 'idle')

function Actors({ strong, embers, dishes }: { strong: boolean; embers: number; dishes: number }) {
  const film = useFilm(), d = useRef<Direction>({ pose: 'idle', voice: 0, formed: 0, lit: 0, eyes: 0 })
  return (
    <>
      <GenieLamp />
      <GenieCharacter direct={() => {
        const t = film.current.t, formed = ease(t, CUE.emerge, CUE.formed)
        return Object.assign(d.current, { pose: act(t), voice: 0, formed, lit: 0.04 + 0.96 * ease(t, CUE.reveal, CUE.reveal + 1.7), eyes: 0.6 + 2.4 * pulse(t, CUE.reveal, 1.1, 2.2) })
      }} />
      <GenieSmoke count={strong ? 46 : 26} from={0.02} to={1} drive={() => { const t = film.current.t; return { alpha: ease(t, CUE.ignite + 0.1, CUE.emerge) * (1 - 0.5 * ease(t, CUE.reveal, CUE.reveal + 2)), rise: ease(t, CUE.ignite, CUE.formed - 0.3), speed: 1 + 3 * pulse(t, CUE.emerge + 0.8, 1, 2.6) } }} />
      <GenieSmoke count={strong ? 40 : 22} from={0.12} to={0.44} front drive={() => { const t = film.current.t; return { alpha: 0.95 * ease(t, CUE.ignite + 0.2, CUE.emerge + 0.6), rise: 0.62 + 1.5 * pulse(t, CUE.formed - 0.6, 1.2, 1.1), speed: 1.1 + 2.5 * pulse(t, CUE.formed - 0.6, 1.2, 1) } }} />
      <Embers count={embers} drive={() => { const t = film.current.t; return { alpha: ease(t, CUE.ignite - 0.4, CUE.emerge) * (1 - 0.35 * ease(t, CUE.formed, CUE.formed + 3)), speed: 0.6 + 2.2 * pulse(t, CUE.emerge + 1, 1, 2.4), burst: pulse(t, CUE.title, 1.2, 1.8) } }} />
      <Dishes count={dishes} />
      <Backlight />
      <Flare />
    </>
  )
}

/** Gold light behind him, which draws his outline before his face is lit. */
function Backlight() {
  const film = useFilm(), ref = useRef<THREE.Mesh>(null)
  const mat = useMemo(() => new THREE.ShaderMaterial({ transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, uniforms: { a: { value: 0 } }, vertexShader: FLAT, fragmentShader: 'uniform float a;varying vec2 vUv;void main(){vec2 u=(vUv-.5)*2.;float g=pow(max(0.,1.-length(u)),2.2);gl_FragColor=vec4(mix(vec3(.45,.16,.75),vec3(1.,.6,.2),g)*g*a,1.);}' }), [])
  useEffect(() => () => mat.dispose(), [mat])
  useFrame(({ camera }) => { const t = film.current.t, m = ref.current; if (m) { mat.uniforms.a!.value = 1.5 * ease(t, CUE.emerge + 0.5, CUE.formed - 0.4) * (1 - 0.75 * ease(t, CUE.reveal + 0.4, CUE.orbit)) * (1 - ease(t, CUE.swarm, CUE.leave)); m.visible = mat.uniforms.a!.value > 0.01; m.quaternion.copy(camera.quaternion) } })
  return <mesh ref={ref} position={[0, 1.1, -1.9]} material={mat} renderOrder={2}><planeGeometry args={[9.5, 9.5]} /></mesh>
}

/** Light bursting from the spout when the lamp catches. */
function Flare() {
  const film = useFilm(), ref = useRef<THREE.Sprite>(null)
  const map = useMemo(() => { const c = document.createElement('canvas'); c.width = c.height = 128; const g = c.getContext('2d')!, r = g.createRadialGradient(64, 64, 0, 64, 64, 64); r.addColorStop(0, '#fff'); r.addColorStop(0.2, '#ffc46a'); r.addColorStop(0.5, '#ff7a1c33'); r.addColorStop(1, '#0000'); g.fillStyle = r; g.fillRect(0, 0, 128, 128); return new THREE.CanvasTexture(c) }, [])
  useFrame(() => { const t = film.current.t, s = ref.current; if (s) { const k = 0.35 * ease(t, CUE.wake + 0.2, CUE.ignite) + 1.7 * pulse(t, CUE.ignite + 0.12, 0.12, 0.9) + 0.32 * ease(t, CUE.ignite, CUE.emerge); s.scale.setScalar(Math.max(0.001, k * (1 + 0.08 * Math.sin(t * 23)))) } })
  return <sprite ref={ref} position={SPOUT}><spriteMaterial map={map} blending={THREE.AdditiveBlending} depthWrite={false} transparent /></sprite>
}

/** Builds every shader while the entry screen is still up, off the main thread. Otherwise the film freezes each time something new appears. */
function WarmUp({ onReady }: { onReady: () => void }) {
  const { gl, scene, camera } = useThree()
  useEffect(() => {
    let live = true
    gl.debug.checkShaderErrors = import.meta.env.DEV // asking for errors makes the browser wait for each shader
    const done = () => { if (live) { live = false; onReady() } }, late = setTimeout(done, 15_000) // never keep the visitor waiting for polish
    const hidden: THREE.Object3D[] = [], target = new THREE.WebGLRenderTarget(1, 1, { type: THREE.HalfFloatType }), before = gl.getRenderTarget()
    scene.traverse((o) => { if (!o.visible) { hidden.push(o); o.visible = true } })
    gl.setRenderTarget(target) // the film is drawn into a texture, which needs its own variant
    const compiled = gl.compileAsync(scene, camera)
    gl.setRenderTarget(before); target.dispose()
    for (const o of hidden) o.visible = false
    void compiled.then(done, done)
    return () => { live = false; clearTimeout(late) }
  }, [gl, scene, camera, onReady])
  return null
}

/** The opening film and the landing hero: one hall, one continuous shot. */
export default function HeroScene(props: FilmProps) {
  const film = useRef<Film>({ t: props.play ? 0 : CUE.end, fade: 0, focus: 10, blur: 0 }), q = useMemo(quality, []), strong = q.particles > 500
  return (
    <FilmContext.Provider value={film}>
      <Director {...props} film={film} /><CinematicCamera />
      <PalaceEnvironment rich={strong} /><Lights shadows={strong} /><Dust count={strong ? 420 : 160} />
      <Actors strong={strong} embers={strong ? 800 : 280} dishes={q.dishes} />
      <Title3D grains={strong ? 3000 : 1100} />
      <PostFX strong={strong} />
      <WarmUp onReady={props.onReady} />
    </FilmContext.Provider>
  )
}
