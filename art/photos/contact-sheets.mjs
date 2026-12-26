/** Lays every dish photo out with the dish name under it, so a person can compare the two. Reads each picture's real size as well.
 *    node art/photos/contact-sheets.mjs OUTPUT-FOLDER [photos per sheet]     needs Chrome or Edge */
import { spawn } from 'node:child_process'
import { existsSync, mkdirSync, mkdtempSync, readFileSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath, pathToFileURL } from 'node:url'

const here = dirname(fileURLToPath(import.meta.url)), web = join(here, '../../frontend/public'), out = resolve(process.argv[2] ?? 'sheets'), per = +(process.argv[3] ?? 12)
const map = JSON.parse(readFileSync(join(here, '../../frontend/src/lib/food-photos.json'), 'utf8')), all = Object.entries(map).sort(([a], [b]) => a.localeCompare(b))
const browser = ['C:/Program Files/Google/Chrome/Application/chrome.exe', 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe', '/usr/bin/google-chrome', '/usr/bin/chromium'].find(existsSync)
if (!browser) throw new Error('Chrome or Edge is needed')
mkdirSync(out, { recursive: true })
const port = 9400 + Math.floor(Math.random() * 400), ch = spawn(browser, ['--headless=new', '--allow-file-access-from-files', `--remote-debugging-port=${port}`, `--user-data-dir=${mkdtempSync(join(tmpdir(), 'tw-'))}`, '--no-first-run', 'about:blank'], { stdio: 'ignore' })
const nap = (ms) => new Promise((r) => setTimeout(r, ms))
let tab; for (let i = 0; i < 40 && !tab; i++) { await nap(250); tab = await fetch(`http://127.0.0.1:${port}/json`).then((r) => r.json()).then((l) => l.find((x) => x.type === 'page')).catch(() => null) }
const ws = new WebSocket(tab.webSocketDebuggerUrl), wait = new Map(); await new Promise((r) => (ws.onopen = r)); let id = 0
ws.onmessage = (m) => { const d = JSON.parse(m.data); if (d.id) wait.get(d.id)?.(d.result) }
const cdp = (method, params = {}) => new Promise((r) => { wait.set(++id, r); ws.send(JSON.stringify({ id, method, params })) })
const sizes = {}
for (let n = 0; n * per < all.length; n++) {
  const page = join(mkdtempSync(join(tmpdir(), 'tws-')), 'sheet.html')
  writeFileSync(page, `<meta charset=utf-8><body style="margin:0;display:grid;grid-template-columns:repeat(4,1fr);gap:6px;font:600 20px sans-serif">${all.slice(n * per, (n + 1) * per).map(([k, p]) => `<div><img data-k="${k}" src="${pathToFileURL(join(web, p))}" style="width:100%;aspect-ratio:4/3;object-fit:cover;display:block">${k}</div>`).join('')}`)
  await cdp('Emulation.setDeviceMetricsOverride', { width: 1400, height: Math.ceil(per / 4) * 295, deviceScaleFactor: 1, mobile: false }); await cdp('Page.navigate', { url: pathToFileURL(page).href }); await nap(700)
  const got = (await cdp('Runtime.evaluate', { returnByValue: true, expression: `JSON.stringify([...document.images].map((i)=>[i.dataset.k,i.naturalWidth,i.naturalHeight]))` })).result.value
  for (const [k, w, h] of JSON.parse(got)) sizes[k] = [w, h]
  writeFileSync(join(out, `sheet-${String(n + 1).padStart(2, '0')}.jpg`), Buffer.from((await cdp('Page.captureScreenshot', { format: 'jpeg', quality: 82 })).data, 'base64'))
}
writeFileSync(join(out, 'sizes.json'), JSON.stringify(sizes, null, 1)); console.log(all.length, 'photos,', Object.values(sizes).filter(([w]) => !w).length, 'did not load'); ch.kill(); process.exit(0)
