import { expect, it } from 'vitest'
import { untable } from '../components/chat'

it('turns a table from a model into plain lines, and leaves other text alone', () => {
  expect(untable('Good choice:\n\n| Dish | Restaurant | Price |\n|------|------------|-------|\n| Fries & Coffee Combo | Burger Yard | ₹349 |\n\nAdd it?')).toBe('Good choice:\n\n• Fries & Coffee Combo, Burger Yard, ₹349\n\nAdd it?')
  for (const t of ['1. **Masala Dosa** from Dosa Co: ₹120', 'A | B', 'Ready - shall I?', '- one\n- two']) expect(untable(t)).toBe(t)
})
