import { X } from 'lucide-react'
import { useEffect, useRef } from 'react'
import { Link } from 'react-router-dom'
import { allergenName, DIET_LABEL, rupees } from '../lib/format'
import { codesOf, lineKey } from '../lib/cart'
import { useReview } from '../lib/review'
import { useStore } from '../lib/store'
import { TotalsList } from './Bill'
import { Stepper } from './ui'

/** The cart at a glance: kitchen, dishes, quantities, every fee and the rules being applied. */
export function CartPanel({ close }: { close?: () => void }) {
  const { cart, changeItem, lastOrder } = useStore()
  const c = cart?.limits_applied, show = useReview((s) => s.show)
  return (
    <section className="flex h-full min-h-0 flex-col bg-ivory text-ink paper" aria-label="Your cart">
      <div className="flex items-center justify-between px-5 pb-2 pt-5"><h2 className="text-2xl">Your cart</h2>{close && <button type="button" onClick={close} className="grid size-11 place-items-center rounded-lg hover:bg-violet/10" aria-label="Close cart"><X className="size-5" /></button>}</div>
      {!cart?.items.length ? <p className="px-5 text-lg">{lastOrder ? <>Empty, because order <Link to={`/orders/${lastOrder.order_id}/track`} className="font-bold text-gold underline underline-offset-4">{lastOrder.code}</Link> was placed. New dishes will appear here.</> : 'Empty for now. Dishes appear here the moment Genie adds them.'}</p> : (
        <>
          <p className="px-5 font-semibold">{cart.restaurant_name}, {cart.eta_minutes} min</p>
          <ul className="scrollbar-none min-h-0 flex-1 overflow-y-auto px-5">
              {cart.items.map((i) => (
                <li key={lineKey(i)} className="border-b border-ink/15 py-3">
                  <p className="flex justify-between gap-3 font-bold leading-snug"><span>{i.name}{!!i.options?.length && <span className="block text-base font-normal opacity-80">{i.options.map((o) => o.name).join(', ')}</span>}</span><span className="tabular-nums">{rupees(i.line_total)}</span></p>
                  <div className="mt-2"><Stepper value={i.quantity} label={i.name} onChange={(n) => void changeItem(i.dish_id, n, 'set', false, codesOf(i))} /></div>
                </li>
              ))}
          </ul>
          <div className="px-5 py-4"><TotalsList t={cart.totals} />
            {cart.over_budget && <p className="mt-2 font-semibold text-chilli">Over your {rupees(c?.budget ?? 0)} budget</p>}
            <button type="button" className="btn btn-gold mt-4 w-full" onClick={() => { close?.(); void show() }}>Check out</button><Link to="/cart" className="mt-1 grid min-h-11 place-items-center font-bold text-violet hover:underline">Open the full cart</Link></div>
        </>
      )}
      {c && <p className={`border-t border-ink/15 px-5 py-3.5 leading-snug ${cart?.items.length ? '' : 'mt-auto'}`}>Rules in force: {[DIET_LABEL[c.diet], ...c.allergens.map((a) => `no ${allergenName(a).toLowerCase()}`), c.budget ? `up to ${rupees(c.budget)}` : ''].filter(Boolean).join(', ')}. <Link to="/preferences" className="font-bold text-violet underline">Change</Link></p>}
    </section>
  )
}

/** The same panel, sliding in from the right. Uses the browser's own modal dialog, so focus and Escape behave. */
export function CartDrawer({ open, close }: { open: boolean; close: () => void }) {
  const box = useRef<HTMLDialogElement>(null)
  useEffect(() => { const d = box.current; if (open && d && !d.open) d.showModal?.(); if (!open && d?.open) d.close() }, [open])
  return (
    <dialog ref={box} aria-label="Cart" className="drawer" onClose={close} onClick={(e) => { if (e.target === box.current || (e.target as Element).closest('a')) close() }}>
      {open && <CartPanel close={close} />}
    </dialog>
  )
}
