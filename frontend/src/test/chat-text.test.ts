import { expect, it } from 'vitest'
import { splitWarning } from '../components/AllergyNote'
import { untable } from '../components/chat'

it('turns a table from a model into plain lines, and leaves other text alone', () => {
  expect(untable('Good choice:\n\n| Dish | Restaurant | Price |\n|------|------------|-------|\n| Fries & Coffee Combo | Burger Yard | ₹349 |\n\nAdd it?')).toBe('Good choice:\n\n• Fries & Coffee Combo, Burger Yard, ₹349\n\nAdd it?')
  for (const t of ['1. **Masala Dosa** from Dosa Co: ₹120', 'A | B', 'Ready - shall I?', '- one\n- two']) expect(untable(t)).toBe(t)
})

it('draws the allergy warning apart from the reply, and leaves other notes in the text', () => {
  const warning = "Restaurants here don't list sesame, so I can't guarantee any dish is free of it."
  expect(splitWarning(`1. Noodles\n\n**Please note:** ${warning}`)).toEqual(['1. Noodles', warning])
  expect(splitWarning('Allergy to celery: this cannot be checked, because restaurants here don\'t list it.')[0]).toBe('')
  expect(splitWarning('**Please note:** delivery is simulated.')).toEqual(['**Please note:** delivery is simulated.', ''])
})
