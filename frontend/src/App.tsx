import { lazy, Suspense, useEffect } from 'react'
import { Link, Route, Routes } from 'react-router-dom'
import { audio } from './audio/AudioController'
import { ScrollTop, Shell, Toast } from './components/Shell'
import { ArchDefs, Logo } from './components/ui'
import { page, preloadTheRest } from './lib/page'
import { useStore } from './lib/store'

const Landing = page(() => import('./pages/Landing'))
const Auth = lazy(() => import('./pages/Auth'))
const Home = page(() => import('./pages/Home'))
const Genie = page(() => import('./pages/Genie'))
const Menu = page(() => import('./pages/Menu'))
const Restaurants = page(() => import('./pages/Restaurants'))
const RestaurantPage = page(() => import('./pages/Restaurant'))
const Favourites = page(() => import('./pages/Favourites'))
const Cart = page(() => import('./pages/Cart'))
const Checkout = page(() => import('./pages/Checkout'))
const Orders = page(() => import('./pages/Orders'))
const Track = page(() => import('./pages/Track'))
const Profile = page(() => import('./pages/Profile'))
const Preferences = page(() => import('./pages/Preferences'))
const PhotoCredits = lazy(() => import('./pages/PhotoCredits'))
const Evaluation = page(() => import('./pages/Evaluation'))

/** The page this address needs, fetched before React starts and alongside the first API calls. */
const FIRST: [RegExp, { preload: () => Promise<unknown> }][] = [
  [/^\/$/, Landing], [/^\/home/, Home], [/^\/genie/, Genie], [/^\/menu/, Menu], [/^\/restaurants\/./, RestaurantPage], [/^\/restaurants/, Restaurants], [/^\/favourites/, Favourites], [/^\/cart/, Cart], [/^\/checkout/, Checkout],
  [/^\/orders\/./, Track], [/^\/orders/, Orders], [/^\/profile/, Profile], [/^\/preferences/, Preferences], [/^\/evaluation/, Evaluation],
]
export const firstPage = () => FIRST.find(([re]) => re.test(window.location.pathname))?.[1].preload()

const NotFound = () => (
  <div className="night grid min-h-dvh place-content-center gap-5 p-6 text-center">
    <Logo className="mx-auto" />
    <h1 className="text-4xl">This page isn't on the menu</h1>
    <Link className="btn btn-gold mx-auto" to="/">Go to the front page</Link>
  </div>
)

export default function App() {
  const boot = useStore((s) => s.boot)
  const signedIn = useStore((s) => !!s.user)
  useEffect(() => { void boot() }, [boot])
  useEffect(() => (signedIn ? preloadTheRest() : undefined), [signedIn])
  useEffect(() => { // a soft tick under every button, silent until sound has been unlocked
    const tick = (e: PointerEvent) => { if ((e.target as Element).closest?.('.btn, .chip')) void audio.effect('tick') }
    addEventListener('pointerdown', tick)
    return () => removeEventListener('pointerdown', tick)
  }, [])
  return (
    <>
      <ArchDefs /><ScrollTop />
      <Suspense fallback={<div className="min-h-dvh bg-abyss" role="status" aria-label="Loading" />}>
        <Routes>
          <Route path="/" element={<Landing />} />
          <Route path="/photo-credits" element={<PhotoCredits />} />
          <Route path="/login" element={<Auth key="login" kind="login" />} />
          <Route path="/register" element={<Auth key="register" kind="register" />} />
          <Route element={<Shell />}>
            <Route path="/home" element={<Home />} />
            <Route path="/genie" element={<Genie />} />
            <Route path="/menu" element={<Menu />} />
            <Route path="/favourites" element={<Favourites />} />
            <Route path="/restaurants" element={<Restaurants />} />
            <Route path="/restaurants/:id" element={<RestaurantPage />} />
            <Route path="/cart" element={<Cart />} />
            <Route path="/checkout" element={<Checkout />} />
            <Route path="/orders" element={<Orders />} />
            <Route path="/orders/:id/track" element={<Track />} />
            <Route path="/profile" element={<Profile />} />
            <Route path="/evaluation" element={<Evaluation />} />
            <Route path="/preferences" element={<Preferences />} />
          </Route>
          <Route path="*" element={<NotFound />} />
        </Routes>
      </Suspense>
      <Toast />
    </>
  )
}
