import photos from './food-photos.json'

/** Dish name to photograph, written by art/photos/publish-commons.mjs. Each photograph was checked by eye and by its title against the dish. */
const PHOTOS = photos as Record<string, string>
/** Other names for exactly the same dish. */
const SAME: Record<string, string> = { 'chicken dum biryani': 'hyderabadi chicken biryani', 'paneer dum biryani': 'paneer biryani', 'french fries': 'golden french fries' }
const plain = (name: string) => name.replace(/\s*\([^)]*\)/g, '').trim().toLowerCase()

/** The picture of exactly this dish, or null. Never a picture of something similar. */
export const photoOf = (name: string): string | null => PHOTOS[plain(name)] ?? PHOTOS[SAME[plain(name)] ?? ''] ?? null
export const small = (path: string) => path.replace(/\.webp$/, '-480.webp')

/** What a combo is made of, read from its description: "Veggie Burger, Golden French Fries and Iced Tea." */
export const comboPhotos = (description: string) => {
  const text = description.toLowerCase(), names: [string, string][] = [...Object.keys(PHOTOS), ...Object.keys(PARTS)].map((k) => [k, PHOTOS[k] ?? PHOTOS[PARTS[k]!] ?? ''])
  const hits = names.map(([k, src]) => ({ src, from: text.indexOf(k), to: text.indexOf(k) + k.length })).filter((x) => x.src && x.from >= 0)
  // "classic chicken burger" also contains shorter names; keep the longest one at each place.
  return hits.filter((x) => !hits.some((y) => y !== x && y.from <= x.from && y.to >= x.to && y.to - y.from > x.to - x.from)).sort((a, b) => a.from - b.from).slice(0, 3).map((x) => x.src)
}
/** How combo descriptions word some dishes. */
const PARTS: Record<string, string> = { 'chicken biryani': 'hyderabadi chicken biryani', 'vegetable biryani': 'veg dum biryani' }
const SIGNATURE: Record<string, string> = {
  biryani: 'Hyderabadi Chicken Biryani', 'north indian': 'Paneer Butter Masala', 'south indian': 'Masala Dosa', chinese: 'Veg Hakka Noodles', 'street food': 'Pani Puri', seafood: 'Prawn Curry', healthy: 'Quinoa Salad', desserts: 'Gulab Jamun', 'fast food': 'Classic Chicken Burger', beverages: 'Fresh Lime Soda',
}
/** The dish that pictures a restaurant: one it serves and that has a photograph. Neighbours in a list get different ones. Without its dishes, a typical dish of its cuisine. */
export function placeDish(id: string, dishes: { name: string }[], cuisine = ''): string {
  const names = [...new Set(dishes.map((d) => d.name.replace(/\s*\([^)]*\)/g, '')))].filter(photoOf)
  return names.length ? names[Number(id.replace(/\D/g, '')) % names.length]! : dishes[0]?.name ?? SIGNATURE[cuisine.toLowerCase()] ?? ''
}
