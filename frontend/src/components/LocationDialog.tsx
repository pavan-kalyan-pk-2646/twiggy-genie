import { Building2, LoaderCircle, LocateFixed, MapPin, Search, X } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../lib/api'
import { useStore } from '../lib/store'
import type { Address, User } from '../lib/types'

type Area = { city: string; area: string }
type Spot = Area & { served: boolean; distance_km: number }
/** What the browser said, in words. Nothing here pretends a position was found when it was not. */
const WHY: Record<number, string> = { 1: 'Location permission is off, so we don’t know where you are. Search for your area below instead.', 2: 'Your device couldn’t find its position. Search for your area below instead.', 3: 'Finding your position took too long. Try again, or search for your area below.' }
export const placeLine = (a?: Address) => (a ? [a.line1, a.area, a.city].filter(Boolean).join(', ') : '')
export const currentAddress = (u: User): Address | undefined => u.addresses.find((a) => a.is_default) ?? u.addresses[0]

/** Where to deliver. Position sharing is optional: picking an area by hand always works. */
export function LocationDialog({ open, close }: { open: boolean; close: () => void }) {
  const { user, setUser, say } = useStore(), box = useRef<HTMLDialogElement>(null)
  const [q, setQ] = useState(''), [found, setFound] = useState<Area[]>([]), [busy, setBusy] = useState(''), [note, setNote] = useState('')
  useEffect(() => { const d = box.current; if (open && d && !d.open) d.showModal(); if (!open && d?.open) d.close() }, [open])
  useEffect(() => {
    if (!open) return
    const c = new AbortController(), city = q.trim() ? '' : `&city=${encodeURIComponent(user?.city ?? '')}`
    const t = setTimeout(() => { api<Area[]>(`/api/areas?q=${encodeURIComponent(q.trim())}${city}`, 'GET', undefined, c.signal).then(setFound, () => {}) }, q ? 180 : 0)
    return () => { clearTimeout(t); c.abort() }
  }, [q, open, user?.city])
  if (!user) return null
  const run = async (key: string, f: () => Promise<unknown>, done: string) => {
    setBusy(key); setNote('')
    try { await f(); setUser(await api<User>('/api/me')); say(done); setQ(''); close() } catch (e) { setNote((e as Error).message) }
    setBusy('')
  }
  const use = (a: Address) => run(a.id, () => api(`/api/me/addresses/${a.id}/default`, 'POST'), `Delivering to ${a.label}`)
  const pick = (p: Area) => {
    const have = user.addresses.find((a) => a.city === p.city && a.area === p.area)
    return have ? use(have) : run(p.city + p.area, () => api('/api/me/addresses', 'POST', { label: p.area, line1: 'Exact address not added', area: p.area, city: p.city, is_default: true }), `Delivering to ${p.area}, ${p.city}`)
  }
  const locate = () => {
    setNote('')
    if (!navigator.geolocation) { setNote('This browser can’t share a position. Search for your area below instead.'); return }
    setBusy('gps')
    navigator.geolocation.getCurrentPosition(async ({ coords: { latitude, longitude } }) => {
      try {
        const at = await api<Spot>('/api/locate', 'POST', { latitude, longitude })
        if (!at.served) { setNote(`You’re about ${Math.round(at.distance_km)} km from ${at.city}, the nearest city we have restaurants in. You can still pick an area there.`); setBusy(''); return }
        const old = user.addresses.find((a) => a.label === 'Current location'), body = { label: 'Current location', line1: 'Shared position', area: at.area, city: at.city, latitude, longitude, is_default: true }
        await run('gps', () => (old ? api(`/api/me/addresses/${old.id}`, 'PUT', body) : api('/api/me/addresses', 'POST', body)), `Delivering to ${at.area || at.city}`)
      } catch (e) { setNote((e as Error).message); setBusy('') }
    }, (e) => { setNote(WHY[e.code] ?? WHY[2]!); setBusy('') }, { enableHighAccuracy: true, timeout: 12_000, maximumAge: 60_000 })
  }
  const row = 'flex min-h-12 w-full items-center gap-3 rounded-lg px-3 py-2 text-left hover:bg-plum disabled:opacity-60'
  return (
    <dialog ref={box} className="dish-dialog bg-cocoa text-ivory ring-1 ring-line" aria-label="Delivery location" onClose={close} onClick={(e) => { if (e.target === box.current) close() }}>
      {open && (
        <div className="p-5 sm:p-7">
          <div className="flex items-center justify-between"><h2 className="text-2xl font-bold">Where should we deliver?</h2><button type="button" className="control" onClick={close} aria-label="Close"><X /></button></div>
          <button type="button" className="btn btn-glass mt-4 w-full" disabled={!!busy} onClick={locate}>{busy === 'gps' ? <LoaderCircle className="size-5 animate-spin" /> : <LocateFixed className="size-5 text-gold" />}Use my current location</button>
          <p className="mt-2 text-base text-oat">Optional. Your browser asks first, and the position is saved only as your own address.</p>
          {note && <p role="alert" className="mt-3 rounded-lg bg-ocean px-4 py-3 font-semibold ring-1 ring-line">{note}</p>}
          <label className="relative mt-5 block"><span className="sr-only">Search for a city or area</span><Search className="pointer-events-none absolute left-3.5 top-3.5 size-5 text-muted" /><input className="field pl-11!" type="search" placeholder="Search a city or area, such as Madhapur" value={q} onChange={(e) => setQ(e.target.value)} maxLength={60} autoComplete="off" /></label>
          <ul className="mt-2 grid max-h-56 gap-x-2 overflow-y-auto sm:grid-cols-2" aria-label="Areas">
            {found.map((p) => <li key={p.city + p.area}><button type="button" className={row} disabled={!!busy} onClick={() => void pick(p)}><MapPin className="size-4 shrink-0 text-gold" /><span><span className="block font-semibold leading-tight">{p.area}</span><span className="text-base text-oat">{p.city}</span></span></button></li>)}
            {!found.length && q.trim() && <li className="px-3 py-3 text-oat sm:col-span-2">We don’t have that area. Add the full address on your profile, and we’ll measure from the city centre.</li>}
          </ul>
          <h3 className="mt-5 text-lg font-bold">Saved addresses</h3>
          <ul className="mt-1">
            {user.addresses.map((a) => <li key={a.id}><button type="button" className={row} disabled={!!busy || a.is_default} aria-current={a.is_default || undefined} onClick={() => void use(a)}><Building2 className={`size-4 shrink-0 ${a.is_default ? 'text-gold' : 'text-muted'}`} /><span className="min-w-0"><span className="block font-semibold leading-tight">{a.label}{a.is_default && <span className="font-normal text-gold"> (delivering here)</span>}</span><span className="block truncate text-base text-oat">{placeLine(a)}</span></span></button></li>)}
          </ul>
          <Link to="/profile#addresses" onClick={close} className="mt-3 inline-flex min-h-10 items-center font-semibold text-gold underline underline-offset-4">Add, edit or delete addresses</Link>
        </div>
      )}
    </dialog>
  )
}
