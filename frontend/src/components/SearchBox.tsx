import { Search } from 'lucide-react'
import { useEffect, useId, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { api } from '../lib/api'
import type { Suggestion } from '../lib/types'

/** Search with live suggestions from the menus on sale. Arrow keys, Enter and Escape work as in any combo box. */
export function SearchBox({ value = '', onSearch, className = '' }: { value?: string; onSearch: (q: string) => void; className?: string }) {
  const [text, setText] = useState(value), [items, setItems] = useState<Suggestion[]>([]), [at, setAt] = useState(-1), [open, setOpen] = useState(false), id = useId(), nav = useNavigate(), typed = useRef(false)
  useEffect(() => { setText(value); typed.current = false }, [value])
  useEffect(() => {
    if (text.trim().length < 2) { setItems([]); return }
    if (!typed.current) return
    let live = true
    const t = setTimeout(() => void api<Suggestion[]>(`/api/suggest?q=${encodeURIComponent(text.trim())}`).then((x) => { if (live) { setItems(x); setAt(-1); setOpen(true) } }, () => {}), 180)
    return () => { live = false; clearTimeout(t) }
  }, [text])
  const go = (s?: Suggestion) => {
    setOpen(false); typed.current = false
    const q = s?.type === 'dish' || s?.type === 'recent' ? s.text : text.trim()
    if ((!s || s.type === 'dish' || s.type === 'recent') && q.length > 1) void api('/api/me/searches', 'PUT', { text: q }).catch(() => {})
    if (!s) onSearch(text.trim())
    else if (s.type === 'restaurant') nav(`/restaurants/${s.restaurant_id}`)
    else if (s.type === 'section') nav(`/menu?section=${s.key}`)
    else { setText(s.text); onSearch(s.text) }
  }
  const show = open && items.length > 0
  return (
    <form role="search" className={`relative ${className}`} onSubmit={(e) => { e.preventDefault(); go(items[at]) }} onBlur={(e) => { if (!e.currentTarget.contains(e.relatedTarget)) setOpen(false) }}>
      <Search className="pointer-events-none absolute left-4 top-1/2 size-5 -translate-y-1/2 opacity-75" aria-hidden="true" />
      <input type="search" className="field min-h-13 pl-12 text-lg" placeholder="Search for a dish or restaurant" aria-label="Search for a dish or restaurant" role="combobox" aria-expanded={show} aria-controls={id} aria-autocomplete="list" aria-activedescendant={at >= 0 ? `${id}-${at}` : undefined}
        value={text} onChange={(e) => { typed.current = true; setText(e.target.value) }} onFocus={() => { setOpen(true); if (text.trim().length < 2) void api<string[]>('/api/me/searches').then((x) => { setItems(x.map((t) => ({ type: 'recent', text: t }))); setAt(-1) }, () => {}) }}
        onKeyDown={(e) => { if (!show) return; if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { e.preventDefault(); setAt((at + (e.key === 'ArrowDown' ? 1 : -1) + items.length + 1) % (items.length + 1) === items.length ? -1 : (at + (e.key === 'ArrowDown' ? 1 : -1) + items.length + 1) % (items.length + 1)) } if (e.key === 'Escape') setOpen(false) }} />
      {show && <ul id={id} role="listbox" className="absolute inset-x-0 top-full z-40 mt-2 overflow-hidden rounded-xl bg-plum py-1.5 shadow-plate ring-1 ring-line">
        {items.map((s, i) => <li key={i} id={`${id}-${i}`} role="option" aria-selected={i === at}><button type="button" tabIndex={-1} onMouseEnter={() => setAt(i)} onClick={() => go(s)} className={`flex w-full items-baseline justify-between gap-4 px-4 py-2.5 text-left ${i === at ? 'bg-white/12' : ''}`}><span className="font-semibold">{s.text}</span><span className="text-base text-oat">{s.type === 'recent' ? 'Recent' : s.type === 'dish' ? 'Dish' : s.type === 'section' ? 'Category' : 'Restaurant'}</span></button></li>)}
        {items[0]?.type === 'recent' && <li role="none" className="border-t border-line"><button type="button" tabIndex={-1} className="w-full px-4 py-2.5 text-left font-semibold text-gold" onClick={() => { setItems([]); void api('/api/me/searches', 'DELETE').catch(() => {}) }}>Clear recent searches</button></li>}
      </ul>}
    </form>
  )
}
