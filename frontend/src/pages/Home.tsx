import { ArrowRight, ChevronRight, MapPin, Sparkles, Mic, MicOff } from 'lucide-react'
import { useCallback, useState, type FormEvent, type ReactNode } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { DishRow } from '../components/DishCard'
import { DishPhoto } from '../components/DishPhoto'
import { RestaurantGrid } from '../components/food'
import { currentAddress, LocationDialog, placeLine } from '../components/LocationDialog'
import { Reorder } from '../components/Reorder'
import { SearchBox } from '../components/SearchBox'
import { Banner, LoadError } from '../components/ui'
import { api } from '../lib/api'
import { useFavourites } from '../lib/favourites'
import { allergenName, DIET_LABEL, rupees, STATUS, useLoad, useTitle } from '../lib/format'
import { sectionDish } from '../lib/sections'
import { useStore } from '../lib/store'
import { useVoice } from '../lib/voice'
import type { HomeData } from '../lib/types'

/** Time of day comes from the device clock; there is no weather or other guessed context. Every idea finds food in all six cities of the official dataset. */
function moment(h: number): [string, string[]] {
  if (h >= 5 && h < 11) return ['Good morning', ['A quick breakfast under ₹300', 'Something quick under ₹300']]
  if (h >= 11 && h < 16) return ['Good afternoon', ['A quick vegetarian lunch', 'Suggest a meal for two under ₹700']]
  if (h >= 16 && h < 19) return ['Good evening', ['Something spicy under ₹300', 'Suggest a meal for two under ₹700']]
  return ['Good evening', ['A vegetarian dinner under ₹350', 'Suggest a meal for two under ₹700']]
}

const Block = ({ title, to, link, children }: { title: string; to?: string; link?: string; children: ReactNode }) => (
  <section className="mt-12"><div className="mb-4 flex items-end justify-between gap-4"><h2 className="text-2xl sm:text-3xl">{title}</h2>{to && <Link to={to} className="inline-flex min-h-10 shrink-0 items-center gap-1 font-semibold text-gold hover:underline">{link}<ArrowRight className="size-4" /></Link>}</div>{children}</section>
)
const Waiting = () => <div className="flex gap-4 overflow-hidden">{Array.from({ length: 5 }, (_, i) => <div key={i} className="skeleton h-72 w-60 shrink-0" />)}</div>

