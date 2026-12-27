import { ArrowUp } from 'lucide-react'
import { useState } from 'react'

const WISHES = ['Something spicy under ₹300', 'A quick vegetarian lunch', 'A vegetarian dinner under ₹350', 'Suggest a meal for two under ₹700']

/** Hands the visitor's words to the real assistant. Nothing here is a scripted reply. */
export function GenieSection({ ask }: { ask: (wish: string) => void }) {
  const [text, setText] = useState('')
  return (
    <section id="genie" className="brand scroll-mt-4 border-t border-line bg-cocoa" aria-label="Talk to the Genie">
      <div className="mx-auto grid max-w-[88rem] items-end gap-x-12 px-5 pt-12 sm:px-10 lg:grid-cols-[1fr_1.1fr] lg:pt-10">
        <div className="pb-14 lg:order-2 lg:self-center lg:pb-16">
          <h2 className="max-w-[14ch] text-3xl sm:text-4xl">Ask Genie</h2>
          <p className="mt-5 max-w-[34rem] text-lg text-oat sm:text-xl">Genie searches the real menus, respects your diet, allergies and budget, and shows you the bill. Nothing is ordered until you confirm it.</p>
          <form className="mt-8 flex max-w-xl gap-2" onSubmit={(e) => { e.preventDefault(); if (text.trim()) ask(text.trim()) }}>
            <label htmlFor="wish" className="sr-only">Your wish</label>
            <input id="wish" className="field min-h-14 text-lg" maxLength={500} placeholder="What do you crave?" value={text} onChange={(e) => setText(e.target.value)} />
            <button className="btn btn-gold min-h-14 w-14 px-0!" aria-label="Send your wish"><ArrowUp className="size-6" /></button>
          </form>
          <ul className="mt-6 flex max-w-xl flex-wrap gap-2">{WISHES.map((w) => <li key={w}><button type="button" className="chip" onClick={() => ask(w)}>{w}</button></li>)}</ul>
        </div>
        <img src="/brand/genie.webp" width={850} height={362} alt="The Genie, in a chef’s hat and red turban, holding up a golden dish" loading="lazy" className="mx-auto h-auto w-full rounded-t-2xl lg:mb-14 lg:rounded-2xl" />
      </div>
    </section>
  )
}
