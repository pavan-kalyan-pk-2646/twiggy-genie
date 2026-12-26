import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, expect, it, vi } from 'vitest'
import { DishCard } from '../components/DishCard'
import { useFavourites } from '../lib/favourites'
import photos from '../lib/food-photos.json'
import { comboPhotos, photoOf, placeDish, small } from '../lib/photos'
import { sectionDish } from '../lib/sections'
import { useStore } from '../lib/store'
import type { Cart, Dish, User } from '../lib/types'
import Menu from '../pages/Menu'

const dish: Dish = {
  dish_id: 'DEMO-01-X', restaurant_id: 'DEMO-R01', restaurant_name: 'Burger Yard Demo Kitchen', name: 'Test Burger', description: '', category: 'Burgers', price: 189, diet_type: 'nonveg', spice_level: 1, rating: null, is_available: true, allergens: [], allergen_info_available: true, eta_minutes: 20, total_for_one: 230, safe_for_you: true, blocked_reasons: [], is_demo: true,
  options: [{ code: 'extra', name: 'Extras', type: 'many', choices: [{ code: 'extra:cheese', name: 'Cheese', price: 30, allergens: ['dairy'] }] }, { code: 'spice', name: 'Heat', type: 'one', choices: [{ code: 'spice:regular', name: 'Regular', price: 0 }, { code: 'spice:hot', name: 'Extra hot', price: 0 }] }],
}
let sent: { url: string; method?: string; body?: unknown }[]
beforeEach(() => {
  sent = []
  useStore.setState({ user: { id: 'u', city: 'Pune', diet: 'nonveg', allergens: [], addresses: [] } as unknown as User, cart: { cart_id: 'c', version: 1, items: [] } as unknown as Cart })
  useFavourites.setState({ ids: new Set(), dishes: [], loaded: true })
  vi.stubGlobal('fetch', vi.fn(async (url: string, init: RequestInit = {}) => {
    sent.push({ url, method: init.method, body: init.body && JSON.parse(init.body as string) })
    if (url.includes('/related')) return Response.json({ goes_with: [], more_like_this: [] })
    if (url.includes('/api/dishes')) return Response.json({ city: 'Pune', dishes: [dish], sections: [{ key: 'burgers', name: 'Burgers & Fast Food', dishes: 1 }] })
    if (url.includes('/cart')) return Response.json({ cart_id: 'c', version: 2, items: [] })
    return new Response(null, { status: 204 })
  }))
})

it('adds a dish with its choices and quantity, at the price shown', async () => {
  render(<MemoryRouter><DishCard d={dish} /></MemoryRouter>)
  expect(screen.getByText('Demo')).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Choose options for Test Burger' }))
  await userEvent.click(screen.getByLabelText(/Cheese/)); await userEvent.click(screen.getByLabelText(/Extra hot/)); await userEvent.click(screen.getByRole('button', { name: 'One more' }))
  await userEvent.click(screen.getByRole('button', { name: 'Add to cart, ₹438' }))
  expect(sent.find((x) => x.url === '/api/cart/items')!.body).toMatchObject({ dish_id: 'DEMO-01-X', quantity: 2, options: ['extra:cheese', 'spice:hot'] })
})

it('puts the heart back if saving fails', async () => {
  vi.stubGlobal('fetch', vi.fn(async () => Response.json({ error: { code: 'X', message: 'No.' } }, { status: 500 })))
  render(<MemoryRouter><DishCard d={dish} /></MemoryRouter>)
  await userEvent.click(screen.getByRole('button', { name: 'Add Test Burger to favourites' }))
  expect(await screen.findByRole('button', { name: 'Add Test Burger to favourites' })).toHaveAttribute('aria-pressed', 'false')
})

it('sends category and filters to the server', async () => {
  render(<MemoryRouter initialEntries={['/menu']}><Menu /></MemoryRouter>)
  await userEvent.click(await screen.findByRole('button', { name: /Burgers & Fast Food/ }))
  await userEvent.click(screen.getByRole('button', { name: 'Veg' })); await userEvent.click(screen.getByRole('button', { name: 'Under ₹250' }))
  await vi.waitFor(() => { const u = sent.filter((x) => x.url.startsWith('/api/dishes?')).at(-1)!.url; for (const q of ['section=burgers', 'diet=veg', 'max_price=250']) expect(u).toContain(q) })
})

it('never borrows another dish’s photo', () => { expect(photoOf('Dragon Fruit Sushi')).toBeNull() })

describe('pictures', () => {
  it('has a file in both sizes for every dish it names, never the same photo twice, and a credit for each', async () => {
    const { existsSync, readFileSync } = await import('node:fs'), map = photos as Record<string, string>, paths = Object.values(map)
    expect(new Set(paths).size).toBe(paths.length)
    for (const f of paths) { expect(existsSync(`public${f}`), f).toBe(true); expect(existsSync(`public${small(f)}`), f).toBe(true) }
    const credits = (JSON.parse(readFileSync('public/images/food/manifest.json', 'utf8')) as { images: { dish: string; image: string; source?: string; license?: string }[] }).images
    expect(Object.fromEntries(credits.map((c) => [c.dish.toLowerCase(), c.image]))).toEqual(map)
    for (const c of credits) if (c.source) expect(c.license, c.dish).toBeTruthy()
  })
  it('shows a combo as its own parts', () => {
    expect(comboPhotos('A portion of chicken biryani with raita and a Fresh Lime Soda.')).toEqual([photoOf('Hyderabadi Chicken Biryani'), photoOf('Fresh Lime Soda')])
    expect(comboPhotos('Classic Chicken Burger, Golden French Fries and Iced Tea.')).toEqual(['Classic Chicken Burger', 'Golden French Fries', 'Iced Tea'].map(photoOf))
  })
  it('has a verified photo for every dish on the official menu', async () => {
    const { readFileSync } = await import('node:fs'), names = [...new Set((JSON.parse(readFileSync('../dataset/dishes.json', 'utf8')) as { name: string }[]).map((d) => d.name.replace(/\s*\([^)]*\)/g, '')))]
    expect(names).toHaveLength(46); expect(names.filter((n) => !photoOf(n))).toEqual([])
  })
  it('gives every size of a dish the same photo, and pictures a restaurant only with a dish it serves', () => {
    expect(photoOf('Veggie Burger (Combo)')).toBe(photoOf('Veggie Burger'))
    const served = [{ name: 'Veggie Burger (Large)' }, { name: 'Classic Chicken Burger' }]
    expect(new Set(['R001', 'R002'].map((id) => placeDish(id, served)))).toEqual(new Set(['Veggie Burger', 'Classic Chicken Burger']))
    expect(placeDish('R001', [{ name: 'Dragon Fruit Sushi' }], 'Biryani')).toBe('Dragon Fruit Sushi') // shown as "No photo yet"
    expect(sectionDish('biryani', 'veg')).toBe('Veg Dum Biryani')
  })
})
