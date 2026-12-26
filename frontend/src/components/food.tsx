import { Clock, Plus } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { costOf, rupees } from '../lib/format'
import { useStore } from '../lib/store'
import type { Dish, Restaurant } from '../lib/types'
import { placeDish } from '../lib/photos'
import { DishDialog } from './DishDialog'
import { DishPhoto } from './DishPhoto'
import { DietMark, Rating, Spice, Stepper } from './ui'

/** Add / quantity control. Asks before throwing away a cart from another restaurant. */
export function AddButton({ dish, open = true, choose }: { dish: Dish; open?: boolean; choose?: () => void }) {
  const { cart, changeItem, say } = useStore()
  const [busy, setBusy] = useState(false)
  const [clash, setClash] = useState(false)
  const line = cart?.items.find((i) => i.dish_id === dish.dish_id && !i.options?.length)
  const change = async (n: number, mode: 'add' | 'set', replace = false) => {
    setBusy(true)
    const ok = await changeItem(dish.dish_id, n, mode, replace)
    setBusy(false); setClash(!ok)
    if (ok && mode === 'add' && useStore.getState().cart?.items.some((i) => i.dish_id === dish.dish_id)) say(`${dish.name} added`)
  }
  if (!dish.safe_for_you) return null
  if (!dish.is_available) return <span className="font-semibold opacity-75">Sold out</span>
  if (!open) return <span className="font-semibold opacity-75">Closed</span>
  if (dish.options?.length && choose) { // sizes and extras are picked in the dish window
    const n = cart?.items.filter((i) => i.dish_id === dish.dish_id).reduce((a, i) => a + i.quantity, 0) ?? 0
    return <button type="button" className="btn btn-ink btn-sm relative z-10" onClick={choose} aria-label={`Choose options for ${dish.name}`}><Plus className="size-4" />{n ? `${n} in cart` : 'Add'}</button>
  }
  if (line) return <Stepper value={line.quantity} busy={busy} label={dish.name} onChange={(n) => change(n, 'set')} />
  if (clash) return (
    <span className="flex flex-col items-end gap-2 text-right" role="alert">
      <span className="max-w-56 text-base leading-snug">One order comes from one restaurant, and your cart is from {cart?.restaurant_name}. Start a new cart?</span>
      <span className="flex gap-2"><button type="button" className="btn btn-line btn-sm" onClick={() => setClash(false)}>Keep my cart</button><button type="button" className="btn btn-ink btn-sm" onClick={() => change(1, 'add', true)}>New cart</button></span>
    </span>
  )
  return <button type="button" className="btn btn-ink btn-sm" disabled={busy} onClick={() => change(1, 'add')} aria-label={`Add ${dish.name}`}><Plus className="size-4" />Add</button>
}

/** One restaurant. The picture is a dish it really serves, because the dataset has no photographs of the places themselves. */
export function RestaurantCard({ r, open }: { r: Restaurant; open?: () => void }) {
  const dish = placeDish(r.restaurant_id, r.matching_dishes ?? [], r.cuisines[0]), name = 'text-left text-xl after:absolute after:inset-0 group-hover:text-gold'
  return (
    <article className="group relative flex h-full flex-col overflow-hidden rounded-xl bg-plum ring-1 ring-line hover:ring-oat">
      <div className="relative">
        <DishPhoto name={dish} className={`aspect-[16/10] w-full ${r.is_open ? '' : 'opacity-50 grayscale'}`} />
        {!r.is_open && <span className="absolute left-3 top-3 rounded-md bg-abyss px-2.5 py-1 font-semibold">{r.opens_at ? `Closed, opens ${r.opens_at}` : 'Not taking orders'}</span>}
        {r.is_pure_veg && <span className="absolute bottom-3 left-3 inline-flex items-center gap-1.5 rounded-md bg-abyss px-2.5 py-1 font-semibold"><DietMark type="veg" />Pure veg</span>}
      </div>
      <div className="flex flex-1 flex-col p-4">
        <div className="flex items-start justify-between gap-3"><h3 className="min-w-0">{open ? <button type="button" onClick={open} className={`${name} font-bold`}>{r.name}</button> : <Link to={`/restaurants/${r.restaurant_id}`} className={name}>{r.name}</Link>}</h3><span className="shrink-0"><Rating value={r.rating} /></span></div>
        <p className="text-oat">{r.cuisines.join(', ')}{r.area && `, ${r.area}`}</p>
        <p className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1"><span className="inline-flex items-center gap-1.5"><Clock className="size-4 text-gold" aria-hidden="true" />{r.eta_minutes} min</span><span>{r.distance_km} km</span>{costOf(r) && <span className="text-gold" title="Price level, from ₹ to ₹₹₹₹">{costOf(r)}</span>}</p>
        {r.matching_dishes.length > 0 && <p className="mt-3 line-clamp-1 border-t border-line pt-3 text-oat">{r.matching_dishes.map((d) => `${d.name} ${rupees(d.price)}`).join(', ')}</p>}
      </div>
    </article>
  )
}
export const RestaurantGrid = ({ places }: { places: Restaurant[] }) => <ul className="grid gap-5 sm:grid-cols-2 xl:grid-cols-3">{places.map((r) => <li key={r.restaurant_id}><RestaurantCard r={r} /></li>)}</ul>

export function MenuLine({ d, open }: { d: Dish; open: boolean }) {
  const blocked = !d.safe_for_you, [more, setMore] = useState(false)
  return (
    <li className={`grid grid-cols-[1fr_auto] items-start gap-x-5 gap-y-1 border-b border-ink/12 py-5 last:border-0 sm:grid-cols-[6.5rem_1fr_auto] ${blocked ? 'text-ink/75' : ''}`}>
      <DishPhoto photos={d.photos} name={d.name} category={d.category} description={d.description} className={`row-span-2 h-20 w-full rounded-lg max-sm:hidden ${blocked ? 'opacity-50 grayscale' : ''}`} />
      <div className="min-w-0">
        <h4 className="flex items-baseline gap-2 text-lg font-bold leading-snug">
          <span className="translate-y-0.5"><DietMark type={d.diet_type} /></span><button type="button" onClick={() => setMore(true)} aria-haspopup="dialog" className={`text-left hover:text-gold hover:underline ${blocked ? 'line-through decoration-1' : ''}`}>{d.name}</button><Spice level={d.spice_level} />
          <span className="leader max-sm:hidden" aria-hidden="true" /><span className="font-display text-xl font-normal max-sm:ml-auto">{rupees(d.price)}</span>
        </h4>
        <p className="mt-0.5 max-w-[62ch]">{d.description}</p>
        {blocked ? <p className="mt-1 font-semibold text-chilli">{d.blocked_reasons.join(' ')}</p>
          : <p className="mt-0.5 text-ink/80">{d.allergen_info_available ? (d.allergens.length ? `Contains ${d.allergens.map((a) => a.replace('_', ' ')).join(', ')}` : 'No common allergens listed') : 'Allergens not published'}</p>}
      </div>
      <div className="flex justify-end max-sm:col-start-2 max-sm:row-start-1 max-sm:self-center"><AddButton dish={d} open={open} choose={() => setMore(true)} /></div>
      {more && <DishDialog d={d} open={open} close={() => setMore(false)} />}
    </li>
  )
}
