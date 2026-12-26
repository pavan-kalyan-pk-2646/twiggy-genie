import { Banknote, Check, CreditCard, Landmark, LoaderCircle, Lock, Smartphone, Wallet } from 'lucide-react'
import { useEffect, useState } from 'react'
import { rupees } from '../lib/format'

export type PayMethod = 'upi' | 'card' | 'netbanking' | 'wallet' | 'cod'
const METHODS: [PayMethod, string, string, typeof Check][] = [
  ['upi', 'UPI', 'Pay from any UPI app', Smartphone], ['card', 'Credit or debit card', 'Demo card ending 4242', CreditCard], ['netbanking', 'Net banking', 'All major banks', Landmark],
  ['wallet', 'Wallet', 'Demo balance ₹5,000', Wallet], ['cod', 'Cash on delivery', 'Pay when your food arrives', Banknote],
]
const DETAIL: Record<Exclude<PayMethod, 'cod'>, [string, string]> = { upi: ['UPI ID', 'demo@upi'], card: ['Card', '•••• •••• •••• 4242'], netbanking: ['Bank', 'Demo Bank, account ending 0000'], wallet: ['Wallet', 'Demo wallet, balance ₹5,000'] }

/** "Pay with": the choice before an order is placed. */
export function PayWith({ value, onChange, disabled }: { value: PayMethod; onChange: (m: PayMethod) => void; disabled?: boolean }) {
  return (
    <fieldset disabled={disabled}>
      <legend className="mb-2 text-xl font-bold">Pay with</legend>
      <div className="grid gap-2 sm:grid-cols-2">
        {METHODS.map(([k, name, note, Icon]) => (
          <label key={k} className={`flex min-h-14 cursor-pointer items-center gap-3 rounded-xl px-4 py-2 ring-1 has-focus-visible:outline-3 has-focus-visible:outline-gold ${value === k ? 'bg-gold/12 ring-gold' : 'ring-line hover:bg-white/5'}`}>
            <Icon className={`size-5 shrink-0 ${value === k ? 'text-gold' : 'text-oat'}`} aria-hidden="true" />
            <span className="min-w-0 flex-1 leading-tight"><span className="block font-semibold">{name}</span><span className="text-base text-oat">{note}</span></span>
            <input type="radio" name="pay" value={k} checked={value === k} onChange={() => onChange(k)} aria-label={name} className="size-5 shrink-0 accent-gold" />
          </label>
        ))}
      </div>
      <p className="mt-2 text-base text-oat">Demo payments. No real money is taken and no card or bank details are asked for.</p>
    </fieldset>
  )
}

/** The demo payment step. It asks for nothing and charges nothing; when it finishes, the order is placed. */
export function PaySheet({ method, amount, to, pay, cancel }: { method: Exclude<PayMethod, 'cod'>; amount: number; to: string; pay: () => void; cancel: () => void }) {
  const [step, setStep] = useState<'ask' | 'busy' | 'paid'>('ask'), name = METHODS.find(([k]) => k === method)![1], [label, value] = DETAIL[method]
  useEffect(() => {
    if (step === 'ask') return
    const t = setTimeout(() => (step === 'busy' ? setStep('paid') : pay()), step === 'busy' ? 1400 : 700)
    return () => clearTimeout(t)
    // `pay` runs once, when the tick has been seen.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [step])
  return (
    <section aria-label="Demo payment" className="mx-auto w-full max-w-md px-6 py-10">
      <div className="overflow-hidden rounded-2xl bg-plum ring-1 ring-line">
        <div className="flex items-center justify-between gap-4 border-b border-line bg-abyss px-5 py-4"><span className="min-w-0"><span className="block truncate font-bold">{to}</span><span className="text-base text-oat">through Twiggy Genie</span></span><span className="text-3xl font-bold tabular-nums text-gold">{rupees(amount)}</span></div>
        <div className="p-5" role="status">
          {step === 'ask' ? <dl className="space-y-2"><div className="flex justify-between gap-4"><dt className="text-oat">Paying by</dt><dd className="font-semibold">{name}</dd></div><div className="flex justify-between gap-4"><dt className="text-oat">{label}</dt><dd className="text-right font-semibold">{value}</dd></div></dl>
            : step === 'busy' ? <p className="flex items-center gap-3 py-2 text-lg font-semibold"><LoaderCircle className="size-6 animate-spin text-gold" />Processing your payment</p>
              : <p className="flex items-center gap-3 py-2 text-lg font-semibold"><span className="grid size-8 place-items-center rounded-full bg-gold text-midnight"><Check className="size-5" strokeWidth={3} /></span>Payment successful. Placing your order</p>}
        </div>
        {step === 'ask' && <div className="grid gap-2 px-5 pb-5"><button type="button" autoFocus className="btn btn-gold min-h-14 text-lg" onClick={() => setStep('busy')}>Pay {rupees(amount)}</button><button type="button" className="btn btn-glass" onClick={cancel}>Choose another way to pay</button></div>}
      </div>
      <p className="mt-4 flex items-center justify-center gap-2 text-center text-base text-oat"><Lock className="size-4 shrink-0" />This is a demo. No real money is taken.</p>
    </section>
  )
}
