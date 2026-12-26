/** Makes the website's brand files from the official logo:  node art/brand/build.mjs      (needs Chrome or Edge, which does the resizing)
 *  art/brand/twiggy-genie-original.png is never changed. Nothing is redrawn: every file is a smaller copy or a crop of it. */
import { spawn } from 'node:child_process'
import { existsSync, mkdirSync, mkdtempSync, readFileSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'

const here = dirname(fileURLToPath(import.meta.url)), out = join(here, '../../frontend/public/brand')
// The outline of the lettering's badge, traced on the original in its own pixels.
const zoom = 1.28, trace = [[31, 150], [38, 110], [60, 86], [105, 76], [124, 48], [165, 28], [205, 26], [236, 40], [262, 41], [302, 53], [330, 79], [345, 110], [347, 146], [356, 168], [396, 178], [430, 169], [576, 152], [591, 124], [616, 104], [650, 100], [686, 110], [707, 137], [715, 155], [762, 150], [800, 149], [850, 153], [880, 160], [905, 151], [935, 159], [965, 157], [990, 163], [1019, 160], [1034, 143], [1062, 133], [1080, 138], [1097, 109], [1140, 89], [1213, 81], [1210, 60], [1225, 46], [1250, 45], [1267, 62], [1264, 86], [1303, 88], [1342, 114], [1367, 160], [1377, 194], [1422, 213], [1457, 249], [1465, 285], [1452, 326], [1402, 367], [1342, 394], [1317, 405], [1312, 426], [1290, 442], [1290, 491], [1267, 532], [1217, 572], [1161, 597], [1112, 602], [1000, 605], [800, 610], [625, 619], [592, 637], [541, 647], [514, 647], [480, 654], [429, 632], [369, 582], [339, 537], [324, 514], [312, 498], [200, 508], [119, 494], [63, 456], [40, 415], [48, 379], [74, 348], [120, 328], [176, 318], [184, 304], [130, 308], [88, 287], [70, 250], [76, 220], [43, 190]].map(([x, y]) => [x / zoom + 250, y / zoom + 340])
const xs = trace.map((p) => p[0]), ys = trace.map((p) => p[1]), box = [Math.min(...xs) - 3, Math.min(...ys) - 3, Math.max(...xs) + 3, Math.max(...ys) + 3], [bw, bh] = [box[2] - box[0], box[3] - box[1]]
const FACE = [560, 14, 292] // x, y and side of a square around the mascot's head
const jobs = [
  ...[1672, 1120, 720].map((w) => ({ file: `banner-${w}.webp`, crop: [0, 0, 1672, 941], w, h: Math.round((w * 941) / 1672), type: 'image/webp', q: 0.86 })),
  { file: 'logo.webp', crop: [box[0], box[1], bw, bh], w: 480, h: Math.round((480 * bh) / bw), type: 'image/webp', q: 0.92, cut: true },
  { file: 'genie.webp', crop: [455, 0, 850, 362], w: 850, h: 362, type: 'image/webp', q: 0.86 },
  ...[[48, 0.22], [192, 0.22], [512, 0]].map(([w, round]) => ({ file: `icon-${w}.png`, crop: [FACE[0], FACE[1], FACE[2], FACE[2]], w, h: w, type: 'image/png', round })),
  { file: 'apple-touch-icon.png', crop: [FACE[0], FACE[1], FACE[2], FACE[2]], w: 180, h: 180, type: 'image/png' },
  { file: 'face.webp', crop: [FACE[0], FACE[1], FACE[2], FACE[2]], w: 160, h: 160, type: 'image/webp', q: 0.88 },
]
const browser = [process.env.CHROME, 'C:/Program Files/Google/Chrome/Application/chrome.exe', 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe', '/usr/bin/google-chrome'].find((p) => p && existsSync(p)), nap = (ms) => new Promise((r) => setTimeout(r, ms))
mkdirSync(out, { recursive: true })
const port = 9700 + Math.floor(Math.random() * 200), ch = spawn(browser, ['--headless=new', '--disable-gpu', `--remote-debugging-port=${port}`, `--user-data-dir=${mkdtempSync(join(tmpdir(), 'brand-'))}`, '--no-first-run', 'about:blank'], { stdio: 'ignore' })
let tab; while (!tab) { await nap(250); tab = await fetch(`http://127.0.0.1:${port}/json`).then((r) => r.json()).then((l) => l.find((x) => x.type === 'page')).catch(() => null) }
const ws = new WebSocket(tab.webSocketDebuggerUrl); await new Promise((r) => (ws.onopen = r))
let id = 0; const wait = new Map(); ws.onmessage = (m) => { const d = JSON.parse(m.data); wait.get(d.id)?.(d.result) }
const js = (expression) => new Promise((r) => { wait.set(++id, (x) => { if (x.exceptionDetails) throw new Error(JSON.stringify(x.exceptionDetails)); r(x.result.value) }); ws.send(JSON.stringify({ id, method: 'Runtime.evaluate', params: { expression, awaitPromise: true, returnByValue: true } })) })
await js(`(async()=>{window.logo=new Image();logo.src='data:image/png;base64,${readFileSync(join(here, 'twiggy-genie-original.png')).toString('base64')}';await logo.decode()})()`)
for (const j of jobs) {
  const url = await js(`(()=>{const [x,y,w,h]=${JSON.stringify(j.crop)},full=document.createElement('canvas');full.width=Math.round(w);full.height=Math.round(h);let g=full.getContext('2d');
    if(${!!j.cut}){const m=document.createElement('canvas');m.width=full.width;m.height=full.height;const k=m.getContext('2d');k.filter='blur(0.8px)';k.beginPath();const p=${JSON.stringify(j.cut ? trace : [])}.map(([a,b])=>[a-x,b-y]);
      const mid=(a,b)=>[(a[0]+b[0])/2,(a[1]+b[1])/2];let s=mid(p[p.length-1],p[0]);k.moveTo(...s);p.forEach((a,i)=>{const e=mid(a,p[(i+1)%p.length]);k.quadraticCurveTo(...a,...e)});k.fill();g.drawImage(m,0,0);g.globalCompositeOperation='source-in'}
    g.drawImage(logo,x,y,w,h,0,0,full.width,full.height);
    let c=full;while(c.width/2>=${j.w}){const n=document.createElement('canvas');n.width=Math.round(c.width/2);n.height=Math.round(c.height/2);const q=n.getContext('2d');q.imageSmoothingQuality='high';q.drawImage(c,0,0,n.width,n.height);c=n}
    const o=document.createElement('canvas');o.width=${j.w};o.height=${j.h};g=o.getContext('2d');g.imageSmoothingQuality='high';if(${j.round ?? 0}){g.beginPath();g.roundRect(0,0,o.width,o.height,o.width*${j.round ?? 0});g.clip()}g.drawImage(c,0,0,o.width,o.height);return o.toDataURL('${j.type}',${j.q ?? 1})})()`)
  const b = Buffer.from(url.split(',')[1], 'base64'); writeFileSync(join(out, j.file), b); console.log(j.file, `${j.w}x${j.h}`, `${Math.round(b.length / 1024)} KB`)
}
ch.kill(); process.exit(0)
