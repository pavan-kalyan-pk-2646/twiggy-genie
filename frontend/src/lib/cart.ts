import type { CartLine } from './types'

/** The same dish with different choices is a different line, so choices are part of its identity. */
export const codesOf = (i: Pick<CartLine, 'options'>) => (i.options ?? []).map((o) => o.code)
export const lineKey = (i: Pick<CartLine, 'dish_id' | 'options'>) => `${i.dish_id}|${codesOf(i).join()}`
