import { Link } from 'react-router-dom'
import { LoadError, Logo } from '../components/ui'
import { useLoad, useTitle } from '../lib/format'

interface Credit { dish: string; image: string; thumbnail: string; author?: string; license?: string; license_url?: string; source?: string }

/** Who took each photograph and on what terms. The licences ask for this. */
export default function PhotoCredits() {
  useTitle('Photo credits')
  const res = useLoad(async () => { const r = await fetch('/images/food/manifest.json'); if (!r.ok) throw new Error('The list of credits didn’t load.'); return ((await r.json()) as { images: Credit[] }).images }, [])
  return (
    <main className="night min-h-dvh px-5 py-8 sm:px-10"><div className="mx-auto max-w-5xl">
      <Link to="/" aria-label="Twiggy Genie front page"><Logo /></Link><h1 className="mt-8 text-3xl sm:text-5xl">Photo credits</h1><p className="mt-3 max-w-[60ch] text-lg text-oat">Each photograph shows the kind of dish, not a restaurant’s own plate. They were cropped and resized.</p>
      {res.error ? <LoadError message={res.error} retry={res.reload} /> : <ul className="mt-8 grid gap-4 sm:grid-cols-2">{res.data?.map((c) => <li key={c.dish} className="flex gap-4 rounded-xl bg-plum p-3 ring-1 ring-line"><img src={c.thumbnail} alt="" loading="lazy" className="h-20 w-28 shrink-0 rounded-lg object-cover" /><p className="min-w-0"><span className="block font-bold">{c.dish}</span>{c.source ? <><a href={c.source} target="_blank" rel="noreferrer" className="block truncate text-gold underline underline-offset-4">{c.author || 'Author on the photo’s page'}</a>{c.license_url ? <a href={c.license_url} target="_blank" rel="noreferrer" className="text-oat underline underline-offset-4">{c.license}</a> : <span className="text-oat">{c.license}</span>}</> : <span className="text-oat">AI-generated for this project</span>}</p></li>)}</ul>}
    </div></main>
  )
}
