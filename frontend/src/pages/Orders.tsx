import { Link } from 'react-router-dom'
import { DishPhoto } from '../components/DishPhoto'
import { Reorder } from '../components/Reorder'
import { LoadError } from '../components/ui'
import { api } from '../lib/api'
import { rupees, STATUS, useLoad, useTitle } from '../lib/format'
import { useStore } from '../lib/store'
import type { Order } from '../lib/types'

export default function Orders() {
  useTitle('Orders')
  const latest = useStore((s) => s.lastOrder?.order_id), { data, error, reload } = useLoad(() => api<Order[]>('/api/orders'), [latest])
  if (error) return <LoadError message={error} retry={reload} />
  return (
    <div className="mx-auto w-full max-w-5xl px-4 pb-20 pt-4 sm:px-8">
      <h1 className="text-3xl sm:text-5xl">Your orders</h1>
      {data && !data.length && <p className="mt-6 text-lg">No orders yet. Your first one will show up here, with live progress. <Link to="/menu" className="font-bold text-gold underline underline-offset-4">Browse the menu</Link></p>}
      <ul className="mt-6 divide-y divide-line">
        {!data && Array.from({ length: 4 }, (_, i) => <li key={i} className="py-5"><div className="skeleton h-28" /></li>)}
        {data?.map((o) => {
          const live = o.status !== 'DELIVERED' && o.status !== 'CANCELLED'
          return (
            <li key={o.order_id} className="group relative grid grid-cols-[5rem_1fr] gap-x-5 gap-y-2 py-6 sm:grid-cols-[8rem_1fr_auto]">
              <DishPhoto photos={o.items[0]?.photos} name={o.items[0]?.name ?? ''} category={o.items[0]?.category} className="h-20 w-full rounded-lg sm:h-24" />
              <div className="min-w-0"><h2 className="text-xl sm:text-2xl"><Link to={`/orders/${o.order_id}/track`} className="after:absolute after:inset-0 group-hover:text-gold">{o.restaurant_name}</Link></h2><p className="mt-1">{o.items.map((i) => `${i.quantity} × ${i.name}`).join(', ')}</p><p className="text-oat">{new Date(o.placed_at).toLocaleString('en-IN', { dateStyle: 'medium', timeStyle: 'short' })}, {o.code}</p></div>
              <div className="max-sm:col-start-2 sm:text-right"><p className={`font-bold ${live ? 'text-sky' : o.status === 'CANCELLED' ? 'text-coral' : 'text-gold'}`}>{STATUS[o.status]}</p><p className="text-xl font-bold tabular-nums">{rupees(o.totals.total)}</p>{!live && <div className="mt-2"><Reorder o={o} /></div>}</div>
            </li>
          )
        })}
      </ul>
    </div>
  )
}
