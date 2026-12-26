import { UtensilsCrossed } from 'lucide-react'
import { comboPhotos, photoOf, small } from '../lib/photos'

/** One dish, always cropped the same way. `photos` comes from the server by dish id; without it the exact dish name decides. A combo shows its own parts side by side. */
export function DishPhoto({ photos, name, category = '', description = '', className = '', large, eager }: { photos?: string[]; name: string; category?: string; description?: string; className?: string; large?: boolean; eager?: boolean }) {
  const parts = photos ?? (category === 'Combo Meal' ? comboPhotos(description) : []), own = photos ? photos[0] : photoOf(name)
  if (parts.length > 1) return <span className={`grid gap-0.5 overflow-hidden ${className}`} style={{ gridTemplateColumns: `repeat(${parts.length}, 1fr)` }}>{parts.map((p) => <img key={p} src={large ? p : small(p)} alt="" loading={eager ? 'eager' : 'lazy'} className="size-full min-h-0 object-cover" />)}</span>
  if (!own) return <span className={`@container grid place-items-center bg-ocean text-muted ${className}`} title="No photo yet"><span className="grid justify-items-center gap-1.5"><UtensilsCrossed className="size-6 @min-[9rem]:size-9" aria-hidden="true" /><span className="hidden text-base @min-[9rem]:block">No photo yet</span></span></span>
  return <img src={large ? own : small(own)} srcSet={`${small(own)} 480w, ${own} 800w`} sizes={large ? '(max-width: 640px) 100vw, 640px' : '(max-width: 640px) 50vw, 320px'} alt="" loading={eager ? 'eager' : 'lazy'} decoding="async" className={`object-cover ${className}`} />
}
