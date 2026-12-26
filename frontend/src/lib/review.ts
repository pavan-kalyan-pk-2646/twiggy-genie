import { create } from 'zustand'
import { api, ApiError } from './api'
import { useChat } from './chat'
import { useStore } from './store'
import type { Order, Preview } from './types'

const RENEW = ['CART_CHANGED', 'CONFIRMATION_EXPIRED', 'CONFIRMATION_USED', 'CONFIRMATION_INVALID']

interface Review {
  open: boolean; busy: boolean; preview: Preview | null; order: Order | null; error: string
  /** The bill came from the chat, so the order goes through the chat too and Genie's reply matches it. */
  fromChat: boolean
  show: (from?: Preview) => Promise<void>
  refresh: (why?: string) => Promise<void>
  place: (ok: { budget: boolean; high: boolean; method?: 'upi' | 'card' | 'netbanking' | 'wallet' | 'cod' }) => Promise<void>
  close: () => void
}

/** The order confirmation screen. Opening it only asks for a bill. `place` runs from one button and nowhere else. */
export const useReview = create<Review>((set, get) => ({
  open: false, busy: false, preview: null, order: null, error: '', fromChat: false,
  show: async (from) => { set({ open: true, preview: from ?? null, fromChat: !!from, order: null, error: '' }); if (!from) await get().refresh() },
  refresh: async (why = '') => {
    set({ busy: true, error: why })
    try { set({ preview: await api<Preview>('/api/orders/preview', 'POST'), fromChat: false }) } catch (e) { set({ preview: null, error: (e as Error).message }) }
    set({ busy: false })
  },
  place: async ({ budget, high, method = 'cod' }) => {
    const { preview: p, busy, fromChat, order } = get()
    if (!p || busy || order) return // one press, one request
    set({ busy: true, error: '' })
    try {
      let placed: Order | undefined
      if (fromChat) {
        await useChat.getState().send('Yes, place this order', p.confirmation_id)
        const m = useChat.getState().messages.at(-1)
        placed = m?.cards.flatMap((c) => (c.type === 'order' && c.data.confirmation_id === p.confirmation_id ? [c.data] : []))[0]
        if (!placed) { await get().refresh(m?.error ?? m?.content ?? 'The order was not placed.'); return }
      } else placed = await api<Order>('/api/orders', 'POST', { confirmation_id: p.confirmation_id, approve_over_budget: budget, acknowledge_high_value: high })
      // The order stands either way. If the demo payment can't be recorded, it stays cash on delivery and the receipt says so.
      if (method !== 'cod') placed = await api<Order>(`/api/orders/${placed.order_id}/payment`, 'POST', { method }).catch(() => placed!)
      set({ order: placed, busy: false })
      useStore.setState({ lastOrder: placed })
      await useStore.getState().loadCart().catch(() => {}) // the order stands even if this refresh fails
    } catch (e) {
      if (e instanceof ApiError && RENEW.includes(e.code)) { await useStore.getState().loadCart().catch(() => {}); await get().refresh(e.message) }
      else set({ busy: false, error: (e as Error).message })
    }
  },
  close: () => { if (!get().busy || get().order) set({ open: false, preview: null, order: null, error: '' }) },
}))

useChat.setState({ onReview: (p) => void useReview.getState().show(p) })
