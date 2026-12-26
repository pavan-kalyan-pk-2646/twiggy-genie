import { AnimatePresence, motion } from 'framer-motion'
import { MapPin, Play, Search, Sparkles } from 'lucide-react'
import { lazy, Suspense, useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { IntroController } from '../../intro/IntroController'
import type { Intro } from '../../intro/useIntro'
import { CITIES } from '../../lib/format'
import { useStore } from '../../lib/store'
import { DishPhoto } from '../DishPhoto'
import { Logo } from '../ui'

const Film = lazy(() => import('./Film'))
const LINKS = [['#restaurants', 'Restaurants'], ['#feast', 'Dishes'], ['#how', 'How it works'], ['#genie', 'Genie']] as const
const TABLE = [['Hyderabadi Chicken Biryani', 'col-span-2 aspect-[16/10]'], ['Masala Dosa', 'aspect-square'], ['Paneer Butter Masala', 'aspect-square']] as const

/** The front door: where you are, what you want, and the food itself. The film plays over this page, on request, and leaves nothing running. */
export function Hero({ intro, wish, search }: { intro: Intro; wish: () => void; search: (city: string, q: string) => void }) {
  const user = useStore((s) => s.user), away = intro.stage !== 'done', [city, setCity] = useState(user?.city ?? 'Hyderabad'), [q, setQ] = useState('')
  const go = (e: FormEvent) => { e.preventDefault(); search(city, q.trim()) }
  return (
    <section className="brand bg-midnight" aria-label="Welcome">
      <div inert={away}>
        <header className="border-b border-line bg-abyss">
          <div className="mx-auto flex h-18 max-w-[88rem] items-center gap-3 px-5 sm:px-10">
            <Logo className="mr-auto whitespace-nowrap" />
            <nav className="hidden items-center lg:flex" aria-label="Page sections">{LINKS.map(([h, t]) => <a key={h} href={h} className="px-4 py-2 font-semibold text-oat hover:text-ivory">{t}</a>)}</nav>
            {user ? <Link to="/home" className="btn btn-gold btn-sm">Open the app</Link> : <><Link to="/login" className="btn btn-glass btn-sm">Sign in</Link><Link to="/register" className="btn btn-gold btn-sm max-sm:hidden">Sign up</Link></>}
          </div>
        </header>
        <div className="mx-auto grid max-w-[88rem] items-center gap-10 px-5 py-10 sm:px-10 lg:grid-cols-[1.1fr_1fr] lg:gap-16 lg:py-16">
          <div>
            <h1 className="text-4xl sm:text-6xl">Good food, close to home</h1>
            <p className="mt-4 max-w-[34rem] text-lg text-oat sm:text-xl">Search the menus near you, or tell Genie your craving, your budget and your allergies. Nothing is ordered until you confirm the bill.</p>
            <form onSubmit={go} role="search" className="mt-7 grid gap-2 rounded-xl bg-plum p-2 ring-1 ring-line sm:grid-cols-[11rem_1fr_auto]">
              <label className="relative"><span className="sr-only">Your city</span><MapPin className="pointer-events-none absolute left-3 top-3.5 size-5 text-gold" /><select className="field pl-10!" value={city} onChange={(e) => setCity(e.target.value)}>{CITIES.map((c) => <option key={c}>{c}</option>)}</select></label>
              <label className="relative"><span className="sr-only">What would you like to eat?</span><Search className="pointer-events-none absolute left-3 top-3.5 size-5 text-muted" /><input type="search" className="field pl-10!" placeholder="Biryani, dosa or a restaurant" value={q} onChange={(e) => setQ(e.target.value)} maxLength={80} /></label>
              <button className="btn btn-gold">Find food</button>
            </form>
            <div className="mt-5 flex flex-wrap items-center gap-3">
              <button type="button" className="btn btn-glass" onClick={wish}><Sparkles className="size-5 text-gold" />Make a wish</button>
              {intro.canReplay && <button type="button" className="inline-flex min-h-11 items-center gap-2 px-2 font-semibold text-oat hover:text-gold" onClick={intro.replay}><Play className="size-4" />Watch the intro</button>}
            </div>
          </div>
          <div className="grid grid-cols-2 gap-3" aria-hidden="true">{TABLE.map(([d, shape]) => <DishPhoto key={d} name={d} large eager className={`w-full rounded-xl ${shape}`} />)}</div>
        </div>
      </div>
      <AnimatePresence>
        {away && (
          <motion.div key="film" className="fixed inset-0 z-50 bg-midnight" initial={false} exit={{ opacity: 0 }} transition={{ duration: 0.6 }}>
            {intro.stage !== 'gate' && <Suspense fallback={null}><Film intro={intro} /></Suspense>}
            <IntroController intro={intro} />
          </motion.div>
        )}
      </AnimatePresence>
    </section>
  )
}
