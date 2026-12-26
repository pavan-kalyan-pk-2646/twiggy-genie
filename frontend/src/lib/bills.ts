import type { Card, Cart, ChatMessage, Preview } from './types'

/** What became of a bill shown in chat. Worked out from orders and the live cart, never from where the bill sits in the conversation. */
export type BillState = { is: 'placed'; order_id: string; code: string } | { is: 'open' } | { is: 'changed' } | { is: 'replaced' }

const cardsOf = <T extends Card['type']>(messages: ChatMessage[], type: T) => messages.flatMap((m) => m.cards).filter((c): c is Extract<Card, { type: T }> => c.type === type)

export function billState(p: Preview, messages: ChatMessage[], cart: Cart | null): BillState {
  const bills = cardsOf(messages, 'preview')
  const order = cardsOf(messages, 'order').find((c) => c.data.confirmation_id === p.confirmation_id)?.data ?? bills.find((c) => c.data.confirmation_id === p.confirmation_id && c.order)?.order
  if (order) return { is: 'placed', order_id: order.order_id, code: order.code }
  if (bills.at(-1)?.data.confirmation_id !== p.confirmation_id) return { is: 'replaced' }
  // The server ties a bill to one version of one cart, and to the limits in force. Compare the same things it does.
  const same = cart && cart.cart_id === p.cart.cart_id && cart.version === p.cart.version && JSON.stringify(cart.limits_applied) === JSON.stringify(p.cart.limits_applied)
  return { is: same || !cart ? 'open' : 'changed' }
}
