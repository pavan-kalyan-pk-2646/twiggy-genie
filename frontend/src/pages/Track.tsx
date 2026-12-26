import { Check, ChefHat, ChevronDown, House, MapPin, PackageCheck, ReceiptText, Store, Truck, X } from 'lucide-react'
import { lazy, Suspense, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { Lines, Sums } from '../components/ConfirmOrder'
import { Reorder } from '../components/Reorder'
import { LoadError } from '../components/ui'
import { api } from '../lib/api'
import { STATUS, useTitle } from '../lib/format'
import { isOver, useOrder } from '../lib/order'
import { useStore } from '../lib/store'
import type { Order, OrderStatus } from '../lib/types'

const OrderMap = lazy(() => import('../components/OrderMap'))
const FLOW: [OrderStatus, typeof Check][] = [['PLACED', ReceiptText], ['ACCEPTED', Store], ['PREPARING', ChefHat], ['OUT_FOR_DELIVERY', Truck], ['DELIVERED', House]]
const clock = (t: string, seconds = false) => new Date(t).toLocaleTimeString('en-IN', { hour: 'numeric', minute: '2-digit', second: seconds ? '2-digit' : undefined })

/** The five stages as the server recorded them. There is no moving rider, because there is no real position to show. */
function Stages({ o }: { o: Order }) {
  const at = FLOW.findIndex(([s]) => s === o.status)
  return (
    <ol className="grid sm:grid-cols-5" aria-label="Order progress">
      {FLOW.map(([s, Icon], i) => {
        const e = o.events.find((x) => x.status === s), done = !!e && (i < at || s === 'DELIVERED' || o.status === 'CANCELLED'), now = i === at && s !== 'DELIVERED'
        return (
          <li key={s} aria-current={now ? 'step' : undefined} className="relative flex gap-4 pb-6 last:pb-0 sm:block sm:pb-0 sm:text-center">
            {i > 0 && <span aria-hidden="true" className={`absolute max-sm:-top-6 max-sm:left-[1.3125rem] max-sm:h-6 max-sm:w-0.5 sm:right-1/2 sm:top-[1.3125rem] sm:h-0.5 sm:w-full ${e ? 'bg-gold' : 'bg-line'}`} />}
            <span className={`relative z-10 grid size-11 shrink-0 place-items-center rounded-full sm:mx-auto ${done ? 'bg-gold text-midnight' : now ? 'bg-violet text-ivory ring-4 ring-violet/35' : 'bg-ocean text-muted ring-1 ring-line'}`}>{done ? <Check className="size-5" strokeWidth={3} /> : <Icon className="size-5" />}</span>
            <span className="sm:mt-3 sm:block"><span className={`block text-lg font-bold leading-tight ${e ? '' : 'text-muted'}`}>{STATUS[s]}</span><span className="text-base text-oat">{e ? <time dateTime={e.occurred_at}>{clock(e.occurred_at, true)}</time> : o.status === 'CANCELLED' ? 'Not reached' : 'Waiting'}</span></span>
          </li>
        )
      })}
    </ol>
  )
}

export default function Track() {
  const { id = '' } = useParams(), { order: o, setOrder, error, lost, retry } = useOrder(id), say = useStore((s) => s.say)
  const [asking, setAsking] = useState(false), [busy, setBusy] = useState(false)
  useTitle(o ? `${STATUS[o.status]}, ${o.code}` : 'Order')
  if (error && !o) return <LoadError message={error} retry={retry} />
  if (!o) return <div className="mx-auto w-full max-w-6xl space-y-5 px-4 py-8 sm:px-8"><div className="skeleton h-24" /><div className="skeleton h-48" /><div className="skeleton h-64" /></div>
  const cancelled = o.status === 'CANCELLED', over = isOver(o), count = o.items.reduce((n, i) => n + i.quantity, 0)
  const cancel = async () => {
    setBusy(true)
    try { setOrder(await api<Order>(`/api/orders/${o.order_id}/cancel`, 'POST')); say('Order cancelled') } catch (e) { say((e as Error).message, true) }
    setBusy(false); setAsking(false)
  }
  const card = 'rounded-xl bg-plum p-5 ring-1 ring-line sm:p-6'
  return (
    <div className="mx-auto w-full max-w-6xl px-4 pb-20 pt-4 sm:px-8">
      <section className={card}>
        <div className="flex flex-wrap items-start justify-between gap-x-10 gap-y-4">
          <div aria-live="polite"><p className="font-semibold text-oat">Order {o.code}</p><h1 className="mt-1 text-3xl sm:text-5xl">{STATUS[o.status]}</h1><p className="mt-2 text-lg">{cancelled ? 'Cancelled. Nothing was charged.' : o.events.at(-1)?.note}</p></div>
          {!over && <div className="sm:text-right"><p className="text-oat">Estimated delivery</p><p className="text-3xl font-bold tabular-nums text-gold sm:text-4xl">{clock(o.estimated_delivery_at)}</p><p>about {o.minutes_remaining} simulated minutes left</p></div>}
          {o.status === 'DELIVERED' && <div className="flex items-center gap-3"><PackageCheck className="size-9 text-gold" /><p><span className="block text-oat">Delivered at</span><span className="text-2xl font-bold tabular-nums">{clock(o.events.at(-1)!.occurred_at)}</span></p></div>}
        </div>
        {lost && !over && <p role="status" className="mt-4 rounded-lg bg-ocean px-4 py-3 font-semibold ring-1 ring-line">Connection lost. Reconnecting, so this may be a little behind.</p>}
        <div className="mt-8"><Stages o={o} /></div>
        <p className="mt-7 border-t border-line pt-4 text-base text-oat">{o.simulation_note}</p>
        <div className="mt-4 flex flex-wrap items-center gap-3">
          {over && <Reorder o={o} className="btn btn-gold" />}
          {o.can_cancel && (asking
            ? <div className="flex flex-wrap items-center gap-3" role="alert"><span className="text-lg font-semibold">Cancel this order?</span><button type="button" className="btn btn-gold btn-sm" disabled={busy} onClick={cancel}>Cancel order</button><button type="button" className="btn btn-glass btn-sm" onClick={() => setAsking(false)}>Keep it</button></div>
            : <button type="button" className="btn btn-glass" onClick={() => setAsking(true)}><X className="size-4" />Cancel order</button>)}
          {!over && !o.can_cancel && <p className="text-oat">The kitchen has started, so this order can no longer be cancelled.</p>}
        </div>
      </section>
      <div className="mt-6 grid items-start gap-6 lg:grid-cols-[1fr_22rem]">
        <div className="grid min-w-0 gap-6">
        <section className={card}><h2 className="mb-4 text-2xl">Where it’s going</h2><Suspense fallback={<div className="skeleton h-80" />}><OrderMap o={o} /></Suspense></section>
        <details className={`group ${card}`} open>
          <summary className="flex cursor-pointer list-none items-center justify-between gap-3"><h2 className="text-2xl">{count} {count === 1 ? 'item' : 'items'} from {o.restaurant_name}</h2><ChevronDown className="size-6 shrink-0 group-open:rotate-180" /></summary>
          <div className="mt-4 border-t border-line"><Lines items={o.items} photos /></div>
        </details>
        </div>
        <div className="grid gap-6">
          <section className={card}><h2 className="text-xl">Bill</h2><p className="mb-4 text-oat">{new Date(o.placed_at).toLocaleString('en-IN', { dateStyle: 'medium', timeStyle: 'short' })}</p><Sums t={o.totals} label={cancelled ? 'Not charged' : 'Total'} /><p className="mt-4 border-t border-line pt-3"><span className="block text-oat">Payment</span>{cancelled ? (o.paid_online ? 'Demo payment reversed. No real money was taken' : 'Nothing to pay') : o.paid_online ? `Paid by ${o.payment}` : o.status === 'DELIVERED' ? 'Paid in cash on delivery (simulated)' : 'Due in cash on delivery (simulated)'}</p></section>
          <section className={`${card} space-y-4`}>
            <p className="flex gap-3"><Store className="mt-1 size-5 shrink-0 text-gold" /><span><span className="block text-oat">Restaurant</span><Link to={`/restaurants/${o.restaurant_id}`} className="font-semibold underline underline-offset-4 hover:text-gold">{o.restaurant_name}</Link><span className="block">{o.restaurant_area && `${o.restaurant_area}, `}{o.distance_km} km away</span></span></p>
            <p className="flex gap-3"><MapPin className="mt-1 size-5 shrink-0 text-gold" /><span><span className="block text-oat">Delivering to {o.deliver_to.label}</span>{[o.deliver_to.line1, o.deliver_to.area, o.deliver_to.city].filter(Boolean).join(', ')}</span></p>
          </section>
        </div>
      </div>
    </div>
  )
}
