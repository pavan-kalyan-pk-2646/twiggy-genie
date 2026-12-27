import { create } from 'zustand'
import { api, ApiError, stream } from './api'
import { useStore } from './store'
import type { Card, ChatMessage, Preview, TraceStep, User } from './types'
import type { GenieMode } from '../three/support'

const KEY = 'twiggy.chat'
const remember = (id: string | null) => { try { if (id) sessionStorage.setItem(KEY, id); else sessionStorage.removeItem(KEY) } catch { /* fine */ } }
const recall = () => { try { return sessionStorage.getItem(KEY) } catch { return null } }

interface ChatState {
  id: string | null; messages: ChatMessage[]; busy: boolean; mode: GenieMode; owner: string | null
  send: (text: string, confirm?: string) => Promise<string>
  open: (id: string | null) => Promise<void>
  resume: (owner: string) => Promise<void>
  stop: () => void
  /** Set by the confirmation screen, which opens when the server says the customer is ready to order. */
  onReview: ((p: Preview) => void) | null
}
let ctl: AbortController | null = null
let n = 0

export const useChat = create<ChatState>((set, get) => {
  const last = (f: (m: ChatMessage) => ChatMessage) => set((s) => ({ messages: s.messages.map((m, i) => (i === s.messages.length - 1 ? f(m) : m)) }))
  return {
    id: null, messages: [], busy: false, mode: 'idle', owner: null, onReview: null,
    /** Every step shown in the trace is an event the backend sent when it really ran that tool. */
    send: async (text, confirm) => {
      if (get().busy) return ''
      set((s) => ({ busy: true, mode: 'thinking', messages: [...s.messages, { id: `u${++n}`, role: 'user', content: text, trace: [], cards: [] }, { id: `a${n}`, role: 'assistant', content: '', trace: [], cards: [], streaming: true }] }))
      ctl = new AbortController()
      let finished = false
      try {
        for await (const { event, data } of stream('/api/genie/chat', { method: 'POST', body: { message: confirm ? '' : text, conversation_id: get().id, confirm, popup: true }, signal: ctl.signal })) {
          if (event === 'conversation') { set({ id: data.conversation_id }); remember(data.conversation_id) }
          else if (event === 'tool_start') { set({ mode: 'tool' }); last((m) => ({ ...m, trace: [...m.trace, data as TraceStep] })) }
          else if (event === 'phase') last((m) => ({ ...m, trace: [...m.trace, data as TraceStep] }))
          else if (event === 'review') { const p = get().messages.at(-1)?.cards.find((c) => c.type === 'preview' && c.data.confirmation_id === data.confirmation_id); if (p?.type === 'preview') get().onReview?.(p.data) }
          else if (event === 'tool_end') last((m) => ({ ...m, trace: m.trace.map((t) => (t.id === data.id ? { ...t, ...data } : t)) }))
          else if (event === 'delta') { if (get().mode !== 'speaking') set({ mode: 'speaking' }); last((m) => ({ ...m, content: m.content + data.text })) }
          else if (event === 'memory') { useStore.getState().say(`Saved to your preferences: ${data.saved.join(', ')}`); void api<User>('/api/me').then(useStore.getState().setUser, () => {}) }
          else if (event === 'cards') last((m) => ({ ...m, cards: data.cards as Card[] }))
          else if (event === 'reset') last((m) => ({ ...m, content: '', cards: data.keep_cards ? m.cards : [] }))
          else if (event === 'cart') useStore.getState().setCart(data)
          else if (event === 'card') { if (data.type === 'order' && data.data.status === 'PLACED') useStore.setState({ lastOrder: data.data }); last((m) => ({ ...m, cards: [...m.cards.filter((c) => c.type !== data.type), data as Card] })) }
          else if (event === 'error') { finished = true; last((m) => ({ ...m, streaming: false, error: data.message })) }
          else if (event === 'done') { finished = true; last((m) => ({ ...m, streaming: false, content: data.text })) }
        }
        if (!finished) last((m) => ({ ...m, streaming: false, error: 'The connection dropped before Genie finished. Check your cart, then ask again.' }))
      } catch (e) {
        const stopped = e instanceof DOMException && e.name === 'AbortError'
        if (e instanceof ApiError && e.status === 404) { set({ id: null }); remember(null) }
        last((m) => ({ ...m, streaming: false, error: stopped ? 'Stopped.' : (e as Error).message }))
      }
      // Cut off part-way: the server may have changed the cart or placed the order after the last event we saw. Ask it.
      if (!finished) await useStore.getState().loadCart().catch(() => {})
      set({ busy: false, mode: 'idle' })
      const m = get().messages.at(-1)
      return m?.error ? '' : m?.content ?? ''
    },
    open: async (id) => {
      if (!id) { set({ id: null, messages: [] }); remember(null); return }
      const c = await api<{ messages: ChatMessage[] }>(`/api/genie/conversations/${id}`)
      set({ id, messages: c.messages }); remember(id)
    },
    resume: async (owner) => {
      if (get().owner === owner) return
      set({ owner, id: null, messages: [] }) // never show one person's chat to another on a shared browser
      const id = recall()
      if (id) await get().open(id).catch(() => remember(null))
    },
    stop: () => ctl?.abort(),
  }
})
