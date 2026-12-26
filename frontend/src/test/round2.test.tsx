import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { Message } from '../components/chat'
import { DishDialog } from '../components/DishDialog'
import { GroupForm } from '../components/GroupPlanner'
import { costOf, unlistedWarning } from '../lib/format'
import { useStore } from '../lib/store'
import type { ChatMessage, Dish, GroupPlan, User } from '../lib/types'
import Evaluation from '../pages/Evaluation'

const plan: GroupPlan = {
  restaurant_id: 'R059', restaurant_name: 'Grill Cafe 59', eta_minutes: 59, budget: 900, left: 155.3, avoided: ['peanuts'], left_out: 3, kitchens_checked: 6, notes: [], items: [],
  totals: { subtotal: 646, packaging_fee: 15, delivery_fee: 51.4, tax: 32.3, total: 744.7 },
  people: [{ label: 'Person 1', diet: 'veg', stated: true, allergens: [], dish_id: 'D1', dish: 'Schezwan Fried Rice', price: 231, diet_type: 'veg', spice_level: 3, why: 'vegetarian, hot' }],
}
const dish: Dish = { dish_id: 'D0001', restaurant_id: 'R001', restaurant_name: 'Chaat Hub 1', name: 'Mysore Masala Dosa', description: '', category: 'Dosa and Idli', price: 343, diet_type: null, spice_level: 3, rating: 4.1, is_available: true, allergens: [], allergen_info_available: false, eta_minutes: 40, total_for_one: 400, safe_for_you: true, blocked_reasons: [] }
beforeEach(() => useStore.setState({ user: null, cart: null }))

describe('group planning', () => {
  it('turns the form into the sentence Genie reads', async () => {
    const ask = vi.fn(), close = vi.fn()
    render(<GroupForm ask={ask} busy={false} close={close} />)
    await userEvent.click(screen.getByRole('button', { name: 'Person' }))
    await userEvent.selectOptions(screen.getByLabelText('Diet of person 4'), 'jain')
    await userEvent.click(screen.getByRole('button', { name: 'Plan it' }))
    expect(ask).toHaveBeenCalledWith('Plan a meal for 4 people under ₹900. Person 1 is vegetarian. Person 2 is allergic to peanuts. Person 3 eats everything. Person 4 is jain. We want spicy food.')
    expect(close).toHaveBeenCalled()
  })
  it('shows who gets what, and adds only when pressed', async () => {
    const ask = vi.fn(), m: ChatMessage = { id: 'a', role: 'assistant', content: 'Here', trace: [], cards: [{ type: 'results', data: { count: 0, city: 'Pune', restaurants: [], limits_applied: { diet: 'nonveg', allergens: [], budget: null } } }, { type: 'plan', data: plan }] }
    render(<MemoryRouter><ul><Message m={m} ask={ask} busy={false} current /></ul></MemoryRouter>)
    const card = within(screen.getByRole('region', { name: 'Meal plan from Grill Cafe 59' }))
    expect(card.getByText('₹744.70')).toBeVisible()
    expect(ask).not.toHaveBeenCalled()
    await userEvent.click(card.getByRole('button', { name: 'Add all to my cart' }))
    expect(ask).toHaveBeenCalledWith('Add it to my cart')
  })
})

describe('honest dish facts', () => {
  it('says what the menu leaves out instead of guessing', () => {
    render(<DishDialog d={dish} open close={() => {}} />)
    expect(screen.getByText('Not published. Don’t assume it is safe.')).toBeInTheDocument()
    expect(screen.getByText('The menu doesn’t say')).toBeInTheDocument()
  })
  it('shows a price band when there is no price for two', () => {
    expect(costOf({ price_for_two: null, price_band: 3 })).toBe('₹₹₹')
    expect(costOf({ price_for_two: 400 })).toBe('₹400 for two')
    expect(costOf({ price_for_two: null })).toBe('')
  })
})

it('the dashboard shows failures as failures', async () => {
  const s = { graded: 2, passed: 1, task_success_rate: 0.5, constraint_violation_rate: 0, dietary_violations: 0, allergen_violations: 0, budget_violations: 0, confirmation_violations: 0, average_tool_calls: 2, average_turn_latency_ms: 100, p95_turn_latency_ms: 200, estimated_cost_usd: null }
  const r = { tools: [], tool_calls: 1, latency_ms: [1], turns: ['hi'], replies: ['hello'] }
  vi.stubGlobal('fetch', vi.fn(async () => Response.json({
    agent: { provider: 'offline', model: null, is_language_model: false, note: '' }, catalogue: { source: 'official', restaurants: 120, dishes: 3000, closed: 9, withheld_descriptions: 8, dishes_without_allergen_data: 0 }, tools: [], history: [], activity: null,
    suites: { official: { meta: { generated_at: 'today', restaurants: 120, dishes: 3000, source: 'official', intents_file: 'x' }, summary: s, results: [{ ...r, id: 'A', scenario: 'Good one', passed: true, failures: [] }, { ...r, id: 'B', scenario: 'Bad one', passed: false, failures: ['wrong dish'] }] } },
  })))
  render(<Evaluation />)
  expect(await screen.findByText('1 of 2 conversations did what was asked')).toBeInTheDocument()
  expect(screen.getByText(/No language model is connected/)).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Only failures' }))
  expect(screen.queryByText('Good one')).toBeNull()
  expect(screen.getByText('wrong dish')).toBeInTheDocument()
})

describe('allergens menus never list', () => {
  it('warns about sesame on a dish, and says nothing to anyone else', () => {
    expect(unlistedWarning(['peanuts', 'shellfish'])).toBe('')
    expect(unlistedWarning(['fish', 'sesame'])).toContain('fish or sesame')
    useStore.setState({ user: { allergens: ['sesame'], addresses: [] } as unknown as User })
    vi.stubGlobal('fetch', vi.fn(async () => Response.json({ similar: [], goes_with: [] })))
    render(<MemoryRouter><DishDialog d={dish} open close={() => {}} /></MemoryRouter>)
    expect(screen.getByText(/don’t list sesame/)).toBeTruthy()
  })
})
