import { X } from 'lucide-react'
import { useSearchParams } from 'react-router-dom'
import { AllergyNote } from '../components/AllergyNote'
import { DishGrid } from '../components/DishCard'
import { SearchBox } from '../components/SearchBox'
import { LoadError } from '../components/ui'
import { api } from '../lib/api'
import { ALLERGENS, unlistedWarning, useLoad, useTitle } from '../lib/format'
import { useStore } from '../lib/store'
import type { Browse } from '../lib/types'

const KEYS = ['section', 'q', 'diet', 'kind', 'max_price', 'min_spice', 'without', 'max_eta', 'sort']

/** Every dish on sale in the customer's city, by category. The address holds the filters, so a view can be shared or reopened. */
export default function Menu() {
  useTitle('Menu')
  const user = useStore((s) => s.user), [p, setP] = useSearchParams()
  const set = (patch: Record<string, string | null>) => setP((old) => { const n = new URLSearchParams(old); for (const [k, v] of Object.entries(patch)) if (v) n.set(k, v); else n.delete(k); return n }, { replace: true })
  const query = KEYS.filter((k) => p.get(k)).map((k) => `${k}=${encodeURIComponent(p.get(k)!)}`).join('&')
  const res = useLoad(() => api<Browse>(`/api/dishes?limit=60&${query}`), [query, user?.addresses.find((a) => a.is_default)?.id, user?.city, user?.diet, user?.allergens.join()])
  const section = p.get('section'), title = res.data?.sections.find((s) => s.key === section)?.name ?? 'Menu', filtered = KEYS.some((k) => k !== 'sort' && k !== 'section' && p.get(k))
  const warning = unlistedWarning([...(user?.allergens ?? []), p.get('without') ?? ''])
  const Toggle = ({ k, v, children }: { k: string; v: string; children: string }) => <button type="button" className="chip" aria-pressed={p.get(k) === v} onClick={() => set({ [k]: p.get(k) === v ? null : v })}>{children}</button>
  return (
    <div className="mx-auto w-full max-w-7xl px-4 pb-20 pt-4 sm:px-8">
      <h1 className="text-3xl sm:text-5xl">{title}{p.get('q') && <span className="text-oat">: “{p.get('q')}”</span>}</h1>
      <SearchBox className="mt-5 max-w-2xl" value={p.get('q') ?? ''} onSearch={(q) => set({ q: q || null })} />
      <nav aria-label="Menu categories" className="scrollbar-none sticky top-0 z-20 -mx-4 mt-5 flex gap-1 overflow-x-auto border-b border-line bg-midnight px-4 sm:mx-0 sm:px-0">
        {[{ key: '', name: 'All', dishes: 0 }, ...(res.data?.sections ?? [])].map((s) => { const on = (section ?? '') === s.key; return <button key={s.key} type="button" aria-current={on ? 'page' : undefined} onClick={() => set({ section: s.key || null })} className={`min-h-12 shrink-0 border-b-3 px-3.5 font-semibold ${on ? 'border-gold text-white' : 'border-transparent text-oat hover:text-ivory'}`}>{s.name}{s.dishes > 0 && <span className="ml-1.5 text-base opacity-70">{s.dishes}</span>}</button> })}
      </nav>
      <div className="mt-5 flex flex-wrap items-center gap-2" role="group" aria-label="Filters">
        <Toggle k="diet" v="veg">Veg</Toggle>{user?.diet !== 'veg' && user?.diet !== 'jain' && <Toggle k="kind" v="nonveg">Non-veg</Toggle>}{(user?.diet === 'nonveg' || user?.diet === 'eggetarian') && <Toggle k="diet" v="eggetarian">Eggetarian</Toggle>}<Toggle k="diet" v="jain">Jain</Toggle><Toggle k="max_price" v="150">Under ₹150</Toggle><Toggle k="max_price" v="250">Under ₹250</Toggle><Toggle k="max_price" v="400">Under ₹400</Toggle><Toggle k="min_spice" v="2">Spicy</Toggle><Toggle k="min_spice" v="3">Extra hot</Toggle><Toggle k="max_eta" v="30">Within 30 min</Toggle>
        <select className="field w-auto!" aria-label="Leave out an allergen" value={p.get('without') ?? ''} onChange={(e) => set({ without: e.target.value || null })}><option value="">Any allergen</option>{ALLERGENS.filter(([k]) => !user?.allergens.includes(k)).map(([k, n]) => <option key={k} value={k}>No {n.toLowerCase()}</option>)}</select>
        {filtered && <button type="button" className="inline-flex min-h-10 items-center gap-1.5 px-2 font-bold text-gold" onClick={() => setP(section ? { section } : {})}><X className="size-4" />Clear</button>}
        <select className="field ml-auto w-auto!" aria-label="Sort by" value={p.get('sort') ?? 'popular'} onChange={(e) => set({ sort: e.target.value === 'popular' ? null : e.target.value })}><option value="popular">{p.get('q') ? 'Best match' : 'Highest rated'}</option><option value="price">Price, low to high</option><option value="price_desc">Price, high to low</option><option value="spice">Spiciest</option></select>
      </div>
      <AllergyNote className="mt-5">{warning}</AllergyNote>
      <div className={`mt-6 ${res.loading && res.data ? 'opacity-50' : ''}`} aria-busy={res.loading}>
        {res.error ? <LoadError message={res.error} retry={res.reload} /> : !res.data ? <div className="grid grid-cols-2 gap-5 md:grid-cols-3 xl:grid-cols-4">{Array.from({ length: 8 }, (_, i) => <div key={i} className="skeleton aspect-[3/4]" />)}</div>
          : res.data.dishes.length ? <DishGrid dishes={res.data.dishes} /> : res.data.similar?.length ? <div><h2 className="text-2xl">No open restaurant in {res.data.city} has “{p.get('q')}” for you</h2><p className="mb-5 mt-2 text-lg">These are the most similar dishes on the menus here. They are not the same dish.</p><DishGrid dishes={res.data.similar} /></div> : <div className="py-16"><h2 className="text-2xl">{p.get('q') ? `No open restaurant in ${res.data.city} has “${p.get('q')}” for you` : 'Nothing matches that'}</h2><p className="mt-2 text-lg">Remove a filter, or try a broader word. Dishes that break your diet or allergy rules are never listed.</p></div>}
      </div>
    </div>
  )
}
