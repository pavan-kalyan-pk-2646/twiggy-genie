import { List, Map as MapIcon, Search, SlidersHorizontal, X } from 'lucide-react'
import { lazy, Suspense, useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { RestaurantGrid } from '../components/food'
import { LoadError, SampleNote } from '../components/ui'
import { api } from '../lib/api'
import { useLoad, useTitle } from '../lib/format'
import { useStore } from '../lib/store'
import type { SearchResult } from '../lib/types'

const RestaurantMap = lazy(() => import('../components/RestaurantMap'))
const KEYS = ['q', 'cuisine', 'diet', 'pure_veg', 'max_price', 'min_rating', 'max_eta', 'open_only', 'sort']

export default function Restaurants() {
  useTitle('Restaurants')
  const user = useStore((s) => s.user)
  const [p, setP] = useSearchParams()
  const [q, setQ] = useState(p.get('q') ?? '')
  const [open, setOpen] = useState(false)
  const set = (k: string, v: string | null) => setP((old) => { const n = new URLSearchParams(old); if (v) n.set(k, v); else n.delete(k); return n }, { replace: true })
  useEffect(() => { const t = setTimeout(() => { if (q !== (p.get('q') ?? '')) set('q', q.trim() || null) }, 350); return () => clearTimeout(t) }) // debounce typing
  const query = KEYS.filter((k) => p.get(k)).map((k) => `${k}=${encodeURIComponent(p.get(k)!)}`).join('&')
  const res = useLoad(() => api<SearchResult>(`/api/restaurants?${query}`), [query, user?.city, user?.addresses.find((a) => a.is_default)?.id, user?.addresses.find((a) => a.is_default)?.latitude, user?.addresses.find((a) => a.is_default)?.longitude]), map = p.get('view') === 'map'
  const cuisines = useLoad(() => api<{ name: string }[]>('/api/cuisines'), [user?.city])
  const active = KEYS.filter((k) => p.get(k) && k !== 'q' && k !== 'sort').length

  const Pick = ({ k, options }: { k: string; options: [string, string][] }) => (
    <div className="flex flex-wrap gap-2">{options.map(([v, t]) => <button key={v} type="button" className="chip" aria-pressed={p.get(k) === v} onClick={() => set(k, p.get(k) === v ? null : v)}>{t}</button>)}</div>
  )
  return (
    <div className="mx-auto w-full max-w-7xl px-4 pb-20 sm:px-8">
      <h1 className="mt-4 text-3xl sm:text-5xl">Restaurants in {user?.city}</h1>
      <div className="mt-7 flex flex-wrap gap-3">
        <div className="relative min-w-60 flex-1" role="search">
          <Search className="absolute left-3.5 top-3.5 size-5 opacity-75" aria-hidden="true" />
          <input type="search" className="field pl-11" placeholder="Biryani, dosa, a restaurant name" aria-label="Search dishes or restaurants" value={q} onChange={(e) => setQ(e.target.value)} />
        </div>
        <select className="field w-auto!" aria-label="Sort by" value={p.get('sort') ?? 'relevance'} onChange={(e) => set('sort', e.target.value === 'relevance' ? null : e.target.value)}>
          <option value="relevance">Best match</option><option value="rating">Highest rated</option><option value="eta">Fastest</option><option value="price">Lowest price</option>
        </select>
        <button type="button" className="btn btn-glass" aria-pressed={map} onClick={() => set('view', map ? null : 'map')}>{map ? <><List className="size-5" />List</> : <><MapIcon className="size-5" />Map</>}</button>
        <button type="button" className="btn btn-glass lg:hidden" onClick={() => setOpen(!open)} aria-expanded={open}><SlidersHorizontal className="size-5" />Filters{active > 0 && ` (${active})`}</button>
      </div>
      <div className="mt-8 grid gap-10 lg:grid-cols-[17rem_1fr]">
        <aside className={`space-y-7 ${open ? '' : 'max-lg:hidden'}`} aria-label="Filters">
          {([['Cuisine', <Pick key="a" k="cuisine" options={(cuisines.data ?? []).map((c) => [c.name, c.name])} />], ['Diet', <Pick key="g" k="diet" options={[['veg', 'Vegetarian'], ['jain', 'Jain'], ['eggetarian', 'Eggetarian']]} />], ['Dish price', <Pick key="b" k="max_price" options={[['150', 'Up to ₹150'], ['250', 'Up to ₹250'], ['400', 'Up to ₹400']]} />],
            ['Delivery time', <Pick key="c" k="max_eta" options={[['25', '25 min'], ['35', '35 min'], ['45', '45 min']]} />], ['Rating', <Pick key="d" k="min_rating" options={[['4', '4.0 and up'], ['4.5', '4.5 and up']]} />],
            ['Only show', <Pick key="e" k="open_only" options={[['true', 'Open now']]} />], ['', <Pick key="f" k="pure_veg" options={[['true', 'Pure veg kitchens']]} />]] as const).map(([t, el], i) => <div key={i} className={t ? '' : '-mt-4!'}>{t && <h2 className="mb-3 text-xl">{t}</h2>}{el}</div>)}
          {active > 0 && <button type="button" className="inline-flex min-h-11 items-center gap-2 font-bold text-gold" onClick={() => setP({ ...(p.get('q') ? { q: p.get('q')! } : {}), ...(map ? { view: 'map' } : {}) })}><X className="size-4" />Clear filters</button>}
        </aside>
        <div aria-busy={res.loading}>
          {res.error ? <LoadError message={res.error} retry={res.reload} /> : !res.data ? <div className="space-y-4">{Array.from({ length: 5 }, (_, i) => <div key={i} className="skeleton h-52" />)}</div> : (
            <>
              <p className="mb-3 text-lg" role="status">{res.data.count} {res.data.count === 1 ? 'restaurant' : 'restaurants'}. Dishes shown suit your diet and allergies.</p>
              {map ? <Suspense fallback={<div className="skeleton h-[34rem]" />}><RestaurantMap places={res.data.restaurants} /></Suspense> : <div className={res.loading ? 'opacity-60' : ''}><RestaurantGrid places={res.data.restaurants} /></div>}
              {res.data.count === 0 && <div className="py-12"><h2 className="text-3xl">Nothing matches all of that</h2><p className="mt-2 text-lg">Remove a filter, or try a broader word such as “curry”.</p></div>}
              <div className="mt-8"><SampleNote source={res.data.restaurants[0]?.data_source} /></div>
            </>
          )}
        </div>
      </div>
    </div>
  )
}
