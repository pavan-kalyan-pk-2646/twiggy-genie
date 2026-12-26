import { MapPin, Search, SlidersHorizontal, X } from 'lucide-react'
import { useEffect, useState } from 'react'
import { api } from '../../lib/api'
import { CITIES, useLoad } from '../../lib/format'
import { useStore } from '../../lib/store'
import type { SearchResult } from '../../lib/types'
import { RestaurantCard } from '../food'
import { LoadError, SampleNote } from '../ui'

const FILTERS = [
  ['diet', 'Diet', [['veg', 'Vegetarian'], ['jain', 'Jain'], ['eggetarian', 'Eggetarian']]],
  ['max_price', 'Dish price', [['150', 'Up to ₹150'], ['250', 'Up to ₹250'], ['400', 'Up to ₹400']]],
  ['min_rating', 'Rating', [['4', '4.0 and up'], ['4.5', '4.5 and up']]],
  ['max_eta', 'Delivery time', [['25', 'Within 25 min'], ['35', 'Within 35 min'], ['45', 'Within 45 min']]],
] as const
const PAGE = 9
const ANY: Record<string, string> = { diet: 'Any diet', max_price: 'Any price', min_rating: 'Any rating', max_eta: 'Any time' }

/** Live restaurants. Signed-in visitors get their own city, diet and allergies applied. */
export function RestaurantShowcase({ open, city: start = 'Hyderabad', find = '', onCity }: { open: (id: string) => void; city?: string; find?: string; onCity?: (c: string) => void }) {
  const user = useStore((s) => s.user), [shown, setShown] = useState(PAGE)
  const [city, setCity] = useState(start), [text, setText] = useState(find), [q, setQ] = useState(find), [f, setF] = useState<Record<string, string>>({}), [more, setMore] = useState(false)
  useEffect(() => { const t = setTimeout(() => setQ(text.trim()), 350); return () => clearTimeout(t) }, [text])
  const set = (k: string, v: string) => setF(({ [k]: _, ...rest }) => (v ? { ...rest, [k]: v } : rest))
  const where = user ? '' : `city=${encodeURIComponent(city)}`, base = user ? '/api' : '/api/public'
  const query = [where, ...Object.entries({ ...f, q }).filter(([, v]) => v).map(([k, v]) => `${k}=${encodeURIComponent(v)}`)].filter(Boolean).join('&')
  const res = useLoad(() => api<SearchResult>(`${base}/restaurants?${query}`), [base, query, user?.city]), cuisines = useLoad(() => api<{ name: string }[]>(`${base}/cuisines?${where}`), [base, where])
  useEffect(() => { setCity(start) }, [start]); useEffect(() => { setText(find) }, [find]); useEffect(() => { setShown(PAGE) }, [query])
  const set_ = Object.keys(f).filter((k) => k !== 'sort').length

  return (
    <section id="restaurants" className="brand relative scroll-mt-4 bg-midnight py-14 sm:py-20">
      <div className="mx-auto max-w-[88rem] px-5 sm:px-10">
        <h2 className="text-3xl sm:text-4xl">Restaurants in {user?.city ?? city}</h2>
        <div className="mt-6 flex flex-wrap items-center gap-3">
          <div className="relative min-w-64 flex-1" role="search">
            <Search className="pointer-events-none absolute left-4 top-1/2 size-5 -translate-y-1/2 text-gold" aria-hidden="true" />
            <input type="search" className="field pl-12" placeholder="Biryani, dosa, or a restaurant name" aria-label="Search restaurants and dishes" value={text} onChange={(e) => setText(e.target.value)} />
          </div>
          {user ? <span className="flex items-center gap-1.5 px-2 font-semibold"><MapPin className="size-5 text-gold" />{user.city}</span> : <select className="field w-auto!" aria-label="City" value={city} onChange={(e) => { setCity(e.target.value); onCity?.(e.target.value); set('cuisine', '') }}>{CITIES.map((c) => <option key={c}>{c}</option>)}</select>}
          <select className="field w-auto!" aria-label="Sort by" value={f.sort ?? ''} onChange={(e) => set('sort', e.target.value)}><option value="">Best match</option><option value="rating">Highest rated</option><option value="eta">Fastest</option><option value="price">Lowest price</option></select>
          <button type="button" className="btn btn-glass md:hidden" aria-expanded={more} onClick={() => setMore(!more)}><SlidersHorizontal className="size-5" />Filters{set_ ? ` (${set_})` : ''}</button>
        </div>
        <div className={`mt-3 flex flex-wrap gap-3 ${more ? '' : 'max-md:hidden'}`} role="group" aria-label="Filters">
          <select className="field w-auto! max-md:flex-1" aria-label="Cuisine" value={f.cuisine ?? ''} onChange={(e) => set('cuisine', e.target.value)}><option value="">Any cuisine</option>{cuisines.data?.map((c) => <option key={c.name}>{c.name}</option>)}</select>
          {FILTERS.map(([k, label, options]) => <select key={k} className="field w-auto! max-md:flex-1" aria-label={label} value={f[k] ?? ''} onChange={(e) => set(k, e.target.value)}><option value="">{ANY[k]}</option>{options.map(([v, t]) => <option key={v} value={v}>{t}</option>)}</select>)}
          {(set_ > 0 || text) && <button type="button" className="inline-flex min-h-11 items-center gap-1.5 px-2 font-bold text-gold" onClick={() => { setF({}); setText('') }}><X className="size-4" />Clear</button>}
        </div>
        <div className="mt-8 flex items-center gap-3">
          <p role="status" className="mr-auto text-lg">{res.data ? `${res.data.count} ${res.data.count === 1 ? 'restaurant' : 'restaurants'} in ${res.data.city}${user ? '' : '. Distance and time are from the city centre until you sign in.'}` : res.error ? '' : 'Finding restaurants'}</p>
        </div>
      </div>
      {res.error ? <LoadError message={res.error} retry={res.reload} /> : (
        <div className="mx-auto max-w-[88rem] px-5 sm:px-10">
          <ul aria-busy={res.loading} className={`mt-5 grid gap-5 sm:grid-cols-2 lg:grid-cols-3 ${res.loading && res.data ? 'opacity-60' : ''}`}>
            {res.data?.restaurants.slice(0, shown).map((r) => <li key={r.restaurant_id}><RestaurantCard r={r} open={() => open(r.restaurant_id)} /></li>)}
            {!res.data && Array.from({ length: 6 }, (_, i) => <li key={i} className="skeleton h-72" />)}
          </ul>
          {(res.data?.restaurants.length ?? 0) > shown && <button type="button" className="btn btn-glass mx-auto mt-7 flex" onClick={() => setShown(shown + PAGE)}>Show more restaurants</button>}
        </div>
      )}
      {res.data?.count === 0 && <div className="mx-auto max-w-[88rem] px-5 pb-8 sm:px-10"><h3 className="text-3xl">No kitchen matches all of that</h3><p className="mt-2 text-lg">Remove a filter, or search for something broader such as “curry”.</p></div>}
      <div className="mx-auto max-w-[88rem] px-5 sm:px-10"><SampleNote source={res.data?.restaurants[0]?.data_source} /></div>
    </section>
  )
}
