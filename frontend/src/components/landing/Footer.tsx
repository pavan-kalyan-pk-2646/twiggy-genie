import { Link } from 'react-router-dom'
import { useStore } from '../../lib/store'
import { Logo } from '../ui'

const env = import.meta.env
const CONTACT = env.VITE_CONTACT_EMAIL as string | undefined
const SOCIAL = ([['Instagram', env.VITE_INSTAGRAM_URL], ['X', env.VITE_X_URL], ['YouTube', env.VITE_YOUTUBE_URL]] as [string, string | undefined][]).filter(([, u]) => u?.startsWith('https://'))

/** Contact and social links appear once their addresses are set in frontend/.env. Until then nothing is shown, rather than dead links. */
export function Footer({ browse, inApp }: { browse: (cuisine: string) => void; inApp?: boolean }) {
  const user = useStore((s) => s.user), link = 'inline-flex min-h-10 items-center hover:text-gold'
  return (
    <footer className="relative border-t border-line bg-abyss">
      <div className="mx-auto grid max-w-[88rem] gap-10 px-5 py-12 sm:grid-cols-2 sm:px-10 lg:grid-cols-[1.6fr_1fr_1fr_1fr]">
        <div><Logo className="text-xl" /><p className="mt-6 max-w-[18ch] font-display text-2xl leading-snug">A world of flavour. A touch of magic.</p></div>
        <nav aria-label="Footer"><h2 className="font-sans! text-lg font-bold! text-gold">Explore</h2><ul className="mt-2">{inApp ? [['/menu', 'Menu'], ['/restaurants', 'Restaurants'], ['/restaurants?view=map', 'Map'], ['/genie', 'Ask Genie']].map(([h, t]) => <li key={h}><Link className={link} to={h!}>{t}</Link></li>) : [['#restaurants', 'Restaurants'], ['#feast', 'Dishes'], ['#how', 'How it works'], ['#genie', 'Genie']].map(([h, t]) => <li key={h}><a className={link} href={h}>{t}</a></li>)}</ul></nav>
        <div><h2 className="font-sans! text-lg font-bold! text-gold">Cuisines</h2><ul className="mt-2 grid grid-cols-2 gap-x-4">{['Biryani', 'North Indian', 'South Indian', 'Chinese', 'Street Food', 'Seafood', 'Healthy', 'Desserts'].map((c) => <li key={c}><button type="button" className={link} onClick={() => browse(c)}>{c}</button></li>)}</ul></div>
        <div><h2 className="font-sans! text-lg font-bold! text-gold">Account</h2><ul className="mt-2">
          {(user ? [['/home', 'Discover'], ['/orders', 'Your orders'], ['/favourites', 'Favourites'], ['/profile', 'Profile and addresses']] : [['/login', 'Sign in'], ['/register', 'Create account']]).map(([h, t]) => <li key={h}><Link className={link} to={h!}>{t}</Link></li>)}
          {CONTACT && <li><a className={link} href={`mailto:${CONTACT}`}>{CONTACT}</a></li>}{SOCIAL.map(([t, u]) => <li key={t}><a className={link} href={u} target="_blank" rel="noreferrer">{t}</a></li>)}</ul></div>
      </div>
      <p className="mx-auto max-w-[88rem] px-5 pb-24 text-oat sm:px-10 sm:pb-10">Payments and deliveries are simulated in this version. Food photographs show the kind of dish, not a restaurant’s own plate. <Link to="/photo-credits" className="underline underline-offset-4 hover:text-gold">Photo credits</Link></p>
    </footer>
  )
}
