import { AnimatePresence, motion } from 'framer-motion'
import { LoaderCircle, Music, SkipForward, Volume2, VolumeX } from 'lucide-react'
import type { ReactNode } from 'react'
import { useSound } from '../audio/AudioController'
import { Logo } from '../components/ui'
import type { Intro } from './useIntro'

const Control = ({ on, label, onClick, children }: { on: boolean; label: string; onClick: () => void; children: ReactNode }) => (
  <button type="button" onClick={onClick} aria-pressed={on} aria-label={label} title={label} className={`control ${on ? 'text-gold' : 'text-ivory/65'}`}>{children}</button>
)

/** Sound and music. The same buttons serve the film and the page after it. */
export function SoundControls() {
  const s = useSound()
  return (
    <>
      <Control on={!s.muted} label={s.muted ? 'Turn sound on' : 'Mute sound'} onClick={s.toggleMuted}>{s.muted ? <VolumeX /> : <Volume2 />}</Control>
      <Control on={s.music} label={s.music ? 'Turn background music off' : 'Turn background music on'} onClick={s.toggleMusic}><Music className={s.music ? '' : 'opacity-60'} />{!s.music && <i className="absolute h-0.5 w-6 -rotate-45 bg-current" />}</Control>
    </>
  )
}

/** Everything drawn over the film: the way in, the controls and the tagline. */
export function IntroController({ intro }: { intro: Intro }) {
  const { stage, phase } = intro
  return (
    <>
      <AnimatePresence>
        {(stage === 'gate' || stage === 'wait') && (
          <motion.div key="gate" role="dialog" aria-modal="true" aria-label="Enter Twiggy Genie" className="gate absolute inset-0 z-40 grid place-content-center justify-items-center gap-9 px-6 text-center" exit={{ opacity: 0 }} transition={{ duration: 0.35 }}>
            <Logo className="text-xl sm:text-3xl" />
            {stage === 'gate' ? (
              <>
                <div className="flex flex-wrap justify-center gap-3">
                  <button type="button" autoFocus className="btn btn-gold px-8" onClick={() => intro.begin(true)}><Volume2 className="size-5" />Enter with sound</button>
                  <button type="button" className="btn btn-glass px-8" onClick={() => intro.begin(false)}><VolumeX className="size-5" />Enter silently</button>
                </div>
              </>
            ) : <p className="flex min-h-12 items-center gap-3 text-lg" role="status"><LoaderCircle className="size-5 animate-spin text-gold" />Lighting the palace</p>}
            <button type="button" className="min-h-11 px-4 font-semibold text-ivory/75 hover:text-gold" onClick={intro.finish}>Skip intro</button>
          </motion.div>
        )}
        {stage === 'film' && (
          <motion.div key="film" className="pointer-events-none absolute inset-0 z-30" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} transition={{ duration: 0.6 }}>
            <div className="pointer-events-auto absolute right-3 top-3 flex items-center gap-1 sm:right-6 sm:top-5" role="group" aria-label="Intro controls">
              <SoundControls />
              <button type="button" className="btn btn-glass btn-sm ml-1" onClick={intro.finish}>Skip intro<SkipForward className="size-4" /></button>
            </div>
            {phase === 'title' && <motion.p initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.7, duration: 0.8 }} className="absolute inset-x-4 bottom-[8.5vh] text-center font-display text-base tracking-[0.12em] text-ivory drop-shadow-[0_2px_10px_#000] sm:text-xl">A WORLD OF FLAVOUR. A TOUCH OF MAGIC.</motion.p>}
          </motion.div>
        )}
      </AnimatePresence>
    </>
  )
}
