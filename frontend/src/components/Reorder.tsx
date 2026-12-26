import { RotateCcw } from 'lucide-react'
import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { api, ApiError } from '../lib/api'
import { useStore } from '../lib/store'
import type { Cart, Order } from '../lib/types'

/** Puts a past order back in the cart at today's prices. It never orders by itself. */
export function Reorder({ o, className = 'btn btn-glass btn-sm' }: { o: Order; className?: string }) {
  const [busy, setBusy] = useState(false), [clash, setClash] = useState(''), nav = useNavigate(), { setCart, say } = useStore()
  const go = async (replace: boolean) => {
    setBusy(true)
    try {
      const r = await api<{ cart: Cart; skipped: { name: string; reason: string }[] }>(`/api/orders/${o.order_id}/reorder?replace=${replace}`, 'POST')
      setCart(r.cart); say(r.skipped.length ? `Added, except: ${r.skipped.map((x) => x.reason).join(' ')}` : 'Your order is back in the cart', r.skipped.length > 0); nav('/cart')
    } catch (e) { if (e instanceof ApiError && e.code === 'CART_NOT_EMPTY') setClash(e.message); else say((e as Error).message, true) }
    setBusy(false)
  }
  if (clash) return <span role="alert" className="relative z-10 flex flex-wrap items-center gap-2"><span>{clash}</span><button type="button" className="btn btn-gold btn-sm" disabled={busy} onClick={() => void go(true)}>Replace</button><button type="button" className="btn btn-glass btn-sm" onClick={() => setClash('')}>Keep my cart</button></span>
  return <button type="button" className={`${className} relative z-10`} disabled={busy} onClick={() => void go(false)}><RotateCcw className="size-4" />Order again</button>
}
