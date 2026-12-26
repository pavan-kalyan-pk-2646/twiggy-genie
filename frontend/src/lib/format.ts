import { useCallback, useEffect, useState } from 'react'
import type { OrderStatus } from './types'

export const rupees = (n: number) => '₹' + n.toLocaleString('en-IN', { minimumFractionDigits: Number.isInteger(n) ? 0 : 2, maximumFractionDigits: 2 })
export const DIET_LABEL: Record<string, string> = { veg: 'Vegetarian', jain: 'Jain', eggetarian: 'Eggetarian', nonveg: 'Everything', egg: 'Contains egg' }
export const DISH_DIET: Record<string, string> = { veg: 'Vegetarian', jain: 'Jain', egg: 'Contains egg', nonveg: 'Non-vegetarian' }
export const ALLERGENS: [string, string][] = [
  ['peanuts', 'Peanuts'], ['tree_nuts', 'Tree nuts'], ['dairy', 'Dairy'], ['gluten', 'Gluten'], ['eggs', 'Eggs'],
  ['soy', 'Soy'], ['fish', 'Fish'], ['shellfish', 'Shellfish'], ['sesame', 'Sesame'], ['mustard', 'Mustard'],
]
export const allergenName = (c: string) => ALLERGENS.find(([k]) => k === c)?.[1] ?? c.replace(/_/g, ' ')
const SELDOM_LISTED = ['fish', 'sesame', 'mustard']
/** Menus here never list these, so a dish that doesn't mention one is not proven free of it. Mirrors the server's own warning. */
export const unlistedWarning = (allergens: string[] = []) => {
  const names = SELDOM_LISTED.filter((k) => allergens.includes(k))
  return names.length ? `Restaurants here don’t list ${names.join(' or ')}, so no dish can be guaranteed free of ${names.length === 1 ? 'it' : 'them'}. Please ask the restaurant before you order.` : ''
}
export const SPICE = ['Not spicy', 'Mild', 'Medium', 'Hot']
/** Whatever the catalogue says about cost: a price for two, or a band from ₹ to ₹₹₹₹. */
export const costOf = (r: { price_for_two: number | null; price_band?: number | null }) => (r.price_for_two ? `${rupees(r.price_for_two)} for two` : r.price_band ? '₹'.repeat(r.price_band) : '')
export const CITIES = ['Hyderabad', 'Bengaluru', 'Mumbai', 'Delhi', 'Chennai', 'Pune']
export const STATUS: Record<OrderStatus, string> = {
  PLACED: 'Order placed', ACCEPTED: 'Accepted', PREPARING: 'Being prepared', OUT_FOR_DELIVERY: 'On the way', DELIVERED: 'Delivered', CANCELLED: 'Cancelled',
}

export function useLoad<T>(load: () => Promise<T>, deps: unknown[]) {
  const [state, setState] = useState<{ data: T | null; error: string | null; loading: boolean }>({ data: null, error: null, loading: true })
  const [n, setN] = useState(0)
  useEffect(() => {
    let live = true
    setState((s) => ({ ...s, loading: true, error: null }))
    load().then((data) => live && setState({ data, error: null, loading: false }), (e: Error) => live && setState({ data: null, error: e.message, loading: false }))
    return () => { live = false }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, n])
  return { ...state, reload: useCallback(() => setN((x) => x + 1), []) }
}

export function useMedia(q: string) {
  const [m, setM] = useState(() => typeof matchMedia !== 'undefined' && matchMedia(q).matches)
  useEffect(() => {
    const l = matchMedia(q), f = () => setM(l.matches)
    f(); l.addEventListener('change', f)
    return () => l.removeEventListener('change', f)
  }, [q])
  return m
}
export const useReducedMotion = () => useMedia('(prefers-reduced-motion: reduce)')
export function useTitle(t: string) { useEffect(() => { document.title = t ? `${t} | Twiggy Genie` : 'Twiggy Genie' }, [t]) }
