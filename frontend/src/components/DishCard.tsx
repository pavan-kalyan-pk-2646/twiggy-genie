import { Heart } from 'lucide-react'
import { useState } from 'react'
import { rupees } from '../lib/format'
import { useFavourites } from '../lib/favourites'
import type { Dish } from '../lib/types'
import { DishDialog } from './DishDialog'
import { DishPhoto } from './DishPhoto'
import { AddButton } from './food'
import { DietMark, Rating, Spice } from './ui'

export function HeartButton({ d, className = '' }: { d: Dish; className?: string }) {
  const on = useFavourites((s) => s.ids.has(d.dish_id)), toggle = useFavourites((s) => s.toggle)
  return <button type="button" aria-pressed={on} aria-label={on ? `Remove ${d.name} from favourites` : `Add ${d.name} to favourites`} onClick={() => void toggle(d)} className={`grid size-10 place-items-center rounded-full bg-abyss/75 hover:bg-abyss ${className}`}><Heart className={`size-5 ${on ? 'fill-coral text-coral' : 'text-white'}`} /></button>
}

export const DemoTag = () => <span className="rounded bg-white/12 px-1.5 text-sm font-semibold" title="An invented sample dish. Not a real restaurant's offer.">Demo</span>

export function DishCard({ d, note }: { d: Dish; note?: string }) {
  const [more, setMore] = useState(false)
  return (
    <article className="group relative flex h-full flex-col overflow-hidden rounded-xl bg-plum ring-1 ring-line hover:ring-line">
      <div className="relative aspect-[4/3] overflow-hidden bg-abyss">
        <DishPhoto photos={d.photos} name={d.name} category={d.category} description={d.description} className="size-full" />
        <HeartButton d={d} className="absolute right-2 top-2 z-10" />
      </div>
      <div className="flex flex-1 flex-col p-3.5">
        <h3 className="flex items-start gap-1.5 text-lg leading-snug"><span className="mt-1"><DietMark type={d.diet_type} /></span><button type="button" onClick={() => setMore(true)} aria-haspopup="dialog" className="text-left after:absolute after:inset-x-0 after:top-0 after:h-[calc(100%-4rem)] hover:text-gold">{d.name}</button></h3>
        <p className="mt-0.5 flex flex-wrap items-center gap-x-2 text-base text-oat">{d.restaurant_name.replace(' Demo Kitchen', '')}{d.is_demo && <DemoTag />}</p>
        <p className="mt-1 flex flex-wrap items-center gap-x-3 text-base"><Rating value={d.rating} /><span className="text-oat">{d.eta_minutes} min</span><Spice level={d.spice_level} /></p>
        {note && <p className="mt-1 text-base text-gold">{note}</p>}
        <div className="mt-auto flex min-h-12 items-end justify-between gap-2 pt-3"><span className="text-xl font-bold tabular-nums text-gold">{rupees(d.price)}</span><AddButton dish={d} choose={() => setMore(true)} /></div>
      </div>
      {more && <DishDialog d={d} open close={() => setMore(false)} />}
    </article>
  )
}

export const DishGrid = ({ dishes, notes }: { dishes: Dish[]; notes?: Record<string, string> }) => (
  <ul className="grid grid-cols-2 gap-3 sm:gap-5 md:grid-cols-3 xl:grid-cols-4">{dishes.map((d) => <li key={d.dish_id}><DishCard d={d} note={notes?.[d.dish_id]} /></li>)}</ul>
)
export const DishRow = ({ dishes, notes }: { dishes: Dish[]; notes?: Record<string, string> }) => (
  <ul className="scrollbar-none -mx-4 flex snap-x gap-4 overflow-x-auto px-4 pb-2 sm:mx-0 sm:px-0">{dishes.map((d) => <li key={d.dish_id} className="w-60 shrink-0 snap-start"><DishCard d={d} note={notes?.[d.dish_id]} /></li>)}</ul>
)
