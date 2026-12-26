import { useCallback, useEffect, useRef, useState } from 'react'
import { audio, useSound } from '../audio/AudioController'
import { useReducedMotion } from '../lib/format'
import type { Phase } from '../three/HeroScene'

const KEY = 'twiggy.intro'
/** Once per browser session: a refresh or a return visit in the same tab goes straight to the page. The variable covers browsers that block storage. */
let played = false
const seen = () => { try { return played || sessionStorage.getItem(KEY) === '1' } catch { return played } }
const remember = () => { played = true; try { sessionStorage.setItem(KEY, '1') } catch { /* storage can be blocked */ } }
/** For tests. */
export const forgetIntro = () => { played = false; sessionStorage.removeItem(KEY) }

/** gate: waiting for the visitor. wait: they chose, the scene is still loading. film: playing. done: landing page. */
export type Stage = 'gate' | 'wait' | 'film' | 'done'
const PATIENCE = 30_000 // if the scene can't load in this time, go straight to the page

export function useIntro() {
  const reduced = useReducedMotion()
  const [play] = useState(() => !seen() && !reduced)
  const [stage, setStage] = useState<Stage>(play ? 'gate' : 'done')
  const [ready, setReady] = useState(false)
  const [phase, setPhase] = useState<Phase>(play ? 'film' : 'hero')
  const [able, setAble] = useState(true)
  const now = useRef(stage); now.current = stage

  const finish = useCallback(() => {
    if (now.current === 'done') return
    remember(); audio.stopFilm(); setPhase('hero'); setStage('done'); audio.setMusic(false)
  }, [])
  /** No WebGL, or the graphics chip gave up. The page carries on with a still picture. */
  const unavailable = useCallback(() => { setAble(false); finish() }, [finish])
  const begin = useCallback((sound: boolean) => {
    if (useSound.getState().muted === sound) useSound.getState().toggleMuted()
    setStage('wait')
    void audio.unlock().then(() => { audio.preload(); audio.setMusic(true) })
  }, [])
  const replay = useCallback(() => {
    window.scrollTo({ top: 0, behavior: 'instant' }); audio.stopFilm(); setReady(false); setPhase('film'); setStage('wait')
    void audio.unlock().then(() => { audio.preload(); audio.setMusic(true) })
  }, [])
  const onPhase = useCallback((p: Phase) => {
    if (now.current === 'gate' || now.current === 'wait') return
    setPhase(p)
    if (p === 'hero' && now.current === 'film') { remember(); setStage('done'); audio.setMusic(false) }
  }, [])

  useEffect(() => { if (stage === 'wait' && ready) setStage('film') }, [stage, ready])
  useEffect(() => { if (stage !== 'wait') return; const t = setTimeout(finish, PATIENCE); return () => clearTimeout(t) }, [stage, finish])
  useEffect(() => {
    if (stage === 'done') return
    window.scrollTo(0, 0); document.body.style.overflow = 'hidden'
    const esc = (e: KeyboardEvent) => { if (e.key === 'Escape') finish() }
    addEventListener('keydown', esc)
    return () => { document.body.style.overflow = ''; removeEventListener('keydown', esc) }
  }, [stage, finish])
  useEffect(() => {
    const hide = () => audio.pause(document.hidden)
    document.addEventListener('visibilitychange', hide)
    return () => { document.removeEventListener('visibilitychange', hide); audio.stopFilm(); audio.setMusic(false) }
  }, [])

  return { stage, phase, canReplay: able && !reduced, begin, finish, unavailable, replay, onPhase, onReady: useCallback(() => setReady(true), []) }
}
export type Intro = ReturnType<typeof useIntro>
