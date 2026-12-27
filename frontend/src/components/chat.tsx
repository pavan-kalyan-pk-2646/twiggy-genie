import { Check, ChevronDown, Ellipsis, TriangleAlert } from 'lucide-react'
import { Fragment, memo, useState } from 'react'
import { Link } from 'react-router-dom'
import { rupees, STATUS } from '../lib/format'
import { billState } from '../lib/bills'
import { useChat } from '../lib/chat'
import { useStore } from '../lib/store'
import type { Card, ChatMessage, Dish, Order, Preview, TraceStep } from '../lib/types'
import { useOrder } from '../lib/order'
import { useReview } from '../lib/review'
import { AllergyNote, splitWarning } from './AllergyNote'
import { DishPhoto } from './DishPhoto'
import { AddButton } from './food'
import { PlanCard } from './GroupPlanner'
import { DietMark, Spice } from './ui'

/** A model sometimes writes a table. In a chat bubble each row reads better as one line: "Dish, Restaurant, Price". */
export const untable = (text: string) => text.split('\n').filter((l, i, all) => !/^\s*\|?[\s:|-]*--[\s:|-]*$/.test(l) && !(/^\s*\|/.test(l) && /^\s*\|?[\s:|-]*--[\s:|-]*$/.test(all[i + 1] ?? '')))
  .map((l) => (/^\s*\|.*\|\s*$/.test(l) ? `• ${l.trim().slice(1, -1).split('|').map((c) => c.trim()).filter(Boolean).join(', ')}` : l)).join('\n')

/** Bold and line breaks only. Model output is never treated as HTML. */
export function Rich({ text }: { text: string }) {
  return <>{untable(text).split('\n').map((l, i) => <Fragment key={i}>{i > 0 && <br />}{l.split(/(\*\*[^*]+\*\*)/).map((p, j) => (p.startsWith('**') && p.endsWith('**') && p.length > 4 ? <strong key={j}>{p.slice(2, -2)}</strong> : p))}</Fragment>)}</>
}

function Said({ text }: { text: string }) {
  const [said, warning] = splitWarning(text)
  return <>{said && <p className="text-lg leading-relaxed"><Rich text={said} /></p>}<AllergyNote className={said ? 'mt-4' : ''}>{warning}</AllergyNote></>
}

