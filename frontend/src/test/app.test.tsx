import { act, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import App from '../App'
import { ConfirmOrder } from '../components/ConfirmOrder'
import { Rich, Trace } from '../components/chat'
import { AddButton } from '../components/food'
import { setToken, stream } from '../lib/api'
import { useChat } from '../lib/chat'
import { rupees } from '../lib/format'
import { useReview } from '../lib/review'
import { useStore } from '../lib/store'
import type { Cart, Dish, Preview, User } from '../lib/types'

const user: User = { id: 'u1', email: 'a@example.com', full_name: 'Asha Rao', phone: null, city: 'Hyderabad', default_budget: 500, diet: 'veg', spice_preference: null, allergens: ['peanuts'], addresses: [] }
const cart: Cart = {
  cart_id: 'c', version: 2, restaurant_id: 'r1', restaurant_name: 'Tiffin Raaga', item_count: 1, eta_minutes: 24, over_budget: false, limits_applied: { diet: 'veg', allergens: ['peanuts'], budget: 500 },
  items: [{ dish_id: 'd1', name: 'Masala Dosa', category: 'Dosa', diet_type: 'veg', spice_level: 1, unit_price: 125, quantity: 1, line_total: 125, is_available: true }], totals: { subtotal: 125, packaging_fee: 5, delivery_fee: 25, tax: 6.25, total: 161.25 },
}
const empty: Cart = { ...cart, restaurant_id: null, restaurant_name: null, items: [], item_count: 0 }
const dish: Dish = { dish_id: 'd1', restaurant_id: 'r1', restaurant_name: 'Tiffin Raaga', name: 'Masala Dosa', description: '', category: 'Dosa', price: 125, diet_type: 'veg', spice_level: 1, rating: 4, is_available: true, allergens: [], allergen_info_available: true, eta_minutes: 24, total_for_one: 161, safe_for_you: true, blocked_reasons: [] }
const preview = (o: Partial<Preview> = {}): Preview => ({ confirmation_id: 'cnf_1', expires_at: new Date(Date.now() + 600_000).toISOString(), cart, deliver_to: 'Road 1, Hyderabad', payment: 'Cash on delivery (simulated).', needs_budget_approval: false, needs_high_value_approval: false, notices: [], ...o })

type Handler = (body: any) => unknown
function serve(routes: Record<string, Handler | unknown>) {
  const calls: { key: string; body: any }[] = []
  vi.stubGlobal('fetch', vi.fn(async (url: string, init: RequestInit = {}) => {
    const key = `${init.method ?? 'GET'} ${url.split('?')[0]}`, body = init.body ? JSON.parse(init.body as string) : undefined
    calls.push({ key, body })
    const r = routes[key]
    const out = await (typeof r === 'function' ? (r as Handler)(body) : r)
    if (out instanceof Response) return out
    return out === undefined ? Response.json({ error: { code: 'NOT_FOUND', message: `no route ${key}` } }, { status: 404 }) : Response.json(out)
  }))
  return calls
}
const fail = (status: number, code: string, message: string) => Response.json({ error: { code, message } }, { status })
const sse = (events: [string, unknown][]) => new Response(events.map(([e, d]) => `event: ${e}\ndata: ${JSON.stringify(d)}\n\n`).join(''), { headers: { 'Content-Type': 'text/event-stream' } })
const go = (path: string) => render(<MemoryRouter initialEntries={[path]}><App /></MemoryRouter>)
const signedIn = { 'GET /api/me': user, 'GET /api/cart': cart }

beforeEach(() => {
  setToken(null)
  useStore.setState({ user: null, booted: false, bootError: null, cart: null, toast: null })
  useChat.setState({ id: null, messages: [], busy: false, mode: 'idle', owner: null })
})

describe('accounts', () => {
  it('sends signed-out visitors to sign in', async () => {
    serve({})
    go('/cart')
    expect(await screen.findByRole('heading', { name: 'Welcome back' })).toBeInTheDocument()
  })
  it('shows the server message when sign-in fails, then signs in', async () => {
    let ok = false
    serve({ ...signedIn, 'POST /api/auth/login': () => (ok ? { token: 't', user } : fail(401, 'BAD_CREDENTIALS', 'That email and password do not match.')), 'GET /api/restaurants': { count: 0, city: 'Hyderabad', restaurants: [], limits_applied: cart.limits_applied }, 'GET /api/cuisines': [], 'GET /api/orders': [], 'GET /api/home': { sections: [], picks: [], best: [], combos: [], recent: [], places: [], active_orders: [] } })
    go('/login')
    await userEvent.type(await screen.findByLabelText('Email'), 'a@example.com')
    await userEvent.type(screen.getByLabelText('Password'), 'pw')
    await userEvent.click(screen.getByRole('button', { name: 'Sign in' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('do not match')
    ok = true
    await userEvent.click(screen.getByRole('button', { name: 'Sign in' }))
    expect(await screen.findByRole('heading', { name: /Good (morning|afternoon|evening), Asha!/ })).toBeInTheDocument()
  })
})

describe('cart', () => {
  it('asks before replacing a cart from another restaurant', async () => {
    const calls = serve({ 'POST /api/cart/items': (b: any) => (b.replace_cart ? cart : fail(409, 'DIFFERENT_RESTAURANT', 'x')) })
    useStore.setState({ cart: { ...empty, restaurant_name: 'Wok of Fame' } })
    render(<AddButton dish={dish} />)
    await userEvent.click(screen.getByRole('button', { name: 'Add Masala Dosa' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('your cart is from Wok of Fame. Start a new cart?')
    await userEvent.click(screen.getByRole('button', { name: 'New cart' }))
    expect(calls.map((c) => c.body.replace_cart)).toEqual([false, true])
    expect(await screen.findByRole('group', { name: 'Quantity of Masala Dosa' })).toBeInTheDocument()
  })
  it('never offers to add a dish that breaks the rules', () => {
    const { container } = render(<AddButton dish={{ ...dish, safe_for_you: false }} />)
    expect(container).toBeEmptyDOMElement()
  })
})

describe('confirmation screen', () => {
  const PLACE = { name: 'CONFIRM & PLACE ORDER' }
  const show = () => { useStore.setState({ user, booted: true, cart }); return render(<MemoryRouter><ConfirmOrder /></MemoryRouter>) }
  it('needs each approval before the order button works, and sends exactly the previewed id', async () => {
    setToken('t')
    const calls = serve({ 'POST /api/orders/preview': preview({ needs_budget_approval: true, needs_high_value_approval: true }), 'POST /api/orders': () => fail(500, 'X', 'Try again.') })
    show(); await act(() => useReview.getState().show())
    await userEvent.click(await screen.findByRole('radio', { name: 'Cash on delivery' }))
    const button = await screen.findByRole('button', PLACE)
    expect(screen.getByText('YOUR ORDER IS READY')).toBeInTheDocument()
    expect(button).toBeDisabled()
    await userEvent.click(screen.getByLabelText(/over my ₹500 budget/))
    expect(button).toBeDisabled()
    await userEvent.click(screen.getByLabelText(/above ₹2,000/))
    expect(calls.some((c) => c.key === 'POST /api/orders')).toBe(false) // opening and ticking order nothing
    await userEvent.click(button)
    expect(calls.find((c) => c.key === 'POST /api/orders')!.body).toEqual({ confirmation_id: 'cnf_1', approve_over_budget: true, acknowledge_high_value: true })
  })
  it('takes a demo payment first, asks for no details, then places the order once and records how it was paid', async () => {
    const order = { order_id: 'o1', code: 'TG-PAY234', status: 'PLACED', restaurant_name: 'Tiffin Raaga', items: cart.items, totals: cart.totals, placed_at: new Date().toISOString(), eta_minutes: 30, payment: 'Cash on delivery (simulated)' }
    const calls = serve({ 'POST /api/orders/preview': preview(), 'GET /api/cart': cart, 'POST /api/orders': order, 'POST /api/orders/o1/payment': { ...order, payment: 'UPI (simulated)', paid_online: true } })
    show(); await act(() => useReview.getState().show())
    await userEvent.click(await screen.findByRole('radio', { name: 'UPI' }))
    await userEvent.click(screen.getByRole('button', { name: /CONFIRM & PAY/ }))
    const sheet = screen.getByRole('region', { name: 'Demo payment' })
    expect(sheet).toHaveTextContent('No real money is taken')
    expect(sheet.querySelectorAll('input')).toHaveLength(0)
    expect(calls.some((c) => c.key === 'POST /api/orders')).toBe(false) // nothing is ordered before the payment is pressed
    await userEvent.click(screen.getByRole('button', { name: /^Pay / }))
    expect(screen.getByText('Processing your payment')).toBeInTheDocument()
    expect(await screen.findByText('Order placed', {}, { timeout: 5000 })).toBeInTheDocument()
    expect(screen.getByText('UPI (simulated)')).toBeInTheDocument()
    expect(calls.filter((c) => c.key === 'POST /api/orders')).toHaveLength(1)
    expect(calls.find((c) => c.key === 'POST /api/orders/o1/payment')!.body).toEqual({ method: 'upi' })
  })
  it('offers a new bill when the old one expired', async () => {
    serve({ 'POST /api/orders/preview': preview({ expires_at: new Date(Date.now() - 1000).toISOString() }) })
    show(); await act(() => useReview.getState().show())
    expect(screen.queryByRole('button', PLACE)).toBeNull()
    expect(screen.getByRole('button', { name: /This bill expired/ })).toBeInTheDocument()
  })
  it('never shows success on a refusal, and fetches a new bill', async () => {
    const calls = serve({ 'POST /api/orders/preview': preview(), 'GET /api/cart': cart, 'POST /api/orders': () => fail(409, 'CART_CHANGED', 'Your cart changed.') })
    show(); await act(() => useReview.getState().show())
    await userEvent.click(await screen.findByRole('radio', { name: 'Cash on delivery' }))
    await userEvent.click(await screen.findByRole('button', PLACE))
    expect(await screen.findByText('Your cart changed.')).toBeInTheDocument()
    expect(screen.queryByText('Order placed')).toBeNull()
    expect(calls.filter((c) => c.key === 'POST /api/orders/preview')).toHaveLength(2)
  })
  it('shows a receipt from the saved order, empties the cart, and orders once however often it is pressed', async () => {
    let done = false
    const order = { order_id: 'o1', code: 'TG-ABC234', status: 'PLACED', restaurant_name: 'Tiffin Raaga', items: cart.items, totals: cart.totals, placed_at: new Date().toISOString(), eta_minutes: 24, payment: 'Cash' }
    const calls = serve({ 'POST /api/orders/preview': preview(), 'POST /api/orders': async () => { done = true; return order }, 'GET /api/cart': () => (done ? empty : cart) })
    show(); await act(() => useReview.getState().show())
    await act(async () => { const go = useReview.getState().place; await Promise.all([go({ budget: false, high: false }), go({ budget: false, high: false })]) })
    expect(await screen.findByText('Order placed')).toBeInTheDocument()
    expect(screen.getByText('TG-ABC234')).toBeInTheDocument()
    expect(calls.filter((c) => c.key === 'POST /api/orders')).toHaveLength(1)
    expect(useStore.getState().cart!.items).toEqual([])
    act(() => useReview.getState().close())
  })
})

describe('genie chat', () => {
  const chatRoutes = (reply: Handler) => ({ ...signedIn, 'GET /api/genie/status': { note: '' }, 'POST /api/genie/chat': reply })
  it('shows real tool events, updates the cart, and confirms with the id on screen', async () => {
    setToken('t')
    const calls = serve(chatRoutes((b) => (b.confirm ? sse([['conversation', { conversation_id: 'x' }], ['card', { type: 'order', data: { order_id: 'o1', code: 'TG-ABC234', confirmation_id: b.confirm, status: 'DELIVERED', restaurant_name: 'Tiffin Raaga', items: cart.items, placed_at: new Date().toISOString(), eta_minutes: 24, payment: 'Cash', totals: cart.totals, progress: 1 } }], ['cart', empty], ['delta', { text: 'Placed.' }], ['done', { text: 'Placed.' }]]) : sse([
      ['conversation', { conversation_id: 'x' }], ['tool_start', { id: '1', name: 'search_restaurants', args: { query: 'dosa' } }], ['tool_end', { id: '1', name: 'search_restaurants', args: { query: 'dosa' }, ok: true, summary: '3 restaurants matched', ms: 12 }],
      ['tool_start', { id: '2', name: 'add_to_cart', args: {} }], ['tool_end', { id: '2', name: 'add_to_cart', args: {}, ok: false, summary: 'Contains peanuts.', error_code: 'ALLERGEN_VIOLATION', ms: 3 }],
      ['cart', { ...cart, item_count: 4 }], ['card', { type: 'preview', data: preview() }], ['delta', { text: 'I picked **Masala Dosa**.' }], ['done', { text: 'I picked **Masala Dosa**.' }]]))))
    useStore.setState({ user, booted: true, cart: empty })
    go('/genie')
    const box = await screen.findByLabelText('Message Genie', undefined, { timeout: 7000 })
    await userEvent.type(box, 'a dosa{Enter}')
    expect(await screen.findByText(': 3 restaurants matched')).toBeInTheDocument()
    expect(screen.getByText('Updating your cart was refused')).toBeInTheDocument()
    expect(useStore.getState().cart!.item_count).toBe(4)
    const bill = await screen.findByRole('region', { name: 'Your bill' })
    await userEvent.click(within(bill).getByRole('button', { name: 'Review and place order' }))
    expect(calls.filter((c) => c.body?.confirm)).toHaveLength(0) // opening the screen is not an order
    await userEvent.click(await screen.findByRole('radio', { name: 'Cash on delivery' }))
    await userEvent.click(await screen.findByRole('button', { name: 'CONFIRM & PLACE ORDER' }))
    expect(await screen.findByText('Placed.')).toBeInTheDocument()
    expect(calls.filter((c) => c.key === 'POST /api/genie/chat').map((c) => c.body.confirm)).toEqual([undefined, 'cnf_1'])
    expect(screen.queryByRole('region', { name: 'Your bill' })).toBeNull() // the old bill can't be pressed twice
    expect(screen.getByText(/ordered as/)).toHaveTextContent('TG-ABC234')
  }, 12000)
  it('says so when the connection drops part-way', async () => {
    serve(chatRoutes(() => sse([['conversation', { conversation_id: 'x' }], ['delta', { text: 'I pick' }]])))
    await act(async () => { await useChat.getState().send('hi') })
    expect(useChat.getState().messages.at(-1)!.error).toMatch(/connection dropped/)
  })
  it('renders model text as text, never as HTML', () => {
    const { container } = render(<Rich text={'**Hi** <img src=x onerror=alert(1)>'} />)
    expect(container.querySelector('img')).toBeNull()
    expect(container.querySelector('strong')).toHaveTextContent('Hi')
  })
  it('can show the arguments behind a step', async () => {
    render(<Trace steps={[{ id: '1', name: 'get_menu', args: { restaurant_id: 'abc' }, ok: true, summary: '9 dishes', ms: 5 }]} />)
    await userEvent.click(screen.getByRole('button', { name: 'Show details' }))
    expect(screen.getByText(/"restaurant_id": "abc"/)).toBeInTheDocument()
  })
})

describe('helpers', () => {
  it('parses events split across network chunks', async () => {
    const enc = new TextEncoder()
    vi.stubGlobal('fetch', async () => new Response(new ReadableStream({ start(c) { for (const p of ['event: a\nda', 'ta: {"n"', ':1}\n', '\nevent: b\ndata: {"n":2}\n\n']) c.enqueue(enc.encode(p)); c.close() } })))
    const got = []
    for await (const e of stream('/x')) got.push([e.event, e.data.n])
    expect(got).toEqual([['a', 1], ['b', 2]])
  })
  it('formats money', () => {
    expect(rupees(125000)).toBe('₹1,25,000')
    expect(rupees(161.5)).toBe('₹161.50')
  })
})
