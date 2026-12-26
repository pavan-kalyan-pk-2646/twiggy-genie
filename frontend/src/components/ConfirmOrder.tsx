import { Check, MapPin, ShieldCheck, X } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { api } from '../lib/api'
import { rupees, unlistedWarning } from '../lib/format'
import { useReview } from '../lib/review'
import { useStore } from '../lib/store'
import type { Order, Preview, Totals, User } from '../lib/types'
import { useCountdown } from './Bill'
import { DishPhoto } from './DishPhoto'
import { PayWith, PaySheet, type PayMethod } from './Payment'
import { DietMark } from './ui'

type Line = { photos?: string[]; name: string; category: string; diet_type: string | null; quantity: number; unit_price: number; line_total: number; options?: { code: string; name: string; price: number }[] }

export const Lines = ({ items, photos }: { items: Line[]; photos?: boolean }) => (
  <ul className="divide-y divide-line">
    {items.map((i, n) => (
      <li key={n} className="flex items-start gap-4 py-3.5">
        {photos && <DishPhoto photos={i.photos} name={i.name} category={i.category} className="size-16 shrink-0 rounded-lg" />}
        <div className="min-w-0 flex-1"><p className="flex items-start gap-2 text-lg font-semibold leading-snug"><span className="mt-1"><DietMark type={i.diet_type} /></span>{i.name}</p>
          {!!i.options?.length && <p className="text-oat">{i.options.map((o) => (o.price ? `${o.name} (+${rupees(o.price)})` : o.name)).join(', ')}</p>}
          <p className="text-oat tabular-nums">{i.quantity} × {rupees(i.unit_price)}</p></div>
        <p className="text-lg font-semibold tabular-nums">{rupees(i.line_total)}</p>
      </li>
    ))}
  </ul>
)

/** No discount line: this server has no discounts, so there is never one to show. */
export const Sums = ({ t, label }: { t: Totals; label: string }) => (
  <dl className="space-y-1.5">
    {([['Subtotal', t.subtotal], ['Packaging', t.packaging_fee], ['Delivery fee', t.delivery_fee], ['Tax (5%)', t.tax]] as const).map(([k, v]) => <div key={k} className="flex justify-between text-oat"><dt>{k}</dt><dd className="tabular-nums">{rupees(v)}</dd></div>)}
    <div className="flex items-baseline justify-between border-t border-gold/50 pt-3"><dt className="text-xl font-bold">{label}</dt><dd className="text-4xl font-bold tabular-nums text-gold">{rupees(t.total)}</dd></div>
  </dl>
)

function Receipt({ o, close }: { o: Order; close: () => void }) {
  return (
    <div className="p-6 sm:p-9" role="status">
      <div className="flex items-center gap-4"><span className="grid size-14 shrink-0 place-items-center rounded-full bg-gold text-midnight"><Check className="size-8" strokeWidth={3} /></span><div><h2 className="text-3xl sm:text-4xl">Order placed</h2><p className="text-lg text-oat">{o.restaurant_name} has it. About {o.eta_minutes} minutes.</p></div></div>
      <dl className="mt-7 grid gap-4 rounded-xl bg-white/6 p-5 sm:grid-cols-2"><div><dt className="text-oat">Order ID</dt><dd className="text-2xl font-bold tracking-wide">{o.code}</dd></div><div><dt className="text-oat">Amount</dt><dd className="text-2xl font-bold tabular-nums">{rupees(o.totals.total)}</dd></div><div><dt className="text-oat">Placed</dt><dd>{new Date(o.placed_at).toLocaleString('en-IN', { dateStyle: 'medium', timeStyle: 'short' })}</dd></div><div><dt className="text-oat">Payment</dt><dd>{o.payment}</dd></div></dl>
      <div className="mt-5"><Lines items={o.items} /></div><div className="mt-3"><Sums t={o.totals} label="Total" /></div>
      <div className="mt-8 grid gap-3 sm:grid-cols-2"><Link to={`/orders/${o.order_id}/track`} onClick={close} className="btn btn-gold">Track this order</Link><button type="button" className="btn btn-glass" onClick={close}>Done</button></div>
    </div>
  )
}

