import { Clock, Minus, Plus, X } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { api } from '../lib/api'
import { allergenName, DISH_DIET, rupees, SPICE, unlistedWarning, useLoad } from '../lib/format'
import { useStore } from '../lib/store'
import type { Dish, Related } from '../lib/types'
import { AllergyNote } from './AllergyNote'
import { DemoTag, HeartButton } from './DishCard'
import { DishPhoto } from './DishPhoto'
import { DietMark, Rating } from './ui'

function Suggestions({ title, dishes, pick }: { title: string; dishes: Dish[]; pick: (d: Dish) => void }) {
  if (!dishes.length) return null
  return <section className="mt-7"><h3 className="text-xl">{title}</h3><ul className="scrollbar-none mt-3 flex gap-3 overflow-x-auto pb-1">{dishes.map((d) => <li key={d.dish_id} className="w-36 shrink-0"><button type="button" onClick={() => pick(d)} className="block w-full text-left hover:text-gold"><DishPhoto photos={d.photos} name={d.name} category={d.category} description={d.description} className="aspect-[4/3] w-full rounded-lg" /><span className="mt-1.5 line-clamp-2 block text-base font-semibold leading-snug">{d.name}</span><span className="text-base opacity-80">{rupees(d.price)}</span></button></li>)}</ul></section>
}

