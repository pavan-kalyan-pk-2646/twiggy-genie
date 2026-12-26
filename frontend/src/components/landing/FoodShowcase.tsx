import { useState } from 'react'
import { api } from '../../lib/api'
import { rupees, useLoad } from '../../lib/format'
import { SECTION_DISH } from '../../lib/sections'
import type { Browse } from '../../lib/types'
import { DishPhoto } from '../DishPhoto'
import { DietMark, LoadError, Rating, Spice } from '../ui'

/** What the kitchens in one city are selling now, by category. Every dish, price and count comes from the live menu. */
export function FoodShowcase({ open, city }: { open: (id: string) => void; city: string }) {
  const [section, setSection] = useState(''), all = useLoad(() => api<Browse>(`/api/public/dishes?limit=1&city=${encodeURIComponent(city)}`), [city])
  const res = useLoad(() => api<Browse>(`/api/public/dishes?limit=8&city=${encodeURIComponent(city)}${section ? `&section=${section}` : ''}`), [city, section])
  return (
    <section id="feast" className="brand scroll-mt-4 border-t border-line bg-cocoa py-14 sm:py-20" aria-label="Dishes">
      <div className="mx-auto max-w-[88rem] px-5 sm:px-10">
        <h2 className="text-3xl sm:text-4xl">What are you hungry for?</h2>
        <ul className="scrollbar-none -mx-5 mt-6 flex gap-5 overflow-x-auto px-5 pb-2 sm:mx-0 sm:px-0">
          {all.data?.sections.map((s) => <li key={s.key} className="shrink-0"><button type="button" aria-pressed={section === s.key} onClick={() => setSection(section === s.key ? '' : s.key)} className="group block w-24 text-center sm:w-28"><DishPhoto name={SECTION_DISH[s.key] ?? s.name} className={`mx-auto size-24 rounded-full ring-2 sm:size-28 ${section === s.key ? 'ring-gold' : 'ring-line group-hover:ring-oat'}`} /><span className="mt-2 block font-semibold leading-tight">{s.name}</span><span className="text-base text-oat">{s.dishes} {s.dishes === 1 ? 'dish' : 'dishes'}</span></button></li>)}
          {!all.data && !all.error && Array.from({ length: 7 }, (_, i) => <li key={i} className="skeleton size-28 shrink-0 rounded-full" />)}
        </ul>
        {res.error ? <LoadError message={res.error} retry={res.reload} /> : (
          <ul className={`mt-8 grid grid-cols-2 gap-3 sm:gap-5 lg:grid-cols-4 ${res.loading && res.data ? 'opacity-60' : ''}`} aria-busy={res.loading}>
            {res.data?.dishes.map((d) => (
              <li key={d.dish_id}><button type="button" onClick={() => open(d.restaurant_id)} className="group flex h-full w-full flex-col overflow-hidden rounded-xl bg-plum text-left ring-1 ring-line hover:ring-oat">
                <DishPhoto photos={d.photos} name={d.name} category={d.category} description={d.description} className="aspect-[4/3] w-full" />
                <span className="flex flex-1 flex-col p-3.5"><span className="flex items-start gap-1.5 text-lg font-bold leading-snug group-hover:text-gold"><span className="mt-1"><DietMark type={d.diet_type} /></span>{d.name}</span><span className="text-oat">{d.restaurant_name}</span><span className="mt-auto flex items-center gap-3 pt-2"><span className="text-lg font-bold tabular-nums text-gold">{rupees(d.price)}</span><Rating value={d.rating} /><Spice level={d.spice_level} /></span></span>
              </button></li>
            ))}
            {!res.data && Array.from({ length: 8 }, (_, i) => <li key={i} className="skeleton aspect-[3/4]" />)}
          </ul>
        )}
      </div>
    </section>
  )
}
