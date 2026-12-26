import { BookOpen, Heart, House, MapPin, ReceiptText, ShoppingBag, Sparkles, Store, UserRound } from 'lucide-react'
import { useCallback, useEffect, useState } from 'react'
import { Link, Navigate, NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom'
import { useFavourites } from '../lib/favourites'
import { useStore } from '../lib/store'
import { CartDrawer } from './CartPanel'
import { ConfirmOrder } from './ConfirmOrder'
import { Footer } from './landing/Footer'
import { currentAddress, LocationDialog } from './LocationDialog'
import { LoadError, Logo } from './ui'

const LINKS = [['/home', 'Discover', House], ['/menu', 'Menu', BookOpen], ['/restaurants', 'Restaurants', Store], ['/genie', 'Genie', Sparkles], ['/orders', 'Orders', ReceiptText]] as const

export function Toast() {
  const toast = useStore((s) => s.toast)
  return (
    <div className="pointer-events-none fixed inset-x-4 bottom-24 z-50 flex justify-center md:bottom-8" role="status" aria-live="polite">
      {toast && (
          <p key={toast.id} className={`max-w-lg rounded-xl px-5 py-3 text-center font-semibold shadow-plate ${toast.bad ? 'bg-chilli text-ivory' : 'bg-ocean text-ivory ring-1 ring-gold'}`}>{toast.text}</p>
        )}
    </div>
  )
}

export function ScrollTop() {
  const { pathname, hash } = useLocation()
  useEffect(() => { if (!hash) window.scrollTo(0, 0) }, [pathname, hash])
  return null
}

export function Shell() {
  const { user, booted, bootError, boot, cart } = useStore()
  const at = useLocation(), nav = useNavigate(), [cartOpen, setCartOpen] = useState(false), closeCart = useCallback(() => setCartOpen(false), []), [placing, setPlacing] = useState(false), closePlace = useCallback(() => setPlacing(false), [])
  useEffect(() => { // the cart may have changed in another tab or through an MCP client
    const back = () => { if (!document.hidden && useStore.getState().user) void useStore.getState().loadCart().catch(() => {}) }
    document.addEventListener('visibilitychange', back)
    return () => document.removeEventListener('visibilitychange', back)
  }, [])
  const loadFavourites = useFavourites((s) => s.load), who = user?.id
  useEffect(() => { if (who) void loadFavourites().catch(() => {}) }, [who, loadFavourites])
  if (!booted) return <div className="night grid min-h-dvh place-items-center"><Logo className="text-2xl" /></div>
  if (bootError) return <div className="night min-h-dvh pt-24"><LoadError message={bootError} retry={boot} /></div>
  if (!user) return <Navigate to="/login" replace state={{ from: at.pathname }} />
  const genie = at.pathname === '/genie'
  const count = cart?.item_count ?? 0, spot = currentAddress(user), where = spot?.area ? `${spot.area}, ${spot.city}` : user.city
  return (
    <div className="night flex min-h-dvh flex-col">
      <a href="#main" className="sr-only z-50 rounded bg-gold px-4 py-2 font-bold text-midnight focus:not-sr-only focus:fixed focus:left-4 focus:top-4">Skip to content</a>
      <header className="relative z-30 border-b border-line bg-abyss">
        <div className="mx-auto flex h-18 w-full max-w-7xl items-center gap-2 px-4 sm:px-8 lg:gap-6">
          <Link to="/home" aria-label="Twiggy Genie home"><Logo className="whitespace-nowrap text-[0.85rem] sm:text-[0.95rem]" /></Link>
          <nav className="hidden md:flex lg:ml-4 lg:gap-1" aria-label="Main">
            {LINKS.map(([to, label]) => (
              <NavLink key={to} to={to} className={({ isActive }) => `rounded-lg px-2.5 py-2 font-semibold lg:px-4 ${isActive ? 'bg-ocean text-ivory' : 'text-oat hover:text-ivory'}`}>{label}</NavLink>
            ))}
          </nav>
          <div className="ml-auto flex min-w-0 items-center sm:gap-1.5">
            <button type="button" onClick={() => setPlacing(true)} aria-haspopup="dialog" aria-label={`Delivery location: ${where}. Change`} className="flex min-h-11 min-w-0 items-center gap-1.5 rounded-lg px-2 font-semibold text-oat hover:text-ivory lg:px-3"><MapPin className="size-5 shrink-0 text-gold lg:size-4" /><span className="hidden max-w-44 truncate lg:inline">{where}</span></button>
            <button type="button" onClick={() => setCartOpen(true)} aria-haspopup="dialog" className="relative flex min-h-11 items-center gap-2 rounded-lg px-2 font-semibold hover:bg-white/10 sm:px-3" aria-label={`Cart, ${count} item${count === 1 ? '' : 's'}`}>
              <ShoppingBag className="size-5" /><span className="hidden sm:inline">Cart</span>
              {count > 0 && <span className="grid min-w-6 place-items-center rounded-full bg-gold px-1.5 text-base font-bold leading-6 text-midnight">{count}</span>}
            </button>
            <Link to="/favourites" className="grid size-11 place-items-center rounded-lg hover:bg-white/10" aria-label="Favourites"><Heart className="size-5" /></Link>
            <Link to="/profile" className="grid size-11 place-items-center rounded-lg hover:bg-white/10" aria-label="Your profile"><UserRound className="size-5" /></Link>
          </div>
        </div>
      </header>
      <main id="main" className="flex flex-1 flex-col"><Outlet /></main>
      {!genie && <div className="pb-16 md:pb-0"><Footer inApp browse={(c) => nav(`/restaurants?cuisine=${encodeURIComponent(c)}`)} /></div>}
      <LocationDialog open={placing} close={closePlace} />
      <CartDrawer open={cartOpen} close={closeCart} />
      <ConfirmOrder />
      <nav className={`fixed inset-x-0 bottom-0 z-40 grid grid-cols-5 border-t border-line bg-abyss pb-[env(safe-area-inset-bottom)] md:hidden ${genie ? 'hidden' : ''}`} aria-label="Main">
        {LINKS.map(([to, label, Icon]) => (
          <NavLink key={to} to={to} className={({ isActive }) => `flex min-h-16 flex-col items-center justify-center gap-0.5 text-[0.8rem] font-semibold ${isActive ? 'text-gold' : 'text-oat'}`}><Icon className="size-5" />{label}</NavLink>
        ))}
      </nav>
    </div>
  )
}
