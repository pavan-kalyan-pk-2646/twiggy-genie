import { useEffect, useState } from 'react'
import { rupees } from '../lib/format'
import type { Totals } from '../lib/types'

export function TotalsList({ t }: { t: Totals }) {
  return (
    <dl className="space-y-1.5">
      {([['Dishes', t.subtotal], ['Packaging', t.packaging_fee], ['Delivery', t.delivery_fee], ['Tax (5%)', t.tax]] as const).map(([k, v]) => <div key={k} className="flex justify-between"><dt>{k}</dt><dd className="tabular-nums">{rupees(v)}</dd></div>)}
      <div className="flex items-baseline justify-between border-t-2 border-current pt-2"><dt className="text-lg font-bold">Total to pay</dt><dd className="font-display text-3xl tabular-nums">{rupees(t.total)}</dd></div>
    </dl>
  )
}

export function useCountdown(iso: string) {
  const left = () => Math.max(0, Math.round((new Date(iso).getTime() - Date.now()) / 1000))
  const [s, setS] = useState(left)
  useEffect(() => { setS(left()); const t = setInterval(() => setS(left()), 1000); return () => clearInterval(t) }, [iso]) // eslint-disable-line react-hooks/exhaustive-deps
  return s
}