/** One dish in full: what the menu says, what it leaves out, choices with their prices, and what goes with it. */
export function DishDialog({ d: first, open, close }: { d: Dish; open: boolean; close: () => void }) {
  const box = useRef<HTMLDialogElement>(null), [d, setD] = useState(first), [picked, setPicked] = useState<string[]>([]), [qty, setQty] = useState(1), [busy, setBusy] = useState(false), [clash, setClash] = useState(false)
  const { changeItem, say, cart } = useStore(), signedIn = useStore((s) => !!s.user), warning = unlistedWarning(useStore((s) => s.user?.allergens))
  const more = useLoad(() => (signedIn ? api<Related>(`/api/dishes/${d.dish_id}/related`) : Promise.resolve(null)), [d.dish_id])
  useEffect(() => { box.current?.showModal?.() }, [])
  useEffect(() => { setPicked([]); setQty(1); setClash(false); box.current?.scrollTo?.(0, 0); if (signedIn) void api(`/api/me/recent/${d.dish_id}`, 'PUT').catch(() => {}) }, [d.dish_id, signedIn])
  const groups = d.options ?? [], extra = groups.flatMap((g) => g.choices).filter((c) => picked.includes(c.code)).reduce((n, c) => n + c.price, 0)
  const choose = (g: (typeof groups)[number], code: string) => setPicked((p) => (g.type === 'many' ? (p.includes(code) ? p.filter((x) => x !== code) : [...p, code]) : [...p.filter((x) => !g.choices.some((c) => c.code === x)), code]))
  const add = async (replace = false) => {
    setBusy(true)
    // The first choice of a pick-one group is the plain dish, so it is not sent.
    const codes = picked.filter((x) => !groups.some((g) => g.type === 'one' && g.choices[0]!.code === x))
    const before = useStore.getState().cart?.version, ok = await changeItem(d.dish_id, qty, 'add', replace, codes)
    setBusy(false); setClash(!ok)
    if (ok && useStore.getState().cart?.version !== before) { say(`${qty} × ${d.name} added`); close() }
  }
  const rows: [string, string][] = [
    ['Diet', d.diet_type ? DISH_DIET[d.diet_type] ?? d.diet_type : 'The menu doesn’t say'], ['Spice', d.spice_level === null ? 'The menu doesn’t say' : SPICE[d.spice_level]!],
    ['Allergens', !d.allergen_info_available ? 'Not published. Don’t assume it is safe.' : d.allergens.length ? d.allergens.map(allergenName).join(', ') : 'None of the common ones listed. Kitchens can still have traces.'],
    ['Ingredients', d.description && d.is_demo ? d.description : 'Not published by this kitchen'], ['One portion, delivered', `${rupees(d.total_for_one)} with fees and tax`],
  ]
  return (
    <dialog ref={box} className="dish-dialog paper" aria-label={d.name} onClose={close} onClick={(e) => { if (e.target === box.current) close() }}>
      <div className="relative"><DishPhoto large eager photos={d.photos} name={d.name} category={d.category} description={d.description} className="h-60 w-full sm:h-80" />
        <button type="button" className="control absolute right-3 top-3 bg-abyss/80" onClick={close} aria-label="Close"><X /></button>{signedIn && <HeartButton d={d} className="absolute right-16 top-3 size-11!" />}</div>
      <div className="p-5 sm:p-6">
        <h2 className="flex items-start gap-2 text-3xl"><span className="mt-2"><DietMark type={d.diet_type} /></span>{d.name}</h2>
        <p className="mt-1 flex flex-wrap items-center gap-x-4"><span>{d.restaurant_name}</span>{d.is_demo && <DemoTag />}<Rating value={d.rating} /><span className="inline-flex items-center gap-1.5"><Clock className="size-4 text-gold" />{d.eta_minutes} min</span></p>
        <AllergyNote className="mt-4">{warning}</AllergyNote>
        {groups.map((g) => (
          <fieldset key={g.code} className="mt-6"><legend className="text-lg font-bold">{g.name}<span className="font-normal opacity-75">{g.type === 'one' ? ', choose one' : ', optional'}</span></legend>
            <div className="mt-2 divide-y divide-ink/12 rounded-xl ring-1 ring-ink/15">
              {g.choices.map((c, i) => (
                <label key={c.code} className="flex min-h-12 cursor-pointer items-center gap-3 px-4 py-2 hover:bg-ink/5">
                  <input type={g.type === 'one' ? 'radio' : 'checkbox'} name={g.code} className="size-5 accent-gold" checked={picked.includes(c.code) || (g.type === 'one' && i === 0 && !g.choices.some((x) => picked.includes(x.code)))} onChange={() => choose(g, c.code)} />
                  <span className="flex-1">{c.name}{!!c.allergens?.length && <span className="block text-base opacity-75">Contains {c.allergens.map(allergenName).join(', ').toLowerCase()}</span>}</span><span className="tabular-nums">{c.price ? `+ ${rupees(c.price)}` : 'Included'}</span>
                </label>
              ))}
            </div>
          </fieldset>
        ))}
        <dl className="mt-6 divide-y divide-ink/15 border-y border-ink/15">{rows.map(([k, v]) => <div key={k} className="grid grid-cols-[8.5rem_1fr] gap-4 py-2.5"><dt className="opacity-80">{k}</dt><dd className="font-semibold">{v}</dd></div>)}</dl>
        {!d.safe_for_you && <p className="mt-4 font-semibold text-chilli">{d.blocked_reasons.join(' ')}</p>}
        {more.data && <><Suggestions title="Goes well with it" dishes={more.data.goes_with} pick={setD} /><Suggestions title="More like this" dishes={more.data.more_like_this} pick={setD} /></>}
      </div>
      {d.safe_for_you && signedIn && (
        <div className="sticky bottom-0 border-t border-ink/15 bg-ivory p-4">
          {clash && <p role="alert" className="mb-3 flex flex-wrap items-center gap-3">Your cart is from {cart?.restaurant_name}. One order comes from one kitchen.<button type="button" className="btn btn-gold btn-sm" onClick={() => void add(true)}>Replace the cart</button></p>}
          {!d.is_available || !open ? <p className="text-center font-semibold">{d.is_available ? 'This kitchen is closed now' : 'Sold out'}</p> : (
            <div className="flex items-center gap-3">
              <span className="inline-flex items-center rounded-xl ring-1 ring-ink/25" role="group" aria-label="Quantity"><button type="button" className="grid size-12 place-items-center" disabled={qty <= 1} onClick={() => setQty(qty - 1)} aria-label="One fewer"><Minus className="size-4" /></button><span className="min-w-6 text-center font-bold tabular-nums" aria-live="polite">{qty}</span><button type="button" className="grid size-12 place-items-center" disabled={qty >= 20} onClick={() => setQty(qty + 1)} aria-label="One more"><Plus className="size-4" /></button></span>
              <button type="button" className="btn btn-gold flex-1" disabled={busy} onClick={() => void add()}>Add to cart, {rupees((d.price + extra) * qty)}</button>
            </div>
          )}
        </div>
      )}
    </dialog>
  )
}
