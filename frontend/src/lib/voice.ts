import { useCallback, useEffect, useRef, useState } from 'react'

/** Browser speech, where the browser has it. Chrome sends microphone audio to Google to transcribe it. */
export function useVoice(onText: (t: string, final: boolean) => void) {
  const W = window as any
  const SR = W.SpeechRecognition ?? W.webkitSpeechRecognition
  const rec = useRef<any>(null)
  const cb = useRef(onText)
  cb.current = onText
  const [on, setOn] = useState(false)
  const [error, setError] = useState('')
  useEffect(() => () => rec.current?.abort(), [])
  const toggle = useCallback(() => {
    if (rec.current) { rec.current.stop(); return }
    const r = new SR()
    r.lang = 'en-IN'; r.interimResults = true
    r.onresult = (e: any) => cb.current(Array.from(e.results as any[]).map((x) => x[0].transcript).join(''), e.results[e.results.length - 1].isFinal)
    r.onerror = (e: any) => { if (e.error !== 'aborted' && e.error !== 'no-speech') setError(e.error === 'not-allowed' ? 'Allow the microphone in your browser to talk to Genie.' : 'Voice input stopped working. You can type instead.') }
    r.onend = () => { rec.current = null; setOn(false) }
    rec.current = r
    setError(''); setOn(true); r.start()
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
