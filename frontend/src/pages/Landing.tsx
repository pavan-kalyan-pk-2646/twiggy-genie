import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { FoodShowcase } from '../components/landing/FoodShowcase'
import { Footer } from '../components/landing/Footer'
import { GenieSection } from '../components/landing/GenieSection'
import { Hero } from '../components/landing/Hero'
import { HowItWorks } from '../components/landing/HowItWorks'
import { RestaurantShowcase } from '../components/landing/RestaurantShowcase'
import { useIntro } from '../intro/useIntro'
import { useTitle } from '../lib/format'
import { useStore } from '../lib/store'

export default function Landing() {
  useTitle('')
  const intro = useIntro(), user = useStore((s) => s.user), nav = useNavigate()
  /** Signed-out visitors make an account first, then continue to where they were going, wish included. */
  const go = (to: string, ask?: string) => (user ? nav(to, { state: ask ? { ask } : null }) : nav('/register', { state: { from: to, ask } }))
  const [city, setCity] = useState(user?.city ?? 'Hyderabad'), [find, setFind] = useState('')
  const search = (c: string, q: string) => { setCity(c); setFind(q); document.getElementById('restaurants')?.scrollIntoView() }
  const restaurant = (id: string) => go(`/restaurants/${id}`)
  return (
    <main className="bg-midnight">
      <Hero intro={intro} wish={() => go('/genie')} search={search} />
      {intro.stage === 'done' && (
        <>
          <RestaurantShowcase open={restaurant} city={city} find={find} onCity={setCity} />
          <FoodShowcase open={restaurant} city={user?.city ?? city} />
          <HowItWorks />
          <GenieSection ask={(w) => go('/genie', w)} />
          <Footer browse={(c) => go(`/restaurants?cuisine=${encodeURIComponent(c)}`)} />
        </>
      )}
    </main>
  )
}
