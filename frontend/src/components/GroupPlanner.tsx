import { Plus, Users, X } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { ALLERGENS, DIET_LABEL, rupees } from '../lib/format'
import type { GroupPlan } from '../lib/types'
import { DishPhoto } from './DishPhoto'
import { DietMark, Spice } from './ui'

type Person = { diet: string; allergen: string }
const blank: Person = { diet: '', allergen: '' }
const says = (p: Person, n: number) => {
  const no = ALLERGENS.find(([k]) => k === p.allergen)?.[1].toLowerCase()
  const bits = [p.diet, no && `allergic to ${no}`].filter(Boolean)
  return `Person ${n + 1} ${bits.length ? `is ${bits.join(' and ')}` : 'eats everything'}.`
}

/** Fills in the sentence a customer would otherwise type. Genie reads it like any other message. */
export function GroupForm({ ask, busy, close }: { ask: (t: string) => void; busy: boolean; close: () => void }) {
  const [people, setPeople] = useState<Person[]>([{ ...blank, diet: 'vegetarian' }, { ...blank, allergen: 'peanuts' }, blank])
  const [budget, setBudget] = useState('900'), [spice, setSpice] = useState('spicy')
  const edit = (i: number, p: Partial<Person>) => setPeople(people.map((x, k) => (k === i ? { ...x, ...p } : x)))
  const submit = (e: FormEvent) => {
    e.preventDefault()
    ask(`Plan a meal for ${people.length} people${budget ? ` under ₹${budget}` : ''}. ${people.map(says).join(' ')}${spice ? ` We want ${spice} food.` : ''}`)
    close()
  }
  return (
    <form onSubmit={submit} className="mb-4 rounded-2xl bg-plum p-4 ring-1 ring-gold/40" aria-label="Plan a meal for a group">
      <div className="flex items-center gap-2"><Users className="size-5 text-gold" /><h2 className="mr-auto text-xl">Who is eating?</h2><button type="button" className="control" aria-label="Close group planner" onClick={close}><X /></button></div>
      <ul className="mt-3 max-h-60 space-y-2 overflow-y-auto pr-1">
        {people.map((p, i) => (
          <li key={i} className="grid grid-cols-[1fr_1fr_2.75rem] items-center gap-2">
            <select className="field" aria-label={`Diet of person ${i + 1}`} value={p.diet} onChange={(e) => edit(i, { diet: e.target.value })}><option value="">Eats everything</option><option value="vegetarian">Vegetarian</option><option value="jain">Jain</option><option value="eggetarian">Eggetarian</option></select>
            <select className="field" aria-label={`Allergy of person ${i + 1}`} value={p.allergen} onChange={(e) => edit(i, { allergen: e.target.value })}><option value="">No allergy</option>{ALLERGENS.map(([k, t]) => <option key={k} value={k}>{t}</option>)}</select>
            <button type="button" className="control" aria-label={`Remove person ${i + 1}`} disabled={people.length <= 2} onClick={() => setPeople(people.filter((_, k) => k !== i))}><X /></button>
          </li>
        ))}
      </ul>
      <div className="mt-3 flex flex-wrap items-center gap-2">
        <button type="button" className="chip" disabled={people.length >= 12} onClick={() => setPeople([...people, blank])}><Plus className="size-4" />Person</button>
        <label className="flex items-center gap-2 font-semibold">₹<span className="sr-only">Total budget in rupees</span><input className="field w-24!" inputMode="numeric" pattern="[1-9][0-9]{1,5}" title="Whole rupees" placeholder="Budget" value={budget} onChange={(e) => setBudget(e.target.value)} /></label>
        <select className="field w-auto!" aria-label="Spice level" value={spice} onChange={(e) => setSpice(e.target.value)}><option value="">Any spice</option><option value="mild">Mild</option><option value="spicy">Spicy</option></select>
        <button className="btn btn-gold ml-auto" disabled={busy}>Plan it</button>
      </div>
    </form>
  )
}

/** The combination Genie worked out, who gets what, and why. Nothing is in the cart until the button is pressed. */
export function PlanCard({ p, ask, busy, active }: { p: GroupPlan; ask: (t: string) => void; busy: boolean; active: boolean }) {
  return (
    <section className="mt-3 rounded-2xl bg-midnight p-4 ring-1 ring-gold/50" aria-label={`Meal plan from ${p.restaurant_name}`}>
      <h3 className="text-xl">{p.restaurant_name}</h3><p className="text-oat">{p.people.length ? `${p.people.length} people, about` : `${p.items.length} dishes together, about`} {p.eta_minutes} min</p>
      <ul className="mt-3 divide-y divide-line border-y border-line">
        {!p.people.length && p.items.map((x) => <li key={x.dish_id} className="flex items-center gap-3 py-3"><DishPhoto name={x.name} className="h-14 w-18 rounded-lg" /><p className="flex min-w-0 flex-1 items-center gap-1.5 font-bold leading-snug"><DietMark type={x.diet_type ?? null} />{x.quantity} × {x.name}</p><p className="font-bold tabular-nums">{rupees(x.price * x.quantity)}</p></li>)}
        {p.people.map((x) => (
          <li key={x.label} className="grid grid-cols-[4.5rem_1fr_auto] items-start gap-3 py-3">
            <DishPhoto name={x.dish} className="h-14 w-full rounded-lg" />
            <div className="min-w-0"><p className="text-oat">{x.label}, {x.stated ? [x.diet === 'nonveg' ? '' : DIET_LABEL[x.diet]!.toLowerCase(), ...x.allergens.map((a) => `no ${a.replace('_', ' ')}`)].filter(Boolean).join(', ') || 'eats everything' : 'no limits mentioned'}</p>
              <p className="flex items-center gap-1.5 font-bold leading-snug"><DietMark type={x.diet_type} />{x.dish}<Spice level={x.spice_level} /></p><p className="leading-snug text-oat">{x.why}</p></div>
            <p className="font-bold tabular-nums">{rupees(x.price)}</p>
          </li>
        ))}
      </ul>
      <p className="mt-3 flex items-baseline justify-between"><span>Total with fees and tax</span><span className="font-display text-2xl">{rupees(p.totals.total)}</span></p>
      {p.left !== null && <p className="text-right text-gold">{rupees(p.left)} left of {rupees(p.budget!)}</p>}
      {active && <div className="mt-3 flex flex-wrap gap-2"><button type="button" className="btn btn-gold flex-1" disabled={busy} onClick={() => ask('Add it to my cart')}>Add all to my cart</button><button type="button" className="btn btn-glass" disabled={busy} onClick={() => ask('Show me another combination')}>Another</button></div>}
    </section>
  )
}
