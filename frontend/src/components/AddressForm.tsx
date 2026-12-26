import { useEffect, useState, type FormEvent } from 'react'
import { api } from '../lib/api'
import type { Address } from '../lib/types'

export type AddressBody = { label: string; line1: string; area: string; city: string; pincode: string | null; is_default: boolean }

/** Adds an address, or edits one when `a` is given. */
export function AddressForm({ a, city, cities, save, cancel }: { a?: Address; city: string; cities: string[]; save: (b: AddressBody) => Promise<void>; cancel: () => void }) {
  const [town, setTown] = useState(a?.city ?? city), [areas, setAreas] = useState<string[]>([]), [busy, setBusy] = useState(false)
  useEffect(() => { let live = true; api<{ area: string }[]>(`/api/areas?city=${encodeURIComponent(town)}`).then((x) => live && setAreas(x.map((y) => y.area)), () => {}); return () => { live = false } }, [town])
  const submit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault()
    const f = Object.fromEntries(new FormData(e.currentTarget)) as Record<string, string>
    setBusy(true); await save({ label: f.label!, line1: f.line1!, area: f.area!, city: f.city!, pincode: f.pincode || null, is_default: a ? a.is_default : true }); setBusy(false)
  }
  const options = cities.includes(town) ? cities : [town, ...cities]
  return (
    <form onSubmit={(e) => void submit(e)} className="grid gap-4 py-5 sm:grid-cols-2" aria-label={a ? `Edit ${a.label}` : 'New address'}>
      <label className="font-semibold">Label<input className="field mt-1.5" name="label" defaultValue={a?.label ?? 'Home'} required maxLength={40} /></label>
      <label className="font-semibold">City<select className="field mt-1.5" name="city" value={town} onChange={(e) => setTown(e.target.value)}>{options.map((c) => <option key={c}>{c}</option>)}</select></label>
      <label className="font-semibold sm:col-span-2">Flat, building and street<input className="field mt-1.5" name="line1" defaultValue={a?.line1} required maxLength={200} autoComplete="address-line1" /></label>
      <label className="font-semibold">Area<input className="field mt-1.5" name="area" defaultValue={a?.area} list="areas" maxLength={120} autoComplete="off" /><datalist id="areas">{areas.map((x) => <option key={x} value={x} />)}</datalist></label>
      <label className="font-semibold">PIN code<input className="field mt-1.5" name="pincode" defaultValue={a?.pincode ?? ''} inputMode="numeric" pattern="\d{6}" title="Six digits" autoComplete="postal-code" /></label>
      <p className="text-oat sm:col-span-2">Distance and delivery time are measured from the area you choose. For an area we don’t know, they’re measured from the city centre.</p>
      <div className="flex gap-3 sm:col-span-2"><button className="btn btn-ink" disabled={busy}>Save address</button><button type="button" className="btn btn-line" onClick={cancel}>Never mind</button></div>
    </form>
  )
}
