import { Eye, EyeOff } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { Link, Navigate, useLocation, useNavigate } from 'react-router-dom'
import { DishPhoto } from '../components/DishPhoto'
import { Logo } from '../components/ui'
import { CITIES, useTitle } from '../lib/format'
import { useStore } from '../lib/store'

export default function Auth({ kind }: { kind: 'login' | 'register' }) {
  const isNew = kind === 'register'
  useTitle(isNew ? 'Create account' : 'Sign in')
  const { user, booted, signIn } = useStore()
  const nav = useNavigate()
  const { from, ask } = (useLocation().state as { from?: string; ask?: string } | null) ?? {}
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [show, setShow] = useState(false)
  if (booted && user && !busy) return <Navigate to={from ?? '/home'} replace state={ask ? { ask } : null} />

  const submit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault()
    const f = Object.fromEntries(new FormData(e.currentTarget)) as Record<string, string>
    setBusy(true); setError('')
    try {
      await signIn(kind, f)
      nav(isNew ? '/preferences' : from ?? '/home', { replace: true, state: isNew ? { first: true, from, ask } : ask ? { ask } : null })
    } catch (err) { setError((err as Error).message); setBusy(false) }
  }
  return (
    <div className="night grid min-h-dvh lg:grid-cols-[1.1fr_1fr]">
      <div className="relative hidden overflow-hidden lg:block">
        <DishPhoto large eager name="Hyderabadi Chicken Biryani" className="absolute inset-0 size-full" />
        <div className="absolute inset-0 bg-gradient-to-t from-midnight via-midnight/20 to-transparent" />
        <p className="absolute inset-x-12 bottom-12 font-display text-4xl">A world of flavour. A touch of magic.</p>
      </div>
      <div className="paper flex flex-col px-6 py-8 sm:px-14">
        <Link to="/" className="w-fit text-ink" aria-label="Twiggy Genie front page"><Logo /></Link>
        <form onSubmit={submit} className="m-auto w-full max-w-md py-10">
          <h1 className="text-5xl">{isNew ? 'Create your account' : 'Welcome back'}</h1>
          <div className="mt-8 space-y-5">
            {isNew && <label className="block font-semibold">Your name<input className="field mt-1.5" name="full_name" autoComplete="name" required maxLength={120} /></label>}
            <label className="block font-semibold">Email<input className="field mt-1.5" name="email" type="email" autoComplete="email" required /></label>
            <div>
              <label className="font-semibold" htmlFor="pw">Password</label>
              <span className="relative mt-1.5 block">
                <input id="pw" className="field pr-14" name="password" type={show ? 'text' : 'password'} autoComplete={isNew ? 'new-password' : 'current-password'} required minLength={isNew ? 8 : 1} aria-describedby={isNew ? 'pwh' : undefined} />
                <button type="button" className="absolute inset-y-0 right-1 grid w-12 place-items-center" onClick={() => setShow(!show)} aria-label={show ? 'Hide password' : 'Show password'}>{show ? <EyeOff className="size-5" /> : <Eye className="size-5" />}</button>
              </span>
              {isNew && <p id="pwh" className="mt-1">At least 8 characters.</p>}
            </div>
            {isNew && <label className="block font-semibold">City<select className="field mt-1.5" name="city" defaultValue="Hyderabad">{CITIES.map((c) => <option key={c}>{c}</option>)}</select></label>}
          </div>
          {error && <p role="alert" className="mt-5 rounded-lg bg-chilli/12 px-4 py-3 font-semibold text-chilli">{error}</p>}
          <button className="btn btn-ink mt-7 w-full" disabled={busy}>{busy ? 'One moment' : isNew ? 'Create account' : 'Sign in'}</button>
          <p className="mt-6 text-center text-lg">{isNew ? 'Already have an account?' : 'New here?'}{' '}
            <Link className="font-bold text-violet underline underline-offset-4" to={isNew ? '/login' : '/register'} state={{ from, ask }}>{isNew ? 'Sign in' : 'Create an account'}</Link></p>
        </form>
      </div>
    </div>
  )
}
