import { useCallback, useEffect, useRef, useState } from 'react'

/** What the browser heard. `sure` is false when it was unsure or cut off: then the words wait in the box for the customer to check. */
export interface Heard { text: string; final: boolean; sure: boolean }

const SURE = 0.55
const WHY: Record<string, string> = {
  'not-allowed': 'The microphone is blocked. Allow it from the icon beside the web address, or type instead.',
  'service-not-allowed': 'This browser doesn’t allow speech recognition here. You can type instead.',
  'audio-capture': 'No microphone was found. Connect one, or type instead.',
  network: 'Speech recognition needs an internet connection and couldn’t reach its service. You can type instead.',
  'no-speech': 'I didn’t hear anything. Press the microphone and try again, or type.',
  'language-not-supported': 'This browser can’t recognise Indian English speech. You can type instead.',
}
export const UNSUPPORTED = 'This browser can’t turn speech into text. Use Chrome, Edge or Safari, or type instead.'

/** Numbers that sound like small words: "add to biryanis" is "add 2 biryanis". The corrected text is what the customer sees and what is sent. */
export const tidy = (text: string) => text.replace(/\s+/g, ' ').trim()
  .replace(/\b(add|order|get|get me|want|need|and|remove)\s+(to|too|for)\s+(?!many\b|much\b|spicy\b|hot\b|my\b|the\b|our\b|your\b|a\b|an\b|it\b|this\b|that\b|me\b|us\b|cart\b|basket\b|order\b|go\b|eat\b|have\b|see\b|under\b|less\b|\d|one\b|two\b|three\b|four\b|five\b|dinner\b|lunch\b|breakfast\b|delivery\b)/gi, (_, verb: string, w: string) => `${verb} ${/^f/i.test(w) ? 4 : 2} `)

/** Speech to text in the browser itself, so there is no key and no cost. The words go to Genie by the same route as typed ones.
 *  Chrome and Edge send the audio to their maker's speech service to transcribe it; this app never receives or stores it. */
export function useVoice(onHeard: (h: Heard) => void) {
  const W = window as any, SR = W.SpeechRecognition ?? W.webkitSpeechRecognition
  const rec = useRef<any>(null), cb = useRef(onHeard)
  cb.current = onHeard
  const [on, setOn] = useState(false), [error, setError] = useState('')
  useEffect(() => () => { const r = rec.current; rec.current = null; r?.abort() }, [])
  const toggle = useCallback(() => {
    if (rec.current) { rec.current.stop(); return }
    setError('')
    if (!SR) { setError(UNSUPPORTED); return }
    const r = new SR()
    let heard = '', done = false, failed = false
    r.lang = 'en-IN'; r.interimResults = true; r.continuous = false; r.maxAlternatives = 1
    r.onresult = (e: any) => {
      const all = Array.from(e.results as any[]), end = all.at(-1)!
      heard = tidy(all.map((x) => x[0].transcript).join(' '))
      if (!heard || done) return
      done = !!end.isFinal
      const c = Math.min(...all.map((x) => x[0].confidence || 1)) // 0 means the browser gives no figure
      cb.current({ text: heard, final: done, sure: done && c >= SURE })
    }
    r.onerror = (e: any) => { if (e.error === 'aborted') { failed = true; return } failed = true; setError(WHY[e.error] ?? 'Voice input stopped working. You can type instead.') }
    r.onend = () => {
      if (rec.current !== r) return // the page was left
      rec.current = null; setOn(false)
      if (done || failed) return
      if (heard) cb.current({ text: heard, final: true, sure: false })
      else setError(WHY['no-speech']!)
    }
    rec.current = r; setOn(true)
    try { r.start() } catch { rec.current = null; setOn(false); setError('Voice input couldn’t start. You can type instead.') }
  }, [SR])
  return { supported: !!SR, on, toggle, error }
}

export const canSpeak = typeof window !== 'undefined' && 'speechSynthesis' in window
export function speak(text: string, onEnd: () => void) {
  speechSynthesis.cancel()
  const u = new SpeechSynthesisUtterance(text.replace(/\*\*/g, '').replace(/₹\s?/g, 'rupees '))
  u.lang = 'en-IN'
  u.voice = speechSynthesis.getVoices().find((v) => v.lang === 'en-IN') ?? null
  u.onend = u.onerror = onEnd
  speechSynthesis.speak(u)
}
