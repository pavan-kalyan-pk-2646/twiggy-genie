import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { SearchBox } from '../components/SearchBox'
import { useFavourites } from '../lib/favourites'
import { page } from '../lib/page'
import type { Restaurant } from '../lib/types'
import Evaluation from '../pages/Evaluation'

function serve(routes: Record<string, unknown>) {
  const calls: { key: string; body: any }[] = []
  vi.stubGlobal('fetch', vi.fn(async (url: string, init: RequestInit = {}) => {
    const key = `${init.method ?? 'GET'} ${url.split('?')[0]}`
    calls.push({ key, body: init.body ? JSON.parse(init.body as string) : undefined })
    const r = routes[key]
    return r instanceof Response ? r.clone() : r === undefined ? Response.json({ error: { code: 'DOWN', message: 'The database is not answering.' } }, { status: 503 }) : Response.json(r)
  }))
  return calls
}
const place = { restaurant_id: 'R001', name: 'Biryani Hub' } as Restaurant

beforeEach(() => useFavourites.setState({ ids: new Set(), dishes: [], places: [], loaded: false }))

describe('saved restaurants', () => {
  it('saves, removes, and undoes the heart when the server refuses', async () => {
    const calls = serve({ 'PUT /api/me/favourite-restaurants/R001': {}, 'DELETE /api/me/favourite-restaurants/R001': {} })
    await useFavourites.getState().togglePlace(place)
    expect(useFavourites.getState().places).toEqual([place])
    await useFavourites.getState().togglePlace(place)
    expect(useFavourites.getState().places).toEqual([])
    expect(calls.map((c) => c.key)).toEqual(['PUT /api/me/favourite-restaurants/R001', 'DELETE /api/me/favourite-restaurants/R001'])
    serve({})
    await useFavourites.getState().togglePlace(place)
    expect(useFavourites.getState().places).toEqual([])
  })
})

describe('recent searches', () => {
  it('offers them on focus, searches again with one press, and can forget them', async () => {
    const calls = serve({ 'GET /api/me/searches': ['paneer', 'dosa'], 'PUT /api/me/searches': {}, 'DELETE /api/me/searches': {} }), found = vi.fn()
    render(<MemoryRouter><SearchBox onSearch={found} /></MemoryRouter>)
    const box = screen.getByRole('combobox')
    await userEvent.click(box)
    await userEvent.click(await screen.findByRole('button', { name: /paneer/ }))
    expect(found).toHaveBeenCalledWith('paneer')
    expect(calls).toContainEqual({ key: 'PUT /api/me/searches', body: { text: 'paneer' } })
    await userEvent.clear(box); await userEvent.tab(); await userEvent.click(box)
    await userEvent.click(await screen.findByRole('button', { name: 'Clear recent searches' }))
    expect(calls.at(-1)!.key).toBe('DELETE /api/me/searches')
    expect(screen.queryByRole('option')).toBeNull()
  })
})

describe('health', () => {
  it('reports what each part answered, and says so when one is down', async () => {
    serve({ 'GET /health': { status: 'ok' }, 'POST /mcp': new Response('data: {"result":{"tools":[{"name":"get_menu"},{"name":"place_order"}]}}'), 'GET /api/evaluation': { suites: {}, activity: null, history: [], tools: [], agent: { is_language_model: false }, catalogue: { source: 'official', restaurants: 1, dishes: 1 } } })
    render(<MemoryRouter><Evaluation /></MemoryRouter>)
    expect(await screen.findByText(/^2 tools listed/)).toBeInTheDocument()
    expect(screen.getByText('The database is not answering.')).toBeInTheDocument()
  })
})

describe('page loading', () => {
  it('shows a page whose code is already here without a placeholder, and fetches it once', async () => {
    const load = vi.fn(async () => ({ default: () => <h1>Ready</h1> })), Page = page(load)
    await Page.preload(); await Page.preload()
    render(<Page />)
    expect(screen.getByRole('heading', { name: 'Ready' })).toBeInTheDocument()
    await waitFor(() => expect(load).toHaveBeenCalledTimes(1))
  })
})
