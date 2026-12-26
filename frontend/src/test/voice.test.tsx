import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { useChat } from '../lib/chat'
import { useStore } from '../lib/store'
import { tidy } from '../lib/voice'
import Genie from '../pages/Genie'

/** Stands in for the browser's recogniser. The tests decide what it hears; everything after that is the real page and the real chat code. */
class Recogniser {
  static last: Recogniser
  onresult: any; onerror: any; onend: any; lang = ''; started = 0
  constructor() { Recogniser.last = this }
  start() { this.started++ }
  stop() { this.onend?.() }
  abort() { this.onend?.() }
  hear(transcript: string, isFinal = true, confidence = 0.92) { act(() => this.onresult({ results: [Object.assign([{ transcript, confidence }], { isFinal })] })) }
  fail(error: string) { act(() => { this.onerror({ error }); this.onend() }) }
  end() { act(() => this.onend()) }
}
const send = vi.fn(async () => 'Done')
const mic = () => screen.getByRole('button', { name: /speak instead of typing|stop listening/i })
const box = () => screen.getByLabelText('Message Genie') as HTMLTextAreaElement

beforeEach(() => {
  send.mockClear()
  ;(window as any).webkitSpeechRecognition = Recogniser
  vi.stubGlobal('fetch', vi.fn(async () => new Response('{}', { status: 200, headers: { 'Content-Type': 'application/json' } })))
  Element.prototype.scrollTo = (() => {}) as any
  useStore.setState({ user: { id: 'u1', full_name: 'Asha', city: 'Hyderabad', diet: 'nonveg', allergens: [], addresses: [] } as any, cart: null })
  useChat.setState({ send, messages: [], busy: false, owner: 'u1' } as any)
  render(<MemoryRouter><Genie /></MemoryRouter>)
})

describe('voice', () => {
  it('shows the words as they are heard, then sends them to Genie by the same route as typing', async () => {
    fireEvent.click(mic())
    expect(Recogniser.last.started).toBe(1)
    expect(Recogniser.last.lang).toBe('en-IN')
    Recogniser.last.hear('find chicken', false)
    expect(box().value).toBe('find chicken')
    expect(send).not.toHaveBeenCalled()
    Recogniser.last.hear('find chicken biryani under 300 rupees')
    await waitFor(() => expect(send).toHaveBeenCalledWith('find chicken biryani under 300 rupees', undefined))
    expect(send).toHaveBeenCalledTimes(1)
  })
  it('keeps every dish and number of a longer request', async () => {
    fireEvent.click(mic())
    Recogniser.last.hear('add to chicken biryanis one paneer butter masala and three Coke')
    await waitFor(() => expect(send).toHaveBeenCalledWith('add 2 chicken biryanis one paneer butter masala and three Coke', undefined))
  })
  it('asks the customer to check speech it was unsure about, and does not send it', () => {
    fireEvent.click(mic())
    Recogniser.last.hear('add too many things', true, 0.2)
    Recogniser.last.end()
    expect(send).not.toHaveBeenCalled()
    expect(box().value).toBe('add too many things')
    expect(screen.getByText(/not sure I heard that right/i)).toBeInTheDocument()
  })
  it('does the same when speech is cut off part-way', () => {
    fireEvent.click(mic())
    Recogniser.last.hear('track my', false)
    Recogniser.last.end()
    expect(send).not.toHaveBeenCalled()
    expect(box().value).toBe('track my')
    expect(screen.getByText(/not sure I heard that right/i)).toBeInTheDocument()
  })
  it.each([['not-allowed', /microphone is blocked/i], ['audio-capture', /no microphone was found/i], ['network', /internet connection/i], ['no-speech', /didn’t hear anything/i]])('explains %s and leaves typing available', async (code, message) => {
    fireEvent.click(mic())
    Recogniser.last.fail(code)
    expect(screen.getByText(message)).toBeInTheDocument()
    expect(send).not.toHaveBeenCalled()
    fireEvent.change(box(), { target: { value: 'masala dosa' } })
    fireEvent.click(screen.getByRole('button', { name: 'Send' }))
    await waitFor(() => expect(send).toHaveBeenCalledWith('masala dosa', undefined))
  })
  it('says so when nothing was heard at all', () => {
    fireEvent.click(mic())
    Recogniser.last.end()
    expect(screen.getByText(/didn’t hear anything/i)).toBeInTheDocument()
  })
})

it('explains a browser without speech recognition instead of hiding the button', () => {
  delete (window as any).webkitSpeechRecognition
  document.body.innerHTML = ''
  render(<MemoryRouter><Genie /></MemoryRouter>)
  fireEvent.click(mic())
  expect(screen.getByText(/can’t turn speech into text/i)).toBeInTheDocument()
})

it('reads numbers that sound like small words, and leaves real small words alone', () => {
  expect(tidy('add to biryanis and one coke')).toBe('add 2 biryanis and one coke')
  expect(tidy('order for masala dosa')).toBe('order 4 masala dosa')
  for (const t of ['add to my cart', 'I want to eat dosa', 'order for two', 'add it to the cart', 'order for dinner']) expect(tidy(t)).toBe(t)
})
