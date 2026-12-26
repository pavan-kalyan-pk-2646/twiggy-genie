import { useState } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import { AllergyNote } from '../components/AllergyNote'
import { DietMark } from '../components/ui'
import { api } from '../lib/api'
import { ALLERGENS, allergenName, SPICE, unlistedWarning, useLoad, useTitle } from '../lib/format'
import { useStore } from '../lib/store'
import type { Diet, Taste, User } from '../lib/types'

const DIETS: [Diet, string, string, string][] = [
  ['veg', 'Vegetarian', 'No meat, fish or egg', 'veg'], ['jain', 'Jain', 'Vegetarian without onion, garlic or root vegetables', 'veg'],
  ['eggetarian', 'Eggetarian', 'Vegetarian, and eggs are fine', 'egg'], ['nonveg', 'I eat everything', 'Meat, fish and egg included', 'nonveg'],
]

export default function Preferences() {
  useTitle('Food preferences')
  const { user, setUser, say } = useStore()
  const nav = useNavigate()
  const st = useLocation().state as { first?: boolean; from?: string; ask?: string } | null
  const [diet, setDiet] = useState<Diet>(user!.diet)
  const [no, setNo] = useState<string[]>(user!.allergens)
  const [spice, setSpice] = useState<number | null>(user!.spice_preference)
  const [budget, setBudget] = useState(user!.default_budget?.toString() ?? '')
  const [other, setOther] = useState('')
  const [busy, setBusy] = useState(false)
  const taste = useLoad(() => api<Taste>('/api/me/taste'), []).data
  const toggle = (k: string) => setNo(no.includes(k) ? no.filter((x) => x !== k) : [...no, k])
  const save = async () => {
    setBusy(true)
    try {
      const extra = other.split(',').map((x) => x.trim()).filter(Boolean)
      const u = await api<User>('/api/me/preferences', 'PUT', { diet, allergens: [...no, ...extra], spice_preference: spice, default_budget: budget ? Number(budget) : null })
      setUser(u); setNo(u.allergens); setOther('')
      say('Preferences saved')
      if (st?.first) nav(st.from ?? '/home', { replace: true, state: st.ask ? { ask: st.ask } : null })
    } catch (e) { say((e as Error).message, true) }
    setBusy(false)
  }
  return (
    <div className="mt-2 flex flex-1 flex-col">
      <div className="mx-auto w-full max-w-4xl px-4 pb-10 pt-4 sm:px-8"><h1 className="text-5xl sm:text-6xl">What can’t you eat?</h1><p className="mt-3 max-w-[56ch] text-lg">Genie, the menus and your cart all follow these rules. Dishes that break them can’t be added.</p></div>
      <div className="paper flex-1 rounded-t-[2.5rem]">
        <form className="mx-auto max-w-4xl space-y-12 px-4 pb-28 pt-12 sm:px-8" onSubmit={(e) => { e.preventDefault(); void save() }}>
          <fieldset><legend className="font-display text-3xl">Diet</legend>
            <div className="mt-4 grid gap-3 sm:grid-cols-2">
              {DIETS.map(([k, t, d, m]) => (
                <label key={k} className={`flex cursor-pointer gap-4 rounded-2xl bg-paper p-5 has-focus-visible:outline-3 has-focus-visible:outline-violet ${diet === k ? 'ring-3 ring-violet' : 'ring-1 ring-ink/25 hover:ring-ink/60'}`}>
                  <input type="radio" name="diet" className="sr-only" checked={diet === k} onChange={() => setDiet(k)} /><span className="mt-1.5"><DietMark type={m} /></span><span><span className="block text-xl font-bold">{t}</span>{d}</span>
                </label>
              ))}
            </div>
          </fieldset>
          <fieldset><legend className="font-display text-3xl">Allergies</legend><p className="mt-1 text-lg">If a restaurant hasn’t published allergens for a dish, we block it for you.</p>
            <div className="mt-4 flex flex-wrap gap-2.5">
              {ALLERGENS.map(([k, t]) => <button key={k} type="button" className="chip" aria-pressed={no.includes(k)} onClick={() => toggle(k)}>{t}</button>)}
              {no.filter((k) => !ALLERGENS.some(([a]) => a === k)).map((k) => <button key={k} type="button" className="chip" aria-pressed="true" onClick={() => toggle(k)}>{allergenName(k)}</button>)}
            </div>
            <div role="status"><AllergyNote className="mt-5">{unlistedWarning(no)}</AllergyNote></div>
            <label className="mt-5 block max-w-md font-semibold">Anything else<input className="field mt-1.5" placeholder="Shrimps, cashew nuts" value={other} onChange={(e) => setOther(e.target.value)} /></label>
          </fieldset>
          <fieldset><legend className="font-display text-3xl">How spicy do you like it?</legend>
            <div className="mt-4 flex flex-wrap gap-2.5">{SPICE.map((t, i) => <button key={t} type="button" className="chip" aria-pressed={spice === i} onClick={() => setSpice(spice === i ? null : i)}>{t}</button>)}</div>
          </fieldset>
          <div><label className="font-display text-3xl" htmlFor="b">Usual budget for an order</label><p className="mt-1 text-lg">Fees and tax included. Leave it empty for no limit.</p>
            <div className="relative mt-4 max-w-60"><span className="absolute left-4 top-2.5 text-lg font-bold">₹</span><input id="b" className="field pl-9" inputMode="numeric" pattern="[1-9][0-9]{0,5}" title="A whole number of rupees" placeholder="500" value={budget} onChange={(e) => setBudget(e.target.value)} /></div>
          </div>
          {!!taste?.orders && (
            <section><h2 className="text-3xl">What Genie has noticed</h2><p className="mt-1 max-w-[60ch] text-lg">From your {taste.orders} {taste.orders === 1 ? 'order' : 'orders'}: you’ve had {taste.dishes.join(', ')}.{taste.cuisines.length > 0 && ` Genie leans towards ${taste.cuisines.join(' and ')} when you don’t ask for anything in particular.`} You can also tell Genie “remember I’m allergic to peanuts” in chat.</p></section>
          )}
          <button className="btn btn-ink px-10 text-lg" disabled={busy}>Save preferences</button>
        </form>
      </div>
    </div>
  )
}
