import { create } from 'zustand'
import { api } from './api'
import { useStore } from './store'
import type { Dish, Restaurant } from './types'

interface Favourites { ids: Set<string>; dishes: Dish[]; places: Restaurant[]; loaded: boolean; load: () => Promise<void>; toggle: (d: Dish) => Promise<void>; togglePlace: (r: Restaurant) => Promise<void> }

/** The heart flips at once and flips back if the server says no. */
export const useFavourites = create<Favourites>((set, get) => ({
  ids: new Set(), dishes: [], places: [], loaded: false,
  load: async () => { const [dishes, places] = await Promise.all([api<Dish[]>('/api/me/favourites'), api<Restaurant[]>('/api/me/favourite-restaurants')]); set({ dishes, places, ids: new Set(dishes.map((d) => d.dish_id)), loaded: true }) },
  toggle: async (d) => {
    const before = get(), on = !before.ids.has(d.dish_id), ids = new Set(before.ids)
    if (on) ids.add(d.dish_id); else ids.delete(d.dish_id)
    set({ ids, dishes: on ? [d, ...before.dishes] : before.dishes.filter((x) => x.dish_id !== d.dish_id) })
    try { await api(`/api/me/favourites/${d.dish_id}`, on ? 'PUT' : 'DELETE'); useStore.getState().say(on ? `${d.name} saved to favourites` : `${d.name} removed from favourites`) }
    catch (e) { set({ ids: before.ids, dishes: before.dishes }); useStore.getState().say((e as Error).message, true) }
  },
  togglePlace: async (r) => {
    const before = get().places, on = !before.some((x) => x.restaurant_id === r.restaurant_id)
    set({ places: on ? [r, ...before] : before.filter((x) => x.restaurant_id !== r.restaurant_id) })
    try { await api(`/api/me/favourite-restaurants/${r.restaurant_id}`, on ? 'PUT' : 'DELETE'); useStore.getState().say(on ? `${r.name} saved to favourites` : `${r.name} removed from favourites`) }
    catch (e) { set({ places: before }); useStore.getState().say((e as Error).message, true) }
  },
}))
