import { useState } from 'react'
import { Link } from 'react-router-dom'
import { DishGrid } from '../components/DishCard'
import { RestaurantGrid } from '../components/food'
import { LoadError } from '../components/ui'
import { useFavourites } from '../lib/favourites'
import { useTitle } from '../lib/format'

export default function Favourites() {
  useTitle('Favourites')
  const { dishes, places, loaded, load } = useFavourites(), [error, setError] = useState('')
  const get = () => { setError(''); void load().catch((e: Error) => setError(e.message)) }
  return (
    <div className="mx-auto w-full max-w-7xl px-4 pb-20 pt-4 sm:px-8">
      <h1 className="text-3xl sm:text-5xl">Favourites</h1>
      <div className="mt-7">{error ? <LoadError message={error} retry={get} /> : !loaded ? <div className="skeleton h-72" /> : dishes.length || places.length ? <div className="space-y-12">{dishes.length > 0 && <section><h2 className="mb-4 text-2xl">Dishes</h2><DishGrid dishes={dishes} /></section>}{places.length > 0 && <section><h2 className="mb-3 text-2xl">Restaurants</h2><RestaurantGrid places={places} /></section>}</div> : <p className="text-lg">Nothing saved yet. Press the heart on any dish or restaurant to keep it here. <Link to="/menu" className="font-bold text-gold underline underline-offset-4">Browse the menu</Link></p>}</div>
    </div>
  )
}
