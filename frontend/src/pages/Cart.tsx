import { Trash2 } from 'lucide-react'
import { Link } from 'react-router-dom'
import { Sums } from '../components/ConfirmOrder'
import { DishRow } from '../components/DishCard'
import { DishPhoto } from '../components/DishPhoto'
import { DietMark, Spice, Stepper } from '../components/ui'
import { currentAddress, placeLine } from '../components/LocationDialog'
import { api } from '../lib/api'
import { codesOf, lineKey } from '../lib/cart'
import { rupees, useLoad, useTitle } from '../lib/format'
import { useReview } from '../lib/review'
import { useStore } from '../lib/store'
import type { Dish, Related } from '../lib/types'

export default function CartPage() {
  useTitle('Cart')
  const { cart, changeItem, clearCart, say, user } = useStore(), show = useReview((s) => s.show), empty = !cart?.items.length, first = cart?.items[0]?.dish_id
  const ideas = useLoad(() => (empty ? api<{ dish: Dish }[]>('/api/recommendations').then((x) => x.map((y) => y.dish)) : api<Related>(`/api/dishes/${first}/related`).then((x) => x.goes_with)), [empty, first])
  if (empty) return (
    <div className="mx-auto w-full max-w-7xl px-4 pb-20 pt-4 sm:px-8">
      <h1 className="text-3xl sm:text-5xl">Your cart is empty</h1><p className="mt-3 text-lg">Browse the menu, or tell Genie what you feel like.</p>
      <div className="mt-5 flex flex-wrap gap-3"><Link to="/menu" className="btn btn-gold">Browse the menu</Link><Link to="/genie" className="btn btn-glass">Ask Genie</Link></div>
      {!!ideas.data?.length && <section className="mt-12"><h2 className="mb-4 text-2xl">You might like</h2><DishRow dishes={ideas.data} /></section>}
    </div>
  )
  const here = new Set(cart.items.map((i) => i.dish_id)), more = ideas.data?.filter((d) => !here.has(d.dish_id)) ?? []
  return (
    <div className="mx-auto w-full max-w-7xl px-4 pb-20 pt-4 sm:px-8">
      <div className="grid gap-10 lg:grid-cols-[1fr_24rem]">
        <section>
          <h1 className="text-3xl sm:text-5xl">Your cart</h1>
          <p className="mt-2 text-lg">From <Link to={`/restaurants/${cart.restaurant_id}`} className="font-bold text-gold underline underline-offset-4">{cart.restaurant_name}</Link>, about {cart.eta_minutes} minutes away</p>
          <ul className="mt-6 divide-y divide-line border-y border-line">
            {cart.items.map((i) => (
              <li key={lineKey(i)} className="grid grid-cols-[5rem_1fr_auto] items-start gap-x-4 gap-y-3 py-5 sm:grid-cols-[7.5rem_1fr_auto_auto] sm:items-center">
                <DishPhoto photos={i.photos} name={i.name} category={i.category} className="h-18 w-full rounded-lg sm:h-24" />
                <div className="min-w-0"><h2 className="flex items-start gap-2 text-xl leading-tight"><span className="mt-1"><DietMark type={i.diet_type} /></span>{i.name}<Spice level={i.spice_level} /></h2>{!!i.options?.length && <p className="text-oat">{i.options.map((o) => o.name).join(', ')}</p>}<p className="text-oat">{rupees(i.unit_price)} each</p>{!i.is_available && <p className="font-bold text-coral">Sold out. Remove it to continue.</p>}</div>
                <div className="max-sm:col-start-2 max-sm:row-start-2"><Stepper value={i.quantity} label={i.name} onChange={(n) => void changeItem(i.dish_id, n, 'set', false, codesOf(i))} /></div>
                <div className="text-right max-sm:col-start-3 max-sm:row-start-1"><p className="text-xl font-bold tabular-nums">{rupees(i.line_total)}</p><button type="button" className="mt-1 min-h-9 text-base text-oat underline underline-offset-4 hover:text-coral" onClick={() => void changeItem(i.dish_id, 0, 'set', false, codesOf(i))} aria-label={`Remove ${i.name} from the cart`}>Remove</button></div>
              </li>
            ))}
          </ul>
          <button type="button" className="mt-3 inline-flex min-h-11 items-center gap-2 font-semibold hover:text-coral" onClick={() => clearCart().then(() => say('Cart emptied'), (e: Error) => say(e.message, true))}><Trash2 className="size-4" />Empty the cart</button>
        </section>
        <aside className="h-fit rounded-xl bg-plum p-6 ring-1 ring-line lg:sticky lg:top-6">
          {user && currentAddress(user) && <p className="mb-4 border-b border-line pb-4"><span className="block text-oat">Delivering to {currentAddress(user)!.label}</span>{placeLine(currentAddress(user)!)}. <Link to="/profile#addresses" className="font-semibold text-gold underline underline-offset-4">Change</Link></p>}
          <Sums t={cart.totals} label="Total" />
          {cart.over_budget && <p className="mt-4 rounded-lg bg-coral/16 px-4 py-3 font-semibold">{rupees(cart.totals.total - (cart.limits_applied.budget ?? 0))} over your {rupees(cart.limits_applied.budget ?? 0)} budget. You’ll be asked to approve that.</p>}
          <button type="button" className="btn btn-gold mt-6 w-full" onClick={() => void show()}>Check out</button><p className="mt-3 text-center text-base text-oat">You’ll see the final bill before anything is ordered.</p>
        </aside>
      </div>
      {more.length > 0 && <section className="mt-14"><h2 className="mb-4 text-2xl">Goes well with your order</h2><DishRow dishes={more} /></section>}
    </div>
  )
}
