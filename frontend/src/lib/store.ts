import { create } from 'zustand'
import { api, ApiError, getToken, setToken, whenUnauthorised } from './api'
import type { Cart, User } from './types'

interface State {
  user: User | null
  booted: boolean
  bootError: string | null
  cart: Cart | null
  /** The order that emptied the cart, so an empty panel can say why. */
  lastOrder: { order_id: string; code: string } | null
  /** Signed up in this visit, so the first page welcomes instead of greeting. */
  isNew: boolean
  toast: { id: number; text: string; bad?: boolean } | null
  boot: () => Promise<void>
  signIn: (kind: 'login' | 'register', body: Record<string, string>) => Promise<void>
  signOut: () => Promise<void>
  setUser: (u: User) => void
  setCart: (c: Cart) => void
  loadCart: () => Promise<void>
  /** mode 'set' with 0 removes the dish. Resolves to false when the cart belongs to another restaurant. */
  changeItem: (dishId: string, quantity: number, mode?: 'add' | 'set', replace?: boolean, options?: string[]) => Promise<boolean>
  clearCart: () => Promise<void>
  say: (text: string, bad?: boolean) => void
}

let toastId = 0
export const useStore = create<State>((set, get) => ({
  user: null, booted: false, bootError: null, cart: null, lastOrder: null, isNew: false, toast: null,
  boot: async () => {
    set({ booted: false, bootError: null })
    if (getToken()) {
      try {
        const [user, cart] = await Promise.all([api<User>('/api/me'), api<Cart>('/api/cart')])
        set({ user, cart })
      } catch (e) {
        if (!(e instanceof ApiError && e.status === 401)) set({ bootError: (e as Error).message })
      }
    }
    set({ booted: true })
  },
  signIn: async (kind, body) => {
    const r = await api<{ token: string; user: User }>(`/api/auth/${kind}`, 'POST', body)
    setToken(r.token)
    set({ user: r.user, bootError: null, isNew: kind === 'register' })
    await get().loadCart()
  },
  signOut: async () => {
    await api('/api/auth/logout', 'POST').catch(() => {})
    setToken(null)
    set({ user: null, cart: null, lastOrder: null })
  },
  setUser: (user) => { set({ user }); void get().loadCart().catch(() => {}) }, // limits and address change what the cart costs and allows
  setCart: (cart) => set({ cart }),
  loadCart: async () => set({ cart: await api<Cart>('/api/cart') }),
  changeItem: async (dish_id, quantity, mode = 'add', replace_cart = false, options) => {
    try {
      set({ cart: await api<Cart>('/api/cart/items', 'POST', { dish_id, quantity, mode, replace_cart, options }) })
      return true
    } catch (e) {
      if (e instanceof ApiError && e.code === 'DIFFERENT_RESTAURANT') return false
      get().say((e as Error).message, true)
      return true
    }
  },
  clearCart: async () => set({ cart: await api<Cart>('/api/cart', 'DELETE') }),
  say: (text, bad) => {
    const id = ++toastId
    set({ toast: { id, text, bad } })
    setTimeout(() => { if (get().toast?.id === id) set({ toast: null }) }, bad ? 7000 : 3500)
  },
}))

whenUnauthorised(() => { setToken(null); useStore.setState({ user: null, cart: null, lastOrder: null }) })
