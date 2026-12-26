import { ArrowUp, History, Mic, MicOff, Plus, ShoppingBag, Square, Trash2, Users, Volume2, VolumeX } from 'lucide-react'
import { useCallback, useEffect, useRef, useState, type FormEvent } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import { CartDrawer, CartPanel } from '../components/CartPanel'
import { GroupForm } from '../components/GroupPlanner'
import { Message } from '../components/chat'
import { api } from '../lib/api'
import { useChat } from '../lib/chat'
import { rupees, useMedia, useTitle } from '../lib/format'
import { useStore } from '../lib/store'
import { canSpeak, speak, useVoice } from '../lib/voice'

const IDEAS = ['A burger, fries and a cold coffee under ₹500', 'Suggest some spicy Chinese food', 'Something crispy and cheesy', 'Repeat my last order', 'Where is my order?']

export default function GeniePage() {
  useTitle('Genie')
  const user = useStore((s) => s.user)!
  const count = useStore((s) => s.cart?.item_count ?? 0)
  const total = useStore((s) => s.cart?.totals.total ?? 0)
  const say = useStore((s) => s.say)
  const { messages, busy, send, open, resume, stop, id } = useChat()
  const nav = useNavigate(), { state } = useLocation()
  const wide = useMedia('(min-width: 1024px)')
  const [text, setText] = useState('')
  const [voiceOut, setVoiceOut] = useState(false)
  const [group, setGroup] = useState(false)
  const [cartOpen, setCartOpen] = useState(false)
  const [past, setPast] = useState<{ id: string; title: string }[] | null>(null)
  const [status, setStatus] = useState<{ note: string } | null>(null)
  const list = useRef<HTMLDivElement>(null), input = useRef<HTMLTextAreaElement>(null)
  const loud = useRef(voiceOut)
  loud.current = voiceOut

  const ask = useCallback(async (t: string, confirm?: string) => {
    if (!t.trim() || useChat.getState().busy) return
    setText(''); setCheck(false); setCartOpen(false)
    if (canSpeak) speechSynthesis.cancel()
    const reply = await send(t.trim(), confirm)
    if (reply && loud.current && canSpeak) speak(reply, () => {})
  }, [send])
  const askText = useCallback((t: string) => void ask(t), [ask])
  const [check, setCheck] = useState(false)
  /** Clear speech is sent like typed text. Unclear speech stays in the box, and the customer decides. */
  const voice = useVoice(({ text: t, final, sure }) => { setText(t); setCheck(final && !sure); if (!final) return; if (sure) void ask(t); else input.current?.focus() })
  const closeCart = useCallback(() => setCartOpen(false), [])

  useEffect(() => { void api<{ note: string }>('/api/genie/status').then(setStatus, () => {}) }, [])
  useEffect(() => () => { if (canSpeak) speechSynthesis.cancel() }, [])
  const first = useRef(true)
  useEffect(() => {
    if (!first.current) return
    first.current = false
    const wish = (state as { ask?: string } | null)?.ask
    void resume(user.id).then(() => { if (wish) { nav('.', { replace: true, state: null }); void ask(wish) } })
  }, [resume, user.id, state, nav, ask])
  useEffect(() => { const el = list.current; if (el) el.scrollTo({ top: el.scrollHeight, behavior: 'instant' }) }, [messages, busy])

  const submit = (e?: FormEvent) => { e?.preventDefault(); void ask(text) }
  const icon = 'grid size-11 shrink-0 place-items-center rounded-lg hover:bg-white/12'

  return (
    <div className="relative flex h-[calc(100dvh-4.5rem)] min-h-[34rem] flex-col overflow-hidden lg:flex-row">
      <h1 className="sr-only">Genie</h1>
      <section aria-label="Chat with Genie" className="relative flex min-h-0 min-w-0 flex-1 flex-col">
            <div className="flex items-center gap-1 border-b border-line px-3 py-1.5">
              <p className="mr-auto flex items-center gap-3 pl-1 text-xl font-bold"><img src="/brand/face.webp" width={160} height={160} alt="" className="size-11 rounded-full ring-1 ring-gold" />Genie</p>
              {canSpeak && <button type="button" className={icon} aria-pressed={voiceOut} aria-label={voiceOut ? 'Turn off spoken replies' : 'Speak replies aloud'} onClick={() => { if (voiceOut) { speechSynthesis.cancel() } setVoiceOut(!voiceOut) }}>{voiceOut ? <Volume2 className="size-5 text-gold" /> : <VolumeX className="size-5" />}</button>}
              <button type="button" className={icon} aria-label="Plan a meal for a group" title="Plan a meal for a group" aria-expanded={group} onClick={() => setGroup(!group)}><Users className="size-5" /></button>
              <button type="button" className={icon} aria-label="Earlier chats" aria-expanded={!!past} onClick={() => (past ? setPast(null) : void api<{ id: string; title: string }[]>('/api/genie/conversations').then(setPast, (e: Error) => say(e.message, true)))}><History className="size-5" /></button>
              <button type="button" className={icon} aria-label="New chat" disabled={busy} onClick={() => { void open(null); setPast(null); input.current?.focus() }}><Plus className="size-5" /></button>
              <button type="button" className={`${icon} relative xl:hidden`} aria-label={`Show cart, ${count} items`} onClick={() => setCartOpen(true)}><ShoppingBag className="size-5" />{count > 0 && <span className="absolute right-0.5 top-0.5 grid min-w-5 place-items-center rounded-full bg-gold px-1 text-base font-bold leading-5 text-midnight">{count}</span>}</button>
            </div>
            {past && (
              <div className="absolute inset-x-3 top-14 z-20 max-h-80 overflow-y-auto rounded-2xl bg-plum p-2 shadow-plate ring-1 ring-line">
                {past.length ? past.map((p) => (
                  <div key={p.id} className="flex items-center"><button type="button" disabled={busy} className={`min-w-0 flex-1 truncate rounded-lg px-3 py-2.5 text-left hover:bg-white/10 ${p.id === id ? 'font-bold text-gold' : ''}`} onClick={() => void open(p.id).then(() => setPast(null), (e: Error) => say(e.message, true))}>{p.title}</button>
                    <button type="button" className={icon} aria-label={`Delete chat: ${p.title}`} onClick={() => void api(`/api/genie/conversations/${p.id}`, 'DELETE').then(() => { setPast(past.filter((x) => x.id !== p.id)); if (p.id === id) void open(null) }, (e: Error) => say(e.message, true))}><Trash2 className="size-4" /></button></div>
                )) : <p className="p-3">No earlier chats.</p>}
              </div>
            )}
            <div ref={list} className="min-h-0 flex-1 overflow-y-auto px-4 py-5 sm:px-6"><div className="mx-auto h-full max-w-3xl">
              {!messages.length ? (
                <div className="flex min-h-full flex-col justify-center">
                  <img src="/brand/genie.webp" width={850} height={362} alt="" className="mb-6 h-56 w-auto max-w-full self-start rounded-xl object-contain max-sm:h-auto" />
                  <p className="text-3xl font-bold leading-tight">Your wish, {user.full_name.split(' ')[0] || 'friend'}?</p>
                  <p className="mt-2 text-xl leading-snug text-oat">Tell me a craving, a budget, or how fast you want it. I’ll show you the bill before anything is ordered.</p>
                  <div className="mt-6 flex flex-wrap gap-2"><button type="button" className="chip" onClick={() => setGroup(true)}><Users className="size-4 text-gold" />Feed a group</button>{IDEAS.map((i) => <button key={i} type="button" className="chip h-auto! whitespace-normal! text-left" onClick={() => void ask(i)}>{i}</button>)}</div>
                  {status?.note && <p className="mt-6 text-oat">Genie is running without a language model, so plain requests work best.</p>}
                </div>
              ) : <ul className="space-y-6">{messages.map((m, i) => <Message key={m.id} m={m} ask={askText} busy={busy} current={i === messages.length - 1} />)}</ul>}
            </div></div>
            {group && <div className="px-3 pt-3"><GroupForm ask={askText} busy={busy} close={() => setGroup(false)} /></div>}
            <form onSubmit={submit} className="border-t border-line p-3 pb-[max(0.75rem,env(safe-area-inset-bottom))]">
              <p role="status" className={`px-2 text-base ${voice.on || check || voice.error ? 'pb-2' : ''} ${voice.error ? 'text-coral' : 'text-gold'}`}>{voice.on ? (text ? 'Listening. Your words appear below.' : 'Listening. Say what you’d like, or press the microphone to stop.') : voice.error || (check ? 'I’m not sure I heard that right. Check the words, then press send.' : '')}</p>
              <div className="flex items-end gap-1.5 rounded-2xl bg-white/10 p-1.5 ring-1 ring-line focus-within:ring-2 focus-within:ring-gold">
                <label htmlFor="ask" className="sr-only">Message Genie</label>
                <textarea id="ask" ref={input} rows={1} value={text} maxLength={1000} onChange={(e) => setText(e.target.value)}
                  onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); submit() } }}
                  placeholder={voice.on ? 'Listening…' : 'What would you like to eat?'} className="field-sizing-content max-h-32 min-h-11 flex-1 resize-none bg-transparent px-3 py-2 text-lg outline-none placeholder:text-oat" />
                {<button type="button" title={voice.supported ? undefined : 'Voice input is not available in this browser'} className={`${icon} ${voice.supported ? '' : 'opacity-60'} ${voice.on ? 'bg-coral text-midnight hover:bg-coral' : ''}`} onClick={voice.toggle} disabled={busy} aria-pressed={voice.on} aria-label={voice.on ? 'Stop listening' : 'Speak instead of typing'}>{voice.on ? <MicOff className="size-5" /> : <Mic className="size-5" />}</button>}
                {busy ? <button type="button" className={`${icon} bg-white/18`} onClick={stop} aria-label="Stop"><Square className="size-4 fill-current" /></button>
                  : <button className={`${icon} bg-violet text-ivory hover:bg-violet hover:brightness-110 disabled:opacity-50`} disabled={!text.trim()} aria-label="Send"><ArrowUp className="size-5" strokeWidth={2.6} /></button>}
              </div>
            </form>
            {!wide && count > 0 && !cartOpen && <button type="button" onClick={() => setCartOpen(true)} className="flex min-h-12 items-center justify-between bg-violet px-5 font-bold text-ivory"><span>{count} {count === 1 ? 'item' : 'items'} in cart</span><span>{rupees(total)}</span></button>}
          </section>

      <aside className="hidden w-88 shrink-0 xl:block"><CartPanel /></aside>
      <CartDrawer open={cartOpen} close={closeCart} />
    </div>
  )
}