const DOING: Record<string, [string, string]> = {
  understand_request: ['Understanding your request', 'Understood your request'], check_preferences: ['Checking your preferences', 'Checked your preferences'], compare_options: ['Comparing food options', 'Compared food options'], split_request: ['Splitting your request into dishes', 'Split your request into dishes'],
  answer_checked: ['Checking the answer against the menus', 'Checked the answer against the menus'],
  model_unavailable: ['Switching to the built-in planner', 'Answered by the built-in planner'],
  search_restaurants: ['Searching restaurants', 'Searched restaurants'], get_menu: ['Exploring menus', 'Explored the menu'], add_to_cart: ['Updating your cart', 'Updated your cart'], view_cart: ['Looking at your cart', 'Looked at your cart'],
  preview_order: ['Preparing your bill', 'Prepared your bill'], place_order: ['Placing the order', 'Placed the order'], track_order: ['Finding your order', 'Found your order'], cancel_order: ['Cancelling the order', 'Cancelled the order'],
}
/** Runs of the same step read as one line. "Show details" still lists every call. */
function inRuns(steps: TraceStep[]) {
  const out: { step: TraceStep; n: number }[] = []
  for (const s of steps) { const last = out.at(-1); if (last && last.step.name === s.name && last.step.ok && s.ok !== false) { last.step = s; last.n++ } else out.push({ step: s, n: 1 }) }
  return out
}
export function Trace({ steps, live }: { steps: TraceStep[]; live?: boolean }) {
  const [open, setOpen] = useState(false)
  if (!steps.length) return null
  return (
    <div className="mb-3 border-l-2 border-gold/70 pl-3.5">
      <ul className="space-y-1" aria-live="polite">
        {(open ? steps.map((step) => ({ step, n: 1 })) : inRuns(steps)).map(({ step: s, n }) => {
          const [now, then] = DOING[s.name] ?? [s.name, s.name], many = n > 1 ? ({ get_menu: `Explored ${n} menus`, search_restaurants: `Searched restaurants ${n} times` } as Record<string, string>)[s.name] : undefined
          return (
            <li key={s.id}>
              <p className="flex items-start gap-2">
                <span className="mt-1.5 shrink-0">{s.ok === undefined ? <Ellipsis className="size-4 text-gold" /> : s.ok ? <Check className="size-4 text-gold" /> : <TriangleAlert className="size-4 text-coral" />}</span>
                <span><span className="font-semibold">{s.ok === undefined ? now : s.ok ? (many ?? then) : `${now} was refused`}</span>{s.summary && !many && <span className="text-oat">: {s.summary}</span>}</span>
              </p>
              {open && !s.phase && <pre className="scrollbar-none my-1 ml-6 overflow-x-auto rounded-lg bg-abyss/80 p-3 font-sans text-base leading-snug">{s.name}({Object.keys(s.args).length ? JSON.stringify(s.args, null, 1) : ''}){s.ms !== undefined && `\n${s.ms} ms`}{s.error_code && `, ${s.error_code}`}</pre>}
            </li>
          )
        })}
      </ul>
      {!live && <button type="button" onClick={() => setOpen(!open)} aria-expanded={open} className="mt-1 inline-flex min-h-8 items-center gap-1 text-oat underline-offset-4 hover:underline">{open ? 'Hide details' : 'Show details'}<ChevronDown className={`size-4 ${open ? 'rotate-180' : ''}`} /></button>}
    </div>
  )
}

/** Add works on the cart directly, like everywhere else in the app: at once, as often as you like, and without using the language model. */
function DishCards({ dishes }: { dishes: Dish[] }) {
  return (
    <ul className="scrollbar-none -mx-1 mt-3 flex snap-x gap-3 overflow-x-auto px-1 pb-1">
      {dishes.map((d) => (
        <li key={d.dish_id} className="flex w-52 shrink-0 snap-start flex-col overflow-hidden rounded-2xl bg-midnight ring-1 ring-line">
          <DishPhoto photos={d.photos} name={d.name} category={d.category} description={d.description} className="h-32 w-full" />
          <div className="flex flex-1 flex-col p-3.5">
            <p className="flex items-start gap-1.5 text-lg font-bold leading-tight"><span className="mt-0.5"><DietMark type={d.diet_type} /></span>{d.name}</p>
            <p className="mt-1 leading-snug text-oat">{d.restaurant_name}, {d.eta_minutes} min</p>
            {!d.allergen_info_available && <p className="leading-snug text-gold">Allergens not published</p>}
            <div className="mt-auto flex flex-wrap items-center justify-between gap-2 pt-3"><span className="flex items-center gap-1 font-display text-xl">{rupees(d.price)}<Spice level={d.spice_level} /></span>
              <AddButton dish={d} /></div>
          </div>
        </li>
      ))}
    </ul>
  )
}