export default function Home() {
  useTitle('Discover')
  const { user, cart, isNew } = useStore(), [placing, setPlacing] = useState(false), closePlace = useCallback(() => setPlacing(false), []), nav = useNavigate(), [wish, setWish] = useState(''), [hello, ideas] = moment(new Date().getHours()), fav = useFavourites()
  const res = useLoad(() => api<HomeData>('/api/home'), [user?.city, user && placeLine(currentAddress(user)), user?.diet, user?.allergens.join()]), h = res.data
  const voice = useVoice(({ text, final, sure }) => { setWish(text); if (final && sure) nav('/genie', { state: { ask: text } }) })
  if (!user) return null
  const name = user.full_name.split(' ')[0], spot = currentAddress(user)
  const ask = (t: string) => t.trim() && nav('/genie', { state: { ask: t.trim() } })
  const limits = [DIET_LABEL[user.diet], ...user.allergens.map((a) => `no ${allergenName(a).toLowerCase()}`), user.default_budget ? `up to ${rupees(user.default_budget)}` : ''].filter(Boolean)
  return (
    <div className="mx-auto w-full max-w-7xl px-4 pb-20 sm:px-8">
      <section className="mt-3 grid items-center gap-x-14 gap-y-7 lg:grid-cols-[1.15fr_1fr]">
        <div><h1 className="text-3xl sm:text-[2.6rem]">{isNew ? 'Welcome to Twiggy Genie!' : `${hello}${name ? `, ${name}` : ''}!`}</h1>
          <p className="mt-1.5 text-xl text-oat">{isNew ? 'Your next favourite meal is waiting.' : 'What are you craving today?'}</p>
          <button type="button" onClick={() => setPlacing(true)} aria-haspopup="dialog" className="mt-4 flex max-w-full items-center gap-2 rounded-lg text-left font-semibold hover:text-gold"><MapPin className="size-5 shrink-0 text-gold" /><span className="truncate">{spot ? placeLine(spot) : user.city}</span><span className="shrink-0 text-gold underline underline-offset-4">Change</span></button>
          {spot?.precision === 'city' && <p className="text-base text-oat">Distances are from the city centre until you choose an area.</p>}
          <SearchBox className="mt-4" onSearch={(q) => nav(q ? `/menu?q=${encodeURIComponent(q)}` : '/menu')} />
          <p className="mt-3 text-oat">Showing food for: {limits.join(', ')}. <Link to="/preferences" className="font-semibold text-gold underline underline-offset-4">Change</Link></p></div>
        <div className="overflow-hidden rounded-xl bg-plum ring-1 ring-line"><Banner eager sizes="(min-width: 1024px) 560px, 100vw" />
        <form className="p-5" onSubmit={(e: FormEvent) => { e.preventDefault(); ask(wish) }}>
          <label htmlFor="wish" className="flex items-center gap-2 text-lg font-bold"><Sparkles className="size-5 text-gold" />Or let Genie put it together</label>
          <div className="mt-3 flex gap-2"><input id="wish" className="field" placeholder="Something spicy under ₹300" value={wish} onChange={(e) => setWish(e.target.value)} maxLength={500} /><button type="button" onClick={voice.toggle} aria-pressed={voice.on} aria-label={voice.on ? 'Stop listening' : 'Speak instead of typing'} className={`btn shrink-0 px-3.5! ${voice.on ? 'bg-coral text-midnight' : 'btn-glass'}`}>{voice.on ? <MicOff className="size-5" /> : <Mic className="size-5" />}</button><button className="btn btn-gold shrink-0">Ask</button></div>
          {(voice.on || voice.error) && <p role="status" className={`mt-2 ${voice.error ? 'text-coral' : 'text-gold'}`}>{voice.on ? 'Listening. Say what you’d like.' : voice.error}</p>}
          <div className="mt-3 flex flex-wrap gap-2">{ideas.map((i) => <button key={i} type="button" className="chip h-auto! whitespace-normal! text-left" onClick={() => ask(i)}>{i}</button>)}</div>
        </form></div>
      </section>

      {(!!h?.active_orders.length || !!cart?.item_count) && (
        <div className="mt-7 grid grid-cols-1 gap-4 md:grid-cols-2">
          {h?.active_orders.slice(0, 1).map((o) => (
            <Link key={o.order_id} to={`/orders/${o.order_id}/track`} className="flex min-w-0 items-center gap-5 rounded-xl bg-plum p-4 ring-1 ring-violet hover:bg-ocean"><div className="min-w-0 flex-1"><p className="text-xl font-bold">{STATUS[o.status]}</p><p className="truncate">{o.restaurant_name}, about {o.minutes_remaining} min left (simulated)</p><div className="mt-2.5 h-1.5 overflow-hidden rounded-full bg-midnight/60"><div className="h-full rounded-full bg-sky" style={{ width: `${Math.max(4, o.progress * 100)}%` }} /></div></div><ChevronRight className="size-6 shrink-0" /></Link>
          ))}
          {!!cart?.item_count && <Link to="/cart" className="flex min-w-0 items-center gap-5 rounded-xl bg-plum p-4 ring-1 ring-gold hover:bg-ocean"><div className="min-w-0 flex-1"><p className="text-xl font-bold">Your cart, {rupees(cart.totals.total)}</p><p className="truncate font-semibold">{cart.items.map((i) => `${i.quantity} × ${i.name}`).join(', ')}</p></div><ChevronRight className="size-6 shrink-0" /></Link>}
        </div>
      )}

      {res.error && <LoadError message={res.error} retry={res.reload} />}
      {!res.error && <Block title="Browse the menu" to="/menu" link="Everything">
        <ul className="scrollbar-none -mx-4 flex gap-5 overflow-x-auto px-4 pb-2 sm:mx-0 sm:flex-wrap sm:gap-7 sm:px-0">
          {h?.sections.map((s) => <li key={s.key} className="w-24 shrink-0 text-center sm:w-28"><Link to={`/menu?section=${s.key}`} className="group block"><DishPhoto name={sectionDish(s.key, user.diet) ?? s.name} className="size-24 rounded-full ring-2 ring-line group-hover:ring-gold sm:size-28" /><span className="mt-2 block font-semibold leading-tight group-hover:text-gold">{s.name}</span><span className="text-base text-oat">{s.dishes} {s.dishes === 1 ? 'dish' : 'dishes'}</span></Link></li>)}
          {!h && Array.from({ length: 7 }, (_, i) => <li key={i} className="shrink-0"><div className="skeleton size-28 rounded-full" /><div className="mt-2 h-12" /></li>)}
        </ul>
      </Block>}
      {!!h?.places.length && <Block title="Popular restaurants" to="/restaurants?sort=rating" link="All restaurants"><RestaurantGrid places={h.places} /></Block>}
      {!res.error && <Block title="Recommended for you">{!h ? <Waiting /> : h.picks.length ? <DishRow dishes={h.picks.map((x) => x.dish)} notes={Object.fromEntries(h.picks.map((x) => [x.dish.dish_id, x.reason]))} /> : <p className="text-lg">No open kitchen in {user.city} fits your rules right now.</p>}</Block>}
      {!!h?.popular.length && <Block title="Highest rated dishes" to="/menu" link="See the menu"><DishRow dishes={h.popular} /></Block>}
      {!!h?.near.length && <Block title={`Closest to ${spot?.area || user.city}`} to="/restaurants?sort=eta" link="All restaurants"><RestaurantGrid places={h.near} /></Block>}
      {!!h?.best.length && <Block title="Trending now"><DishRow dishes={h.best.map((x) => x.dish)} notes={Object.fromEntries(h.best.map((x) => [x.dish.dish_id, `${x.sold} ordered`]))} /></Block>}
      {!!h?.combos.length && <Block title="Combos and meal deals" to="/menu?section=combos" link="All combos"><DishRow dishes={h.combos} /></Block>}
      {fav.dishes.length > 0 && <Block title="Your favourites" to="/favourites" link="All favourites"><DishRow dishes={fav.dishes.slice(0, 10)} /></Block>}
      {!!h?.recent.length && <Block title="Recently viewed"><DishRow dishes={h.recent} /></Block>}
      {!!h?.past_orders.length && <Block title="Order it again" to="/orders" link="All orders"><ul className="grid gap-4 md:grid-cols-3">{h.past_orders.map((o) => <li key={o.order_id} className="flex flex-col gap-3 rounded-xl bg-plum p-4 ring-1 ring-line"><div><p className="text-lg font-bold">{o.restaurant_name}</p><p className="line-clamp-2 text-oat">{o.items.map((i) => `${i.quantity} × ${i.name}`).join(', ')}</p></div><div className="mt-auto flex flex-wrap items-center justify-between gap-2"><span className="font-bold tabular-nums text-gold">{rupees(o.totals.total)}</span><Reorder o={o} /></div></li>)}</ul></Block>}
      <LocationDialog open={placing} close={closePlace} />
    </div>
  )
}
