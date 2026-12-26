import { act, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import App from '../App'
import { useSound } from '../audio/AudioController'
import { RestaurantShowcase } from '../components/landing/RestaurantShowcase'
import { forgetIntro } from '../intro/useIntro'
import { useStore } from '../lib/store'
import { shotAt, TAKES } from '../three/world/CinematicCamera'
import { CUE } from '../three/world/film'

const place = { restaurant_id: 'r1', name: 'Wok of Fame', description: '', description_flagged: false, cuisines: ['Chinese'], city: 'Hyderabad', area: 'Madhapur', rating: 4.5, rating_count: 9, price_for_two: 400, is_pure_veg: false, is_open: true, opens_at: null, closes_at: null, distance_km: 2, eta_minutes: 31, data_source: 'official', matching_dishes: [] }
let urls: string[]
beforeEach(() => {
  forgetIntro(); urls = []; localStorage.clear()
  useSound.setState({ muted: false, music: true })
  useStore.setState({ user: null, booted: true, cart: null })
  vi.stubGlobal('scrollTo', () => {})
  vi.stubGlobal('fetch', vi.fn(async (u: string) => { urls.push(u); return Response.json(u.includes('/public/dishes') ? { city: 'Hyderabad', dishes: [], sections: [] } : u.includes('cuisines') ? [{ name: 'Chinese', restaurants: 1 }] : { count: 1, city: 'Hyderabad', restaurants: [place], limits_applied: { diet: 'nonveg', allergens: [], budget: null } }) }))
})
const open = () => render(<MemoryRouter><App /></MemoryRouter>)

describe('intro', () => {
  it('waits for the visitor, can be skipped, and does not play again when they come back', async () => {
    const first = open()
    // jsdom has no WebGL, so the page may already have given up on the film. Either way it must end on the landing page.
    await screen.findByRole('region', { name: 'Welcome' }) // the page itself loads on demand
    const skip = screen.queryByRole('button', { name: 'Skip intro' })
    if (skip) await userEvent.click(skip)
    const wish = await screen.findByRole('button', { name: 'Make a wish' })
    await waitFor(() => expect(wish).toBeVisible(), { timeout: 4000 })
    first.unmount(); open()
    expect(screen.queryByRole('dialog', { name: 'Enter Twiggy Genie' })).toBeNull()
    expect(sessionStorage.getItem('twiggy.intro')).toBe('1') // so a refresh in the same tab does not replay it either
  })
  it('loads nothing 3D until someone asks for the film', async () => {
    open()
    expect(await screen.findByRole('dialog', { name: 'Enter Twiggy Genie' })).toBeVisible()
    expect(document.querySelector('canvas')).toBeNull()
    await userEvent.click(screen.getByRole('button', { name: 'Skip intro' }))
    expect(await screen.findByRole('button', { name: 'Make a wish' })).toBeVisible()
    await waitFor(() => expect(screen.queryByRole('dialog', { name: 'Enter Twiggy Genie' })).toBeNull())
    expect(document.querySelector('canvas')).toBeNull()
  })
  it('remembers mute', () => {
    act(() => useSound.getState().toggleMuted())
    expect(useSound.getState().muted).toBe(true)
    expect(localStorage.getItem('twiggy.muted')).toBe('1')
  })
  it('runs 12 to 18 seconds, in cue order, with a take for every moment', () => {
    const times = Object.values(CUE)
    expect([...times].sort((a, b) => a - b)).toEqual(times)
    expect(CUE.end).toBeGreaterThanOrEqual(12); expect(CUE.end).toBeLessThanOrEqual(18)
    TAKES.forEach((k, i) => expect(k.at(-1)![0]).toBe(TAKES[i + 1]?.[0]![0] ?? CUE.end))
  })
  it('never swings the camera behind the Genie, or through the floor', () => {
    const o: number[] = []
    for (let t = 0; t <= CUE.end; t += 0.05) {
      shotAt(t, o)
      expect(o[2]).toBeGreaterThan(-2.7)
      if (t > CUE.formed) expect(Math.abs(Math.atan2(o[1]!, o[3]!)) * (180 / Math.PI)).toBeLessThan(30)
    }
  })
})

describe('restaurant discovery', () => {
  it('sends every filter to the server and opens a restaurant', async () => {
    const pick = vi.fn()
    render(<RestaurantShowcase open={pick} />)
    await userEvent.click(await screen.findByRole('button', { name: /Wok of Fame/ }))
    expect(pick).toHaveBeenCalledWith('r1')
    for (const [label, value] of [['Diet', 'jain'], ['Dish price', '250'], ['Rating', '4'], ['Delivery time', '35'], ['Sort by', 'eta'], ['Cuisine', 'Chinese'], ['City', 'Mumbai']] as const) await userEvent.selectOptions(screen.getByRole('combobox', { name: label }), value)
    await userEvent.type(screen.getByRole('searchbox'), 'noodles')
    await waitFor(() => expect(urls.at(-1)).toContain('q=noodles'))
    for (const part of ['/api/public/restaurants', 'city=Mumbai', 'diet=jain', 'max_price=250', 'min_rating=4', 'max_eta=35', 'sort=eta']) expect(urls.at(-1)).toContain(part)
    expect(urls.at(-1)).not.toContain('cuisine=') // a new city starts with every cuisine
  })
  it('offers a retry when the server fails', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => Response.json({ error: { code: 'X', message: 'Kitchen fire.' } }, { status: 500 })))
    render(<RestaurantShowcase open={() => {}} />)
    expect(await screen.findByText('Kitchen fire.')).toBeVisible()
    expect(screen.getByRole('button', { name: 'Try again' })).toBeVisible()
  })
})