/** A bill, or what became of it. */
function BillCard({ p, ask, busy }: { p: Preview; ask: (t: string) => void; busy: boolean }) {
  const state = billState(p, useChat((s) => s.messages), useStore((s) => s.cart)), total = rupees(p.cart.totals.total), show = useReview((x) => x.show), line = 'mt-3 rounded-xl bg-midnight/70 px-4 py-2.5 text-oat'
  if (state.is === 'placed') return <p className={line}><Check className="mr-1.5 inline size-4 text-gold" />Bill for {total}, ordered as <Link to={`/orders/${state.order_id}/track`} className="font-bold text-gold underline underline-offset-4">{state.code}</Link></p>
  if (state.is === 'replaced') return <p className={line}>Bill for {total}, not ordered. A newer bill replaced it.</p>
  return (
    <section className="mt-3 rounded-xl bg-midnight p-4 ring-1 ring-gold/50" aria-label="Your bill">
      <div className="flex items-baseline justify-between gap-4"><h3 className="text-xl">{p.cart.restaurant_name}</h3><p className="text-2xl font-bold tabular-nums">{total}</p></div>
      <p className="mt-1 text-oat">{p.cart.items.map((i) => `${i.quantity} × ${i.name}`).join(', ')}</p>
      {state.is === 'changed' ? <><p className="mt-3 font-semibold">The cart changed after this bill.</p><button type="button" className="btn btn-gold mt-3 w-full" disabled={busy} onClick={() => ask('Show me the bill again')}>Get a fresh bill</button></>
        : <button type="button" className="btn btn-gold mt-3 w-full" disabled={busy} onClick={() => void show(p)}>Review and place order</button>}
    </section>
  )
}

/** Follows the order while it is under way, so an old message never shows an old status. */
function OrderCard({ first }: { first: Order }) {
  const o = useOrder(first.order_id, first).order ?? first
  return (
    <Link to={`/orders/${o.order_id}/track`} className="mt-3 block rounded-2xl bg-ocean/45 p-4 ring-1 ring-sky/50 hover:bg-ocean/60">
      <p className="font-display text-2xl">{STATUS[o.status]}</p><p>{o.code} from {o.restaurant_name}, {rupees(o.totals.total)}</p>
      <div className="mt-3 h-2 overflow-hidden rounded-full bg-midnight/60"><div className="h-full bg-sky" style={{ width: `${Math.max(4, o.progress * 100)}%` }} /></div><p className="mt-2 font-bold underline underline-offset-4">Track this order</p>
    </Link>
  )
}

function CardView({ c, ask, busy, active }: { c: Card; ask: (t: string) => void; busy: boolean; active: boolean }) {
  if (c.type === 'preview') return <BillCard p={c.data} ask={ask} busy={busy} />
  if (c.type === 'order') return <OrderCard first={c.data} />
  if (c.type === 'plan') return <PlanCard p={c.data} ask={ask} busy={busy} active={active} />
  const dishes = c.type === 'menu' ? c.data.dishes.filter((d) => d.is_available && d.safe_for_you).slice(0, 8)
    : [0, 1, 2, 3, 4, 5].flatMap((k) => c.data.restaurants.map((r) => r.matching_dishes[k]).filter((d): d is Dish => !!d)).slice(0, 8)
  return dishes.length ? <DishCards dishes={dishes} /> : null
}

export const Message = memo(function Message({ m, ask, busy, current }: { m: ChatMessage; ask: (t: string) => void; busy: boolean; current: boolean }) {
  if (m.role === 'user') return <li className="ml-auto w-fit max-w-[88%] rounded-2xl rounded-br-md bg-violet px-4 py-2.5 text-lg"><span className="sr-only">You: </span>{m.content}</li>
  // Once there is a plan or a bill, the search results that led to it are noise.
  const cards = m.cards.some((c) => c.type === 'plan') ? m.cards.filter((c) => c.type === 'plan') : m.cards.some((c) => c.type === 'preview') ? m.cards.filter((c) => c.type === 'preview' || c.type === 'order') : m.cards
  return (
    <li className="max-w-full"><span className="sr-only">Genie: </span>
      <Trace steps={m.trace} live={m.streaming} />
      {m.content ? <Said text={m.content} /> : m.streaming && !m.trace.length && <p className="text-lg text-oat">Genie is thinking</p>}
      {m.error && <p role="alert" className="mt-2 rounded-xl bg-chilli/85 px-4 py-2.5 font-semibold">{m.error}</p>}
      {!m.streaming && cards.map((c) => <CardView key={c.type} c={c} ask={ask} busy={busy} active={current} />)}
    </li>
  )
})
