// Publishes hand-checked photographs from Wikimedia Commons:  node art/photos/publish-commons.mjs
//
// Reads art/photos/commons.json, one entry per dish: the photo's page, author, licence, and where to centre the crop (x, y from 0 to 1; zoom 1 = widest).
// Needs Chrome, which does the resizing, so there is no image library to install. Downloads one file at a time and skips finished ones.
import { spawn } from 'node:child_process'
import { existsSync, mkdirSync, mkdtempSync, readFileSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'

const here = dirname(fileURLToPath(import.meta.url)), web = join(here, '../../frontend/public/images/food'), force = new Set(process.argv.slice(2))
const chrome = [process.env.CHROME, 'C:/Program Files/Google/Chrome/Application/chrome.exe', '/usr/bin/google-chrome', '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'].find((p) => p && existsSync(p))
const picks = JSON.parse(readFileSync(join(here, 'commons.json'), 'utf8')), cache = join(here, 'out', 'commons'), nap = (ms) => new Promise((r) => setTimeout(r, ms))
const slug = (n) => n.toLowerCase().replace(/[^a-z]+/g, '-')
mkdirSync(cache, { recursive: true }); mkdirSync(join(web, 'dishes'), { recursive: true })

for (const p of picks) {
  const f = join(cache, `${slug(p.dish)}.img`)
  if (existsSync(f) && !force.has(p.dish)) continue
  for (let n = 1; n < 6; n++) {
    const r = await fetch(p.file, { headers: { 'User-Agent': 'food-photo-picker/1.0 (small one-off script)' } })
    if (r.ok) { writeFileSync(f, Buffer.from(await r.arrayBuffer())); break }
    console.log(p.dish, r.status); await nap(r.status === 429 ? 20_000 * n : 3000)
  }
  await nap(1200)
}
const port = 9700 + Math.floor(Math.random() * 200), ch = spawn(chrome, ['--headless=new', '--disable-gpu', `--remote-debugging-port=${port}`, `--user-data-dir=${mkdtempSync(join(tmpdir(), 'photos-'))}`, '--no-first-run', 'about:blank'], { stdio: 'ignore' })
let tab; while (!tab) { await nap(250); tab = await fetch(`http://127.0.0.1:${port}/json`).then((r) => r.json()).then((l) => l.find((x) => x.type === 'page')).catch(() => null) }
const ws = new WebSocket(tab.webSocketDebuggerUrl); await new Promise((r) => (ws.onopen = r))
let id = 0; const wait = new Map(); ws.onmessage = (m) => { const d = JSON.parse(m.data); wait.get(d.id)?.(d.result) }
const js = (expression) => new Promise((r) => { wait.set(++id, (x) => r(x.exceptionDetails ? null : x.result.value)); ws.send(JSON.stringify({ id, method: 'Runtime.evaluate', params: { expression, awaitPromise: true, returnByValue: true } })) })
const cut = (src, { x = 0.5, y = 0.5, zoom = 1 }) => `(async()=>{const i=new Image();i.src=${JSON.stringify(src)};await i.decode();const W=i.naturalWidth,H=i.naturalHeight,R=4/3;let w=Math.min(W,H*R)/${zoom},h=w/R;const sx=Math.min(W-w,Math.max(0,W*${x}-w/2)),sy=Math.min(H-h,Math.max(0,H*${y}-h/2));
  return [[800,.78],[480,.74]].map(([n,q])=>{const c=document.createElement('canvas');c.width=n;c.height=n/R;const g=c.getContext('2d');g.imageSmoothingQuality='high';g.drawImage(i,sx,sy,w,h,0,0,c.width,c.height);return c.toDataURL('image/webp',q)})})()`
const map = {}, credits = []
for (const p of picks) {
  const f = join(cache, `${slug(p.dish)}.img`), base = `/images/food/dishes/${slug(p.dish)}`
  if (!existsSync(f)) { console.log('missing', p.dish); continue }
  const b = readFileSync(f), out = await js(cut(`data:image/${b[0] === 0x89 ? 'png' : 'jpeg'};base64,${b.toString('base64')}`, p))
  if (!out) { console.log('unreadable', p.dish); continue }
  out.forEach((u, k) => writeFileSync(join(web, 'dishes', `${slug(p.dish)}${k ? '-480' : ''}.webp`), Buffer.from(u.split(',')[1], 'base64')))
  map[p.dish.toLowerCase()] = `${base}.webp`
  credits.push({ dish: p.dish, image: `${base}.webp`, thumbnail: `${base}-480.webp`, author: p.by, license: p.lic, license_url: p.licurl, source: p.page })
}
ch.kill()
for (const [dish, s] of [['Classic Chicken Burger', 'classic-chicken-burger'], ['Crispy Chicken Burger', 'crispy-chicken-burger'], ['Veggie Burger', 'veggie-burger']]) if (!map[dish.toLowerCase()]) { const image = `/images/food/burgers/${s}.webp`; map[dish.toLowerCase()] = image; credits.push({ dish, image, thumbnail: image.replace('.webp', '-480.webp') }) } // made for this project
writeFileSync(join(web, 'manifest.json'), JSON.stringify({ about: 'One photograph per dish name. Each shows the kind of dish, not a restaurant’s own plate. Entries without a source were AI-generated for this project.', count: credits.length, images: credits }, null, 1) + '\n')
writeFileSync(join(here, '../../frontend/src/lib/food-photos.json'), JSON.stringify(map, null, 1) + '\n')
console.log(credits.length, 'published'); process.exit(0)
