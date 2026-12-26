import '@testing-library/jest-dom/vitest'
import { cleanup, configure } from '@testing-library/react'
import { afterEach, vi } from 'vitest'

// The background fetch of the other pages would outlive the test that started it.
vi.mock('../lib/page', async (original) => ({ ...(await original<typeof import('../lib/page')>()), preloadTheRest: () => undefined }))
configure({ asyncUtilTimeout: 8000 }) // pages load on demand, which is slow the first time on a busy machine
afterEach(() => { cleanup(); vi.unstubAllGlobals(); localStorage.clear(); sessionStorage.clear() })
window.matchMedia ??= ((q: string) => ({ matches: false, media: q, addEventListener() {}, removeEventListener() {} })) as never
window.scrollTo = () => {}
Element.prototype.scrollTo ??= () => {}
globalThis.IntersectionObserver ??= class { observe() {} disconnect() {} unobserve() {} } as never

// jsdom knows the dialog element but not how to open it.
HTMLDialogElement.prototype.showModal ??= function (this: HTMLDialogElement) { this.setAttribute('open', '') }
HTMLDialogElement.prototype.close ??= function (this: HTMLDialogElement) { if (this.hasAttribute('open')) { this.removeAttribute('open'); this.dispatchEvent(new Event('close')) } }