function Ready({ p, busy }: { p: Preview; busy: boolean }) {
  const { place, refresh, close } = useReview(), nav = useNavigate(), left = useCountdown(p.expires_at), { cart, user } = useStore()
  const [budget, setBudget] = useState(false), [high, setHigh] = useState(false), [method, setMethod] = useState<PayMethod>('upi'), [paying, setPaying] = useState(false)
  const changed = !!cart && (cart.cart_id !== p.cart.cart_id || cart.version !== p.cart.version)
  useEffect(() => { if (changed && !busy) void refresh('Your cart changed, so here is the updated bill.') }, [changed, busy, refresh])
  const blocked = busy || changed || left === 0 || (p.needs_budget_approval && !budget) || (p.needs_high_value_approval && !high)
  const box = 'flex cursor-pointer items-start gap-3 rounded-xl bg-gold/12 p-4 font-semibold ring-1 ring-gold/50'
  const deliver = async (id: string) => { useStore.getState().setUser(await api<User>(`/api/me/addresses/${id}/default`, 'POST')); await refresh() }
  if (paying && method !== 'cod' && !changed) return <PaySheet method={method} amount={p.cart.totals.total} to={p.cart.restaurant_name ?? ''} pay={() => void place({ budget, high, method })} cancel={() => setPaying(false)} />
  return (
    <>
      <div className="grid gap-x-10 gap-y-7 p-6 sm:p-9 lg:grid-cols-[1.25fr_1fr] lg:grid-rows-[auto_1fr]">
        <section><h3 className="text-3xl">{p.cart.restaurant_name}</h3><p className="text-oat">{p.cart.item_count} {p.cart.item_count === 1 ? 'item' : 'items'}, about {p.cart.eta_minutes} minutes</p><div className="mt-3 border-y border-line"><Lines items={p.cart.items} photos /></div></section>
        <section className="space-y-6 lg:row-span-2">
          <div><p className="flex items-start gap-2"><MapPin className="mt-1 size-5 shrink-0 text-gold" /><span><span className="block font-semibold">Deliver to</span>{p.deliver_to}</span></p>
            {(user?.addresses.length ?? 0) > 1 && <label className="mt-2 block"><span className="sr-only">Change delivery address</span><select className="field" value={user!.addresses.find((a) => a.is_default)?.id} onChange={(e) => void deliver(e.target.value)}>{user!.addresses.map((a) => <option key={a.id} value={a.id}>{a.label}: {a.line1}, {a.city}</option>)}</select></label>}</div>
          <Sums t={p.cart.totals} label="To pay" />
          {p.cart.limits_applied.allergens.length > 0 && <p className="text-oat">Allergen checks use what the kitchen published. Kitchens can still have traces.</p>}
          {unlistedWarning(p.cart.limits_applied.allergens) && <p className="rounded-xl bg-coral/16 p-4 font-semibold">{unlistedWarning(p.cart.limits_applied.allergens)}</p>}
          {p.needs_budget_approval && <label className={box}><input type="checkbox" className="mt-1 size-5 accent-gold" checked={budget} onChange={(e) => setBudget(e.target.checked)} />This is over my {rupees(p.cart.limits_applied.budget ?? 0)} budget, and that’s fine.</label>}
          {p.needs_high_value_approval && <label className={box}><input type="checkbox" className="mt-1 size-5 accent-gold" checked={high} onChange={(e) => setHigh(e.target.checked)} />I’ve checked this order above ₹2,000.</label>}
        </section>
        <section className="lg:col-start-1"><PayWith value={method} onChange={setMethod} disabled={busy} /></section>
      </div>
      <footer className="sticky bottom-0 border-t border-gold/40 bg-midnight px-6 pb-[max(1.25rem,env(safe-area-inset-bottom))] pt-5 text-center sm:px-9">
        <p className="text-2xl font-bold tracking-wide text-gold sm:text-3xl">YOUR ORDER IS READY</p><p className="mt-1 text-lg">Nothing is ordered until you confirm.</p>
        <p className="mt-2 text-xl font-bold tabular-nums lg:hidden">To pay: {rupees(p.cart.totals.total)}</p>
        <div className="mx-auto mt-4 grid max-w-3xl gap-3 sm:grid-cols-[1.3fr_1fr]">
          {left === 0 ? <button type="button" className="btn btn-gold min-h-14" disabled={busy} onClick={() => void refresh()}>This bill expired. Get a new one</button>
            : <button type="button" className="btn btn-gold min-h-14 text-lg" disabled={blocked} onClick={() => (method === 'cod' ? void place({ budget, high, method }) : setPaying(true))}>{busy ? 'Placing your order' : method === 'cod' ? 'CONFIRM & PLACE ORDER' : `CONFIRM & PAY ${rupees(p.cart.totals.total)}`}</button>}
          <button type="button" className="btn btn-glass min-h-14" disabled={busy} onClick={() => { close(); nav('/cart') }}>GO BACK & EDIT CART</button>
        </div>
        <p className="mt-3 flex flex-wrap items-center justify-center gap-x-4 text-base text-oat tabular-nums"><span className="inline-flex items-center gap-1.5"><ShieldCheck className="size-4" />Confirmation {p.confirmation_id.slice(0, 12)}…</span>{left > 0 && <span>Price held for {Math.floor(left / 60)}:{String(left % 60).padStart(2, '0')}</span>}</p>
      </footer>
    </>
  )
}

/** The last step before an order. It shows the server's own bill; opening it orders nothing. */
export function ConfirmOrder() {
  const { open, preview, order, error, busy, close } = useReview(), box = useRef<HTMLDialogElement>(null)
  useEffect(() => { const d = box.current; if (open && d && !d.open) d.showModal?.(); if (!open && d?.open) d.close() }, [open])
  return (
    <dialog ref={box} className="confirm-order" aria-label={order ? 'Order receipt' : 'Confirm your order'} onCancel={(e) => { if (busy && !order) e.preventDefault() }} onClose={close}>
      {open && (
        <div>
          <header className="flex items-center justify-between border-b border-line px-6 py-4 sm:px-9"><h2 className="text-xl">{order ? 'Receipt' : 'Review your order'}</h2><button type="button" className="control" onClick={close} disabled={busy && !order} aria-label="Close"><X /></button></header>
          {error && !order && <p role="alert" className="mx-6 mt-5 rounded-xl bg-coral/18 px-4 py-3 font-semibold ring-1 ring-coral/60 sm:mx-9">{error}</p>}
          {order ? <Receipt o={order} close={close} /> : preview ? <Ready key={preview.confirmation_id} p={preview} busy={busy} /> : busy ? <div className="space-y-4 p-9" aria-busy="true"><div className="skeleton h-24" /><div className="skeleton h-56" /></div>
            : <div className="p-9 text-center"><Link to="/cart" onClick={close} className="btn btn-gold">Go to your cart</Link></div>}
        </div>
      )}
    </dialog>
  )
}
