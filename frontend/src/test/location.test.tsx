import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { LocationDialog } from '../components/LocationDialog'
import { api } from '../lib/api'
import { useStore } from '../lib/store'
import type { Address, User } from '../lib/types'
import Home from '../pages/Home'
import Track from '../pages/Track'

const home: Address = { id: 'a1', label: 'Home', line1: 'Flat 4', area: 'Madhapur', city: 'Hyderabad', pincode: null, is_default: true, precision: 'area' }
const user: User = { id: 'u', email: 'm@x.in', full_name: 'Meera Rao', phone: null, city: 'Hyderabad', default_budget: null, diet: 'veg', spice_preference: null, allergens: [], addresses: [home] }
const totals = { subtotal: 100, packaging_fee: 5, delivery_fee: 20, tax: 5, total: 130 }
const order = { order_id: 'o1', code: 'TG-ABC123', status: 'PREPARING', restaurant_id: 'R1', restaurant_name: 'Dosa Point', restaurant_area: '', items: [{ dish_id: 'D1', name: 'Masala Dosa', category: '', diet_type: 'veg', unit_price: 100, quantity: 1, line_total: 100 }], totals, placed_at: '2026-12-26T07:00:00Z', eta_minutes: 40, minutes_remaining: 22, progress: 0.4, rider_progress: 0, estimated_delivery_at: '2026-12-26T07:02:00Z', distance_km: 3, can_cancel: false, deliver_to: home, payment: '', simulation_note: 'Delivery progress is simulated at 20x speed. This is not live GPS.',
  events: ['PLACED', 'ACCEPTED', 'PREPARING'].map((status, i) => ({ status, note: 'note', occurred_at: `2026-12-26T07:00:0${i}Z` })) }
let sent: { path: string; method: string; body?: Record<string, unknown> }[]
beforeEach(() => {
  sent = []; useStore.setState({ user, booted: true, cart: null, isNew: false })
  vi.stubGlobal('fetch', vi.fn(async (path: string, init: RequestInit = {}) => {
    sent.push({ path, method: init.method ?? 'GET', body: init.body ? JSON.parse(init.body as string) : undefined })
    if (path.startsWith('/api/areas')) return Response.json(path.includes('Kora') ? [{ city: 'Bengaluru', area: 'Koramangala' }] : [])
    if (path === '/api/locate') return Response.json({ served: true, city: 'Hyderabad', area: 'Gachibowli', distance_km: 9 })
    if (path === '/api/orders/o1') return Response.json(order)
    if (path.startsWith('/api/orders/o1/')) return new Response(new ReadableStream({ start(c) { c.enqueue(new TextEncoder().encode(`event: order\ndata: ${JSON.stringify(order)}\n\n`)) } }))
    if (path === '/api/home') return Response.json({ sections: [], picks: [], best: [], combos: [], recent: [], popular: [], places: [], near: [], active_orders: [], past_orders: [] })
    return Response.json(path === '/api/me' ? user : {})
  }))
})
const gps = (f: (ok: PositionCallback, no: PositionErrorCallback) => void) => Object.defineProperty(navigator, 'geolocation', { configurable: true, value: { getCurrentPosition: f } })
const dialog = () => { const close = vi.fn(); render(<MemoryRouter><LocationDialog open close={close} /></MemoryRouter>); return close }

describe('location', () => {
  it('says so when permission is denied, saves nothing, and still takes an area by hand', async () => {
    gps((_, no) => no({ code: 1 } as GeolocationPositionError))
    const close = dialog()
    await userEvent.click(screen.getByRole('button', { name: /Use my current location/ }))
    expect(await screen.findByRole('alert')).toHaveTextContent('permission is off')
    expect(sent.some((r) => r.method !== 'GET')).toBe(false)
    await userEvent.type(screen.getByRole('searchbox'), 'Kora')
    await userEvent.click(await screen.findByRole('button', { name: /Koramangala/ }))
    await waitFor(() => expect(close).toHaveBeenCalled())
    expect(sent.find((r) => r.method === 'POST')).toMatchObject({ path: '/api/me/addresses', body: { area: 'Koramangala', city: 'Bengaluru', is_default: true } })
  })
  it('saves a shared position as an address', async () => {
    gps((ok) => ok({ coords: { latitude: 17.44, longitude: 78.35 } } as GeolocationPosition))
    dialog()
    await userEvent.click(screen.getByRole('button', { name: /Use my current location/ }))
    await waitFor(() => expect(sent.find((r) => r.path === '/api/me/addresses')?.body).toMatchObject({ area: 'Gachibowli', latitude: 17.44, longitude: 78.35 }))
  })
})

describe('welcome', () => {
  it.each([[8, 'Good morning, Meera!'], [13, 'Good afternoon, Meera!'], [20, 'Good evening, Meera!'], [2, 'Good evening, Meera!']])('greets by the clock at %i:00', (hour, text) => {
    const now = vi.spyOn(Date.prototype, 'getHours').mockReturnValue(hour)
    render(<MemoryRouter><Home /></MemoryRouter>); now.mockRestore()
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent(text)
    expect(screen.getByText('Flat 4, Madhapur, Hyderabad')).toBeVisible()
  })
  it('welcomes someone who has just signed up', () => {
    useStore.setState({ isNew: true }); render(<MemoryRouter><Home /></MemoryRouter>)
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('Welcome to Twiggy Genie!')
  })
})

describe('tracking', () => {
  it('shows recorded stages and no invented rider or map', async () => {
    render(<MemoryRouter initialEntries={['/orders/o1/track']}><Routes><Route path="/orders/:id/track" element={<Track />} /></Routes></MemoryRouter>)
    const steps = await screen.findByRole('list', { name: 'Order progress' })
    expect(steps.querySelectorAll('time')).toHaveLength(3)
    expect(steps.querySelector('[aria-current="step"]')).toHaveTextContent('Being prepared')
    expect(screen.queryByRole('img', { name: /route/i })).toBeNull()
    expect(screen.getByText(/can no longer be cancelled/)).toBeVisible()
    expect(screen.getByText(/not live GPS/)).toBeVisible()
  })
})

it('explains a server that is down instead of showing a bare 502', async () => {
  vi.stubGlobal('fetch', vi.fn(async () => new Response('', { status: 502 })))
  await expect(api('/api/auth/register', 'POST', {})).rejects.toThrow('Nothing was saved')
})
