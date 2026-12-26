import { Minus, Plus, RotateCw, Star } from 'lucide-react'
import { DISH_DIET, SPICE } from '../lib/format'

/** The official logo's lettering, cut from the full picture by art/brand/build.mjs. Its height follows the text size around it. */
export const Logo = ({ className = '' }: { className?: string }) => <img src="/brand/logo.webp" width={480} height={212} alt="Twiggy Genie" className={`h-[3.7em] w-auto max-w-none ${className}`} />

/** The whole official logo, never cropped or stretched. The browser downloads only the size it needs. */
export const Banner = ({ className = '', sizes, eager }: { className?: string; sizes: string; eager?: boolean }) => (
  <img src="/brand/banner-1120.webp" srcSet="/brand/banner-720.webp 720w, /brand/banner-1120.webp 1120w, /brand/banner-1672.webp 1672w" sizes={sizes} width={1672} height={941} alt="Twiggy Genie. Order, crave, enjoy." loading={eager ? 'eager' : 'lazy'} fetchPriority={eager ? 'high' : 'auto'} decoding="async" className={`h-auto w-full ${className}`} />
)

/** Cusped arch as an objectBoundingBox clip path, shared by every .arch element. */
export const ArchDefs = () => (
  <svg width="0" height="0" className="absolute" aria-hidden="true">
    <clipPath id="arch-clip" clipPathUnits="objectBoundingBox">
      <path d="M0 1V.42C.02 .36 .07 .35 .09 .34 .07 .25 .15 .21 .19 .21 .19 .13 .29 .10 .34 .115 .37 .05 .46 .05 .5 0 .54 .05 .63 .05 .66 .115 .71 .10 .81 .13 .81 .21 .85 .21 .93 .25 .91 .34 .93 .35 .98 .36 1 .42V1Z" />
    </clipPath>
  </svg>
)

/** The mark printed on Indian food packs: a dot (or triangle) in a square. */
export function DietMark({ type }: { type: string | null }) {
  if (!type) return <span className="grid size-4 shrink-0 place-items-center border-2 border-current text-[0.65rem] font-bold leading-none opacity-70" role="img" aria-label="Diet not stated">?</span>
  const c = type === 'nonveg' ? '#A33A1E' : type === 'egg' ? '#B97A00' : '#6B7A3A'
  return (
    <svg viewBox="0 0 16 16" className="size-4 shrink-0 rounded-[2px] bg-white" role="img" aria-label={DISH_DIET[type] ?? type}>
      <rect x="1" y="1" width="14" height="14" fill="none" stroke={c} strokeWidth="1.8" />
      {type === 'nonveg' ? <path d="M8 4l4 7.4H4z" fill={c} /> : <circle cx="8" cy="8" r="3.6" fill={c} />}
    </svg>
  )
}

export function Spice({ level }: { level: number | null }) {
  if (level == null || level === 0) return null
  return (
    <span className="inline-flex" role="img" aria-label={`Spice: ${SPICE[level]}`} title={SPICE[level]}>
      {Array.from({ length: level }, (_, i) => (
        <svg key={i} viewBox="0 0 16 16" className="-mr-1 size-4" aria-hidden="true"><path d="M11 3c2 5-2 10-9 10 4-1 6-4 6-8z" fill="#D63A22" /><path d="M8 5c1-2 3-2 3-4" stroke="#2F7D3A" strokeWidth="1.8" fill="none" strokeLinecap="round" /></svg>
      ))}
    </span>
  )
}

export const Rating = ({ value }: { value: number | null }) => value == null ? null : (
  <span className="inline-flex items-center gap-1 font-bold"><Star className="size-4 fill-gold text-gold" aria-hidden="true" /><span className="sr-only">Rated</span>{value.toFixed(1)}</span>
)

export function Stepper({ value, onChange, busy, label }: { value: number; onChange: (n: number) => void; busy?: boolean; label: string }) {
  const b = 'grid size-10 place-items-center rounded-lg hover:bg-violet/15 disabled:opacity-40'
  return (
    <span className="inline-flex items-center rounded-xl bg-violet/10 ring-1 ring-violet/25" role="group" aria-label={`Quantity of ${label}`}>
      <button type="button" className={b} disabled={busy} onClick={() => onChange(value - 1)} aria-label={value === 1 ? `Remove ${label}` : 'One fewer'}><Minus className="size-4" /></button>
      <span className="min-w-6 text-center font-bold tabular-nums" aria-live="polite">{value}</span>
      <button type="button" className={b} disabled={busy || value >= 20} onClick={() => onChange(value + 1)} aria-label="One more"><Plus className="size-4" /></button>
    </span>
  )
}

export const LoadError = ({ message, retry }: { message: string; retry: () => void }) => (
  <div role="alert" className="mx-auto max-w-md py-16 text-center">
    <p className="text-lg">{message}</p>
    <button type="button" className="btn btn-ink mt-5" onClick={retry}><RotateCw className="size-4" />Try again</button>
  </div>
)

export const SampleNote = ({ source }: { source?: string }) => source !== 'dev_seed' ? null : (
  <p className="text-base opacity-80">Sample catalogue: these restaurants are invented for development.</p>
)
