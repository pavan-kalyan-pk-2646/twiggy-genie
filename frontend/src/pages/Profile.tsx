import { Copy, LogOut, Pencil, Trash2 } from 'lucide-react'
import { useEffect, useState, type FormEvent } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { AddressForm, type AddressBody } from '../components/AddressForm'
import { placeLine } from '../components/LocationDialog'
import { api } from '../lib/api'
import { allergenName, CITIES, DIET_LABEL, rupees, useTitle } from '../lib/format'
import { useStore } from '../lib/store'
import type { User } from '../lib/types'

export default function Profile() {
  useTitle('Profile')
  const { user, setUser, signOut, say } = useStore()
  const nav = useNavigate()
  const { hash } = useLocation()
  const [adding, setAdding] = useState(false), [editing, setEditing] = useState('')
  const [token, setToken] = useState<{ token: string; expires_at: string } | null>(null)
  useEffect(() => { if (hash) document.querySelector(hash)?.scrollIntoView() }, [hash])
  if (!user) return null
  const run = async (f: () => Promise<unknown>, done: string) => { try { await f(); say(done); return true } catch (e) { say((e as Error).message, true); return false } }
  const refresh = async () => setUser(await api<User>('/api/me'))
  const saveMe = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault()
    const f = Object.fromEntries(new FormData(e.currentTarget)) as Record<string, string>
    void run(async () => { setUser(await api<User>('/api/me', 'PATCH', { full_name: f.full_name, phone: f.phone || null, city: f.city })) }, 'Profile saved')
  }
  const addAddress = async (b: AddressBody) => { if (await run(async () => { await api('/api/me/addresses', 'POST', b); await refresh() }, 'Address added')) setAdding(false) }
  const editAddress = async (id: string, b: AddressBody) => { if (await run(async () => setUser(await api<User>(`/api/me/addresses/${id}`, 'PUT', b)), 'Address updated')) setEditing('') }
  const mcp = `${import.meta.env.VITE_API_URL || location.origin}/mcp`
  const cities = CITIES.includes(user.city) ? CITIES : [user.city, ...CITIES]
  return (
    <div className="mt-2 flex flex-1 flex-col">
      <div className="mx-auto flex w-full max-w-5xl flex-wrap items-end gap-5 px-4 pb-10 pt-4 sm:px-8">
        <div className="mr-auto"><h1 className="text-5xl sm:text-6xl">{user.full_name || 'Your profile'}</h1><p className="mt-2 break-all text-lg">{user.email}</p></div>
        <button type="button" className="btn btn-glass" onClick={() => void signOut().then(() => nav('/'))}><LogOut className="size-4" />Sign out</button>
      </div>
      <div className="paper flex-1 rounded-t-[2.5rem]">
        <div className="mx-auto max-w-5xl divide-y divide-ink/20 px-4 pb-24 pt-4 sm:px-8 [&>section]:grid [&>section]:gap-x-10 [&>section]:gap-y-5 [&>section]:py-10 lg:[&>section]:grid-cols-[16rem_1fr]">
          <section><h2 className="text-3xl">Food rules</h2>
            <div className="text-lg"><p>{DIET_LABEL[user.diet]}{user.allergens.length ? `, avoiding ${user.allergens.map((a) => allergenName(a).toLowerCase()).join(', ')}` : ', no allergies set'}.</p><p>{user.default_budget ? `Usual budget ${rupees(user.default_budget)} an order.` : 'No usual budget.'}</p><Link to="/preferences" className="btn btn-ink mt-4">Change food rules</Link></div></section>
          <section><h2 className="text-3xl">About you</h2>
            <form key={user.city} onSubmit={saveMe} className="grid gap-4 sm:grid-cols-2">
              <label className="font-semibold">Name<input className="field mt-1.5" name="full_name" defaultValue={user.full_name} required maxLength={120} autoComplete="name" /></label>
              <label className="font-semibold">Phone<input className="field mt-1.5" name="phone" type="tel" defaultValue={user.phone ?? ''} autoComplete="tel" /></label>
              <label className="font-semibold">City<select className="field mt-1.5" name="city" defaultValue={user.city}>{cities.map((c) => <option key={c}>{c}</option>)}</select></label>
              <div className="self-end"><button className="btn btn-ink">Save profile</button></div>
            </form></section>
          <section id="addresses" className="scroll-mt-4"><h2 className="text-3xl">Addresses</h2>
            <div>
              <ul className="divide-y divide-ink/15 border-y border-ink/15">
                {user.addresses.map((a) => (editing === a.id ? <li key={a.id}><AddressForm a={a} city={user.city} cities={cities} save={(b) => editAddress(a.id, b)} cancel={() => setEditing('')} /></li> : (
                  <li key={a.id} className="flex flex-wrap items-center gap-2 py-4">
                    <div className="mr-auto min-w-56 flex-1"><p className="text-lg font-bold">{a.label}{a.is_default && <span className="font-normal text-gold"> (delivering here)</span>}</p><p>{placeLine(a)}{a.pincode && `, ${a.pincode}`}</p></div>
                    {!a.is_default && <button type="button" className="btn btn-line btn-sm" onClick={() => void run(async () => setUser(await api<User>(`/api/me/addresses/${a.id}/default`, 'POST')), `Delivering to ${a.label}`)}>Deliver here</button>}
                    <button type="button" className="grid size-11 place-items-center rounded-lg hover:bg-paper" aria-label={`Edit ${a.label}`} onClick={() => { setAdding(false); setEditing(a.id) }}><Pencil className="size-5" /></button>
                    {!a.is_default && <button type="button" className="grid size-11 place-items-center rounded-lg hover:bg-paper" aria-label={`Delete ${a.label}`} onClick={() => void run(async () => { await api(`/api/me/addresses/${a.id}`, 'DELETE'); await refresh() }, 'Address deleted')}><Trash2 className="size-5" /></button>}
                  </li>
                )))}
              </ul>
              {adding ? <AddressForm city={user.city} cities={cities} save={addAddress} cancel={() => setAdding(false)} />
                : <button type="button" className="btn btn-line mt-5" onClick={() => { setEditing(''); setAdding(true) }}>Add an address</button>}
            </div></section>
          <section><h2 className="text-3xl">Evaluation</h2><div className="text-lg"><p>How Genie does on test conversations, and which rules held.</p><Link to="/evaluation" className="btn btn-line mt-4">Open the dashboard</Link></div></section>
          <section><h2 className="text-3xl">Order from another assistant</h2>
            <div className="min-w-0 text-lg"><p>Connect an MCP client such as Claude or Cursor with this address and a personal token. The token can place orders as you, so treat it like a password.</p>
              <p className="mt-3 break-all rounded-lg bg-ink/8 px-3 py-2 font-semibold">{mcp}</p>
              {token ? (
                <div className="mt-4 rounded-2xl bg-midnight p-5 text-ivory"><p className="break-all">{token.token}</p><p className="mt-3">Shown once. Works until {new Date(token.expires_at).toLocaleDateString('en-IN', { dateStyle: 'long' })}.</p>
                  <button type="button" className="btn btn-gold btn-sm mt-3" onClick={() => void run(() => navigator.clipboard.writeText(token.token), 'Token copied')}><Copy className="size-4" />Copy token</button></div>
              ) : <button type="button" className="btn btn-line mt-4" onClick={() => void run(async () => setToken(await api('/api/auth/mcp-token', 'POST')), 'Token created')}>Create a token</button>}
            </div></section>
        </div>
      </div>
    </div>
  )
}
