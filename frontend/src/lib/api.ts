const BASE = import.meta.env.VITE_API_URL ?? ''
const KEY = 'twiggy.token'

let token: string | null = null
try { token = localStorage.getItem(KEY) } catch { /* storage can be blocked */ }
let onUnauthorised: () => void = () => {}

export const getToken = () => token
export function setToken(t: string | null) {
  token = t
  try { if (t) localStorage.setItem(KEY, t); else localStorage.removeItem(KEY) } catch { /* keep it in memory */ }
}
export const whenUnauthorised = (f: () => void) => { onUnauthorised = f }

export class ApiError extends Error {
  constructor(public code: string, message: string, public status: number, public details: Record<string, unknown> = {}) { super(message) }
}

async function send(path: string, init: RequestInit = {}): Promise<Response> {
  let res: Response
  try {
    res = await fetch(BASE + path, {
      ...init,
      headers: { ...(init.body ? { 'Content-Type': 'application/json' } : {}), ...(token ? { Authorization: `Bearer ${token}` } : {}), ...init.headers },
    })
  } catch (e) {
    if (e instanceof DOMException && e.name === 'AbortError') throw e
    throw new ApiError('OFFLINE', "Can't reach Twiggy Genie. Check your connection and that the backend is running.", 0)
  }
  if (!res.ok) {
    const body = await res.json().catch(() => null)
    const err = body?.error
    // Without a message of our own, the answer came from the web server in front: the app behind it isn't running.
    if (!err && res.status >= 500) throw new ApiError('SERVER_DOWN', 'Twiggy Genie’s kitchen server isn’t answering. Nothing was saved. Please try again in a moment.', res.status)
    if (res.status === 401 && token) onUnauthorised()
    throw new ApiError(err?.code ?? 'HTTP_ERROR', err?.message ?? `The server answered with an error (${res.status}).`, res.status, err?.details)
  }
  return res
}

export async function api<T>(path: string, method = 'GET', body?: unknown, signal?: AbortSignal): Promise<T> {
  const res = await send(path, { method, body: body === undefined ? undefined : JSON.stringify(body), signal })
  return res.status === 204 ? (undefined as T) : res.json()
}

/** Server-Sent Events over fetch, because EventSource cannot send an Authorization header. */
export async function* stream(path: string, init: { method?: string; body?: unknown; signal?: AbortSignal } = {}): AsyncGenerator<{ event: string; data: any }> {
  const res = await send(path, { method: init.method ?? 'GET', body: init.body === undefined ? undefined : JSON.stringify(init.body), signal: init.signal })
  const reader = res.body!.pipeThrough(new TextDecoderStream()).getReader()
  let buf = ''
  try {
    for (;;) {
      const { done, value } = await reader.read()
      if (done) return
      buf += value
      let cut: number
      while ((cut = buf.indexOf('\n\n')) >= 0) {
        const block = buf.slice(0, cut)
        buf = buf.slice(cut + 2)
        let event = 'message', data = ''
        for (const line of block.split('\n')) {
          if (line.startsWith('event: ')) event = line.slice(7)
          else if (line.startsWith('data: ')) data += line.slice(6)
        }
        if (data) yield { event, data: JSON.parse(data) }
      }
    }
  } finally {
    reader.cancel().catch(() => {})
  }
}
