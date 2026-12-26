import { useFrame, useThree } from '@react-three/fiber'
import { useEffect, useMemo, useRef } from 'react'
import * as THREE from 'three'
import { useReducedMotion } from '../lib/format'
import { CUE, ease, FilmContext, type Film } from './world/film'
import { GenieCharacter, type Direction } from './world/GenieCharacter'
import { GenieLamp } from './world/GenieLamp'
import { GenieSmoke } from './world/GenieSmoke'
import { Dust, Embers } from './world/MagicParticles'
import { PalaceEnvironment } from './world/PalaceEnvironment'
import { Portal } from './world/Portal'
import { PostFX } from './world/PostFX'
import { quality, type GenieMode } from './support'

/**
 * The Genie, live. `mode` follows what the assistant is really doing.
 * setting 'palace' puts him in the hall (the chat page); 'portal' frames him in the ring (the landing page).
 */
export default function GenieScene({ mode, onArrived, brief = false, setting = 'palace' }: { mode: GenieMode; onArrived?: () => void; brief?: boolean; setting?: 'palace' | 'portal' }) {
  const film = useRef<Film>({ t: CUE.end + 20, fade: 0, voice: 0 }), clock = useRef(0), arrived = useRef(false), d = useRef<Direction>({ pose: 'idle', voice: 0, formed: 0, lit: 1, eyes: 1 })
  const q = useMemo(quality, []), strong = q.particles > 500, reduced = useReducedMotion(), { invalidate } = useThree(), energy = useRef(0), look = useMemo(() => new THREE.Vector3(), [])
  const span = brief ? 1.1 : 2.6, palace = setting === 'palace'
  useEffect(() => { if (reduced) { clock.current = 99; invalidate() } }, [reduced, invalidate])
  useFrame(({ camera, pointer, size }, raw) => {
    const dt = Math.min(raw, 0.05), f = film.current, wide = size.width / size.height; clock.current += dt; f.t += dt; f.fade = Math.min(1, f.fade + dt * 1.6 + (reduced ? 1 : 0))
    const t = clock.current, s = Math.sin
    f.voice = THREE.MathUtils.damp(f.voice, mode === 'speaking' ? Math.abs(s(t * 9.3) * s(t * 4.1 + 1)) ** 0.7 : 0, 22, dt)
    energy.current = THREE.MathUtils.damp(energy.current, { idle: 0, listening: 0.25, thinking: 0.6, tool: 1, speaking: 0.35 }[mode], 4, dt)
    if (!arrived.current && t > span * 0.85) { arrived.current = true; onArrived?.() }
    const back = Math.max(0, 1.12 - wide) * 7 + (palace ? 9.2 : 11) + 2.2 * (1 - ease(t, 0, span * 1.3))
    camera.position.set(THREE.MathUtils.damp(camera.position.x, pointer.x * 0.5, 3, dt), THREE.MathUtils.damp(camera.position.y, 0.55 + pointer.y * 0.2, 3, dt), back)
    camera.lookAt(look.set(0, palace ? 0.62 : 0.8, 0))
  }, -2)
  return (
    <FilmContext.Provider value={film}>
      {palace ? <PalaceEnvironment rich={false} reflections={strong} /> : <color attach="background" args={['#05030e']} />}
      <hemisphereLight color="#7a70ff" groundColor="#2a1206" intensity={0.6} />
      <spotLight position={[-3.4, 5, 6]} angle={0.5} penumbra={1} color="#ffdcae" decay={1.8} distance={22} intensity={105} />
      <pointLight position={[3, 2.6, -2]} color="#7a48ff" intensity={70} decay={1.7} distance={16} /><pointLight position={[-3.2, 1.6, -1.8]} color="#1f8dff" intensity={62} decay={1.7} distance={16} />
      {palace ? <><GenieLamp still /><Dust count={strong ? 260 : 110} /></> : <Portal open={() => ease(clock.current, 0, 1.1)} position={[0, 1.05, -1.7]} size={2.75} power={0.3} />}
      <GenieCharacter direct={() => Object.assign(d.current, { pose: mode, voice: film.current.voice, formed: ease(clock.current, 0.2, span), eyes: 0.8 + energy.current * 1.2 })} />
      <GenieSmoke count={strong ? 36 : 20} from={0.02} to={1} drive={() => ({ alpha: 0.5 + 0.3 * energy.current, rise: 1, speed: 1 + energy.current * 1.8 })} />
      <GenieSmoke count={strong ? 40 : 22} from={0.12} to={0.44} front drive={() => ({ alpha: 0.95, rise: 0.62, speed: 1.1 + energy.current })} />
      <Embers count={strong ? 520 : 220} drive={() => ({ alpha: 0.65 + 0.35 * energy.current, speed: 0.6 + energy.current * 1.6, burst: 0 })} />
      <PostFX strong={strong} />
    </FilmContext.Provider>
  )
}
