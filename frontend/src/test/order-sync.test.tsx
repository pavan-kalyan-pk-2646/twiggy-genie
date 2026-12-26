import { act, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { CartPanel } from '../components/CartPanel'
import { Message } from '../components/chat'
import { ConfirmOrder } from '../components/ConfirmOrder'
import { billState } from '../lib/bills'
import { useChat } from '../lib/chat'
import { useStore } from '../lib/store'
import type { Cart, ChatMessage, Order, Preview } from '../lib/types'

const limits = { diet: 'nonveg' as const, allergens: [], budget: 300 }
const cart: Cart = {
  cart_id: 'c', version: 19, restaurant_id: 'R034', restaurant_name: 'Chaat Darbar 34', item_count: 2, eta_minutes: 54, over_budget: true, limits_applied: limits, totals: { subtotal: 368, packaging_fee: 10, delivery_fee: 60, tax: 18.4, total: 456.4 },
  items: [{ dish_id: 'D0827', name: 'Mysore Masala Dosa', category: '', diet_type: 'veg', spice_level: 3, unit_price: 184, quantity: 2, line_total: 368, is_available: true }],
}
const empty: Cart = { ...cart, version: 20, restaurant_id: null, restaurant_name: null, items: [], item_count: 0, over_budget: false }
const bill = (id = 'cnf_new', c = cart): Preview => ({ confirmation_id: id, expires_at: new Date(Date.now() + 600_000).toISOString(), cart: c, deliver_to: 'x', payment: 'Cash', needs_budget_approval: false, needs_high_value_approval: false, notices: [] })
const order = { order_id: 'o1', code: 'TG-JD82V3', confirmation_id: 'cnf_new', status: 'PLACED', restaurant_name: 'Chaat Darbar 34', items: cart.items, placed_at: new Date().toISOString(), eta_minutes: 54, payment: 'Cash', totals: cart.totals, progress: 0.01 } as unknown as Order
const says = (cards: ChatMessage['cards'], id = 'a1'): ChatMessage => ({ id, role: 'assistant', content: 'x', trace: [], cards })
const sse = (events: [string, unknown][]) => new Response(events.map(([e, d]) => `event: ${e}\ndata: ${JSON.stringify(d)}\n\n`).join(''), { headers: { 'Content-Type': 'text/event-stream' } })
const Chat = () => <MemoryRouter><ul>{useChat((s) => s.messages).map((m, i, l) => <Message key={m.id} m={m} ask={() => {}} busy={useChat.getState().busy} current={i === l.length - 1} />)}</ul><CartPanel /><ConfirmOrder /></MemoryRouter>
const serve = (chat: () => Response, now: () => Cart) => vi.stubGlobal('fetch', vi.fn(async (u: string) => (u.includes('/chat') ? chat() : u.includes('/cart') ? Response.json(now()) : Response.json({ ...order, status: 'OUT_FOR_DELIVERY' }))))

beforeEach(() => { useStore.setState({ user: null, cart, lastOrder: null }); useChat.setState({ id: 'k', busy: false, mode: 'idle', messages: [says([{ type: 'preview', data: bill() }])] }) })

describe('bill state', () => {
  const chat = [says([{ type: 'preview', data: bill('cnf_old') }]), says([{ type: 'preview', data: bill() }], 'a2')]
  it('is read from the cart and orders, not from its place in the chat', () => {
    expect(billState(bill(), chat, cart)).toEqual({ is: 'open' })
    expect(billState(bill(), [...chat, says([], 'later')], cart)).toEqual({ is: 'open' }) // more talk does not spoil a bill
    expect(billState(bill(), chat, { ...cart, version: 20 })).toEqual({ is: 'changed' })
    expect(billState(bill(), chat, { ...cart, limits_applied: { ...limits, budget: 200 } })).toEqual({ is: 'changed' })
    expect(billState(bill('cnf_old'), chat, cart)).toEqual({ is: 'replaced' })
    expect(billState(bill(), [...chat, says([{ type: 'order', data: order }], 'a3')], empty)).toEqual({ is: 'placed', order_id: 'o1', code: 'TG-JD82V3' })
  })
  it('survives a reload, when the server says which order a bill became', () => {
    expect(billState(bill(), [says([{ type: 'preview', data: bill(), order: { order_id: 'o1', code: 'TG-JD82V3' } }])], empty)).toMatchObject({ is: 'placed', code: 'TG-JD82V3' })
  })
})

it('placing an order: the bill names its order, the cart says why it is empty, and nothing says "no longer current"', async () => {
  serve(() => sse([['conversation', { conversation_id: 'k' }], ['card', { type: 'order', data: order }], ['cart', empty], ['done', { text: 'Your order **TG-JD82V3** is placed.' }]]), () => empty)
  render(<Chat />)
  await userEvent.click(screen.getByRole('button', { name: 'Review and place order' }))
  await userEvent.click(await screen.findByRole('radio', { name: 'Cash on delivery' }))
  await userEvent.click(await screen.findByRole('button', { name: 'CONFIRM & PLACE ORDER' }))
  expect(await screen.findByText(/Bill for ₹456.40, ordered as/)).toBeInTheDocument()
  expect(screen.getByRole('region', { name: 'Your cart' })).toHaveTextContent('Empty, because order TG-JD82V3 was placed.')
  expect(document.body).not.toHaveTextContent(/no longer current/)
  expect(await screen.findByText('On the way')).toBeInTheDocument() // the card follows the real status
})

it('a bill for a cart that has changed cannot be confirmed', () => {
  render(<Chat />)
  expect(screen.getByRole('button', { name: 'Review and place order' })).toBeEnabled()
  act(() => useStore.setState({ cart: { ...cart, version: 20, item_count: 3 } })) // the + button in the panel
  expect(screen.queryByRole('button', { name: 'Review and place order' })).toBeNull()
  expect(screen.getByText('The cart changed after this bill.')).toBeInTheDocument()
})

it('asks the server for the cart when the connection drops part-way through placing', async () => {
  serve(() => sse([['conversation', { conversation_id: 'k' }]]), () => empty) // placed on the server, but we never heard
  await act(() => useChat.getState().send('Yes, place this order', 'cnf_new'))
  await waitFor(() => expect(useStore.getState().cart).toEqual(empty))
  expect(useChat.getState().messages.at(-1)!.error).toMatch(/connection dropped/)
})
