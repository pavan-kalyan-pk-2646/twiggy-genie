import { ArrowLeft, Clock, Heart, Sparkles } from 'lucide-react'
import { useMemo, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { DishPhoto } from '../components/DishPhoto'
import { MenuLine } from '../components/food'
import { DietMark, LoadError, Rating } from '../components/ui'
import { api } from '../lib/api'
import { costOf, rupees, useLoad, useTitle } from '../lib/format'
import { useFavourites } from '../lib/favourites'
import { placeDish } from '../lib/photos'
import { useStore } from '../lib/store'
import type { Dish, Menu } from '../lib/types'

export default function RestaurantPage() {
  const { id } = useParams()
  const { user, cart } = useStore()
  const { data, error, loading, reload } = useLoad(() => api<Menu>(`/api/restaurants/${id}/menu`), [id, user?.diet, user?.allergens.join(), user?.addresses.find((a) => a.is_default)?.id])
  const [onlySafe, setOnlySafe] = useState(false)
  const [find, setFind] = useState('')
  useTitle(data?.restaurant.name ?? 'Menu')
  const groups = useMemo(() => {
    const g = new Map<string, Dish[]>()
    for (const d of data?.dishes ?? []) if ((!onlySafe || d.safe_for_you) && d.name.toLowerCase().includes(find.toLowerCase())) g.set(d.category || 'Menu', [...(g.get(d.category || 'Menu') ?? []), d])
    for (const l of g.values()) l.sort((a, b) => Number(b.safe_for_you) - Number(a.safe_for_you) || (b.rating ?? 0) - (a.rating ?? 0))
    const side = (c: string) => Number(/bread|soup|dessert|beverage|drink/i.test(c))
    return [...g].sort((a, b) => side(a[0]) - side(b[0]) || b[1].length - a[1].length)
  }, [data, onlySafe, find])
  const saved = useFavourites((s) => s.places.some((x) => x.restaurant_id === id)), togglePlace = useFavourites((s) => s.togglePlace)
  if (error) return <LoadError message={error} retry={reload} />
  if (!data) return <div className="mx-auto w-full max-w-5xl space-y-5 px-4 py-10" aria-busy={loading}><div className="skeleton h-56" /><div className="skeleton h-96" /></div>
  const r = data.restaurant, blocked = data.dishes.filter((d) => !d.safe_for_you).length
  const here = cart?.restaurant_id === r.restaurant_id && cart.item_count > 0
  const slug = (c: string) => 'c-' + c.toLowerCase().replace(/\W+/g, '-')

  return (
    <div className="flex flex-1 flex-col">
      <section className="relative isolate overflow-hidden">
        <div className="absolute inset-0 -z-10 opacity-20 sm:left-[45%] sm:opacity-100"><DishPhoto large eager name={placeDish(r.restaurant_id, data.dishes.filter((d) => d.safe_for_you), r.cuisines[0])} className="size-full" /><div className="absolute inset-0 bg-[linear-gradient(90deg,var(--color-midnight),transparent_35%)] max-sm:hidden" /></div>
        <div className="mx-auto max-w-6xl px-4 pb-24 pt-6 sm:px-8">
          <Link to="/restaurants" className="inline-flex min-h-11 items-center gap-2 font-semibold hover:text-gold"><ArrowLeft className="size-5" />All restaurants</Link>
          <h1 className="mt-4 max-w-[18ch] text-3xl sm:text-5xl">{r.name}</h1>
          <button type="button" className="chip mt-4" aria-pressed={saved} onClick={() => void togglePlace(r)}><Heart className={`size-4 ${saved ? 'fill-current' : ''}`} />{saved ? 'Saved' : 'Save restaurant'}</button>
          <p className="mt-3 max-w-[48ch] text-lg text-oat">{r.description}</p>
          <p className="mt-5 flex flex-wrap items-center gap-x-6 gap-y-2 text-lg">
            <span className="flex items-center gap-2"><Rating value={r.rating} />{r.rating_count > 0 && <span>({r.rating_count.toLocaleString('en-IN')})</span>}</span>
            <span className="inline-flex items-center gap-1.5"><Clock className="size-5 text-gold" />{r.eta_minutes} min, {r.distance_km} km</span>
            {costOf(r) && <span>{costOf(r)}</span>}
            {r.is_pure_veg && <span className="inline-flex items-center gap-1.5"><DietMark type="veg" />Pure veg</span>}
          </p>
          {!r.is_open && <p className="mt-5 w-fit rounded-xl bg-chilli px-4 py-2.5 font-bold">{r.opens_at && r.opens_at !== r.closes_at ? `Closed now. Opens at ${r.opens_at}.` : 'Not taking orders right now.'}</p>}
        </div>
      </section>
      <div className="paper relative -mt-10 flex-1 rounded-t-3xl">
        <div className="mx-auto grid max-w-6xl gap-x-12 px-4 pb-28 pt-10 sm:px-8 lg:grid-cols-[13rem_1fr]">
          <nav aria-label="Menu sections" className="scrollbar-none sticky top-0 z-10 -mx-4 flex gap-1 overflow-x-auto bg-ivory/95 px-4 py-3 lg:top-6 lg:mx-0 lg:block lg:self-start lg:bg-transparent lg:p-0">
            {groups.map(([c, l]) => <a key={c} href={`#${slug(c)}`} className="flex shrink-0 justify-between gap-3 rounded-lg px-3 py-2 text-lg font-semibold hover:bg-violet/10">{c}<span className="opacity-70">{l.length}</span></a>)}
          </nav>
          <div>
            <div className="flex flex-wrap items-center gap-3 pt-3 lg:pt-0">
              <input className="field max-w-xs flex-1" type="search" placeholder="Find on this menu" aria-label="Find on this menu" value={find} onChange={(e) => setFind(e.target.value)} />
              {blocked > 0 && <button type="button" className="chip" aria-pressed={onlySafe} onClick={() => setOnlySafe(!onlySafe)}>Hide {blocked} that don’t suit me</button>}
              <Link to="/genie" state={{ ask: `What's the menu at ${r.name}?` }} className="chip"><Sparkles className="size-4 text-brass" />Ask Genie to choose</Link>
            </div>
            {groups.map(([c, l]) => (
              <section key={c} id={slug(c)} className="scroll-mt-20 pt-10"><h2 className="border-b-2 border-ink pb-2 text-3xl">{c}</h2><ul>{l.map((d) => <MenuLine key={d.dish_id} d={d} open={r.is_open} />)}</ul></section>
            ))}
            {!groups.length && <p className="py-14 text-lg">{find ? `Nothing here matches “${find}”.` : 'No dishes on this menu suit your preferences.'}</p>}
          </div>
        </div>
        {here && (
          <div className="sticky bottom-18 z-20 px-4 pb-3 md:bottom-4">
            <Link to="/cart" className="btn btn-gold mx-auto flex max-w-xl justify-between! px-6 shadow-plate"><span>{cart!.item_count} {cart!.item_count === 1 ? 'item' : 'items'}, {rupees(cart!.totals.total)}</span><span>View cart</span></Link>
          </div>
        )}
      </div>
    </div>
  )
}
