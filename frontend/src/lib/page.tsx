import { lazy, type ComponentType } from 'react'

type Load = () => Promise<{ default: ComponentType }>
const all: Load[] = []

/**
 * A page loaded on demand that renders at once if its code is already here. React.lazy alone always shows the fallback first, and React then
 * keeps any fallback on screen for at least 300 ms.
 */
export function page(load: Load) {
  let Ready: ComponentType | null = null, going: Promise<unknown> | null = null
  const get: Load = () => { const p = load(); going ??= p.then((m) => { Ready = m.default }); return p }
  const Later = lazy(get)
  const Page = () => (Ready ? <Ready /> : <Later />)
  all.push(get)
  return Object.assign(Page, { preload: () => { if (!going) void get(); return going! } })
}

/** Two seconds after signing in, when the first page has had the network and processor to itself, fetch the rest, so moving around needs no waiting. */
export function preloadTheRest() {
  const go = () => { for (const get of all) void get().catch(() => {}) }
  const t = setTimeout(() => { if ('requestIdleCallback' in window) requestIdleCallback(go, { timeout: 4000 }); else go() }, 2000)
  return () => clearTimeout(t)
}
