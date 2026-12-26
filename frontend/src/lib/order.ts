import { useEffect, useState } from 'react'
import { api, ApiError, stream } from './api'
import type { Order } from './types'

export const isOver = (o: Order | null) => o?.status === 'DELIVERED' || o?.status === 'CANCELLED'

/** Follows one order over Server-Sent Events until it ends. If the connection drops it asks once the ordinary way, says so, and reconnects with longer waits. */
export function useOrder(id: string, first: Order | null = null) {
  const [order, setOrder] = useState<Order | null>(first), [error, setError] = useState(''), [lost, setLost] = useState(false), [n, setN] = useState(0), over = isOver(first)
  useEffect(() => {
    if (over) return
    const ctl = new AbortController()
    let live = true
    void (async () => {
      setError('')
      let last: Order | null = null, wait = 1000
      while (live && !isOver(last)) {
        try {
          for await (const { event, data } of stream(`/api/orders/${id}/stream`, { signal: ctl.signal })) {
            if (event === 'order') { last = data; wait = 1000; setOrder(data); setError(''); setLost(false) }
          }
        } catch (e) {
          if (!live) return
          if (e instanceof ApiError && (e.status === 404 || e.status === 401)) { setError(e.message); return }
        }
        if (!live || isOver(last)) return
        setLost(true)
        try { last = await api<Order>(`/api/orders/${id}`); if (live) setOrder(last) } catch (e) { if (live) setError((e as Error).message) }
        await new Promise((r) => setTimeout(r, wait))
        wait = Math.min(wait * 2, 15_000)
      }
    })()
    return () => { live = false; ctl.abort() }
  }, [id, n, over])
  return { order, setOrder, error, lost, retry: () => setN((x) => x + 1) }
}
