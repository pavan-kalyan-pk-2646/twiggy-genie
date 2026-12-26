import * as THREE from 'three'

const canvas = (w: number, h = w) => { const c = document.createElement('canvas'); c.width = w; c.height = h; return [c, c.getContext('2d')!] as const }
const finish = (c: HTMLCanvasElement, srgb = false) => {
  const t = new THREE.CanvasTexture(c)
  t.wrapS = t.wrapT = THREE.RepeatWrapping; t.anisotropy = 8
  if (srgb) t.colorSpace = THREE.SRGBColorSpace
  return t
}
/** Built on first use, then shared by every scene. */
const once = <T,>(make: () => T) => { let v: T | undefined; return () => (v ??= make()) }

/** Height map of chased metalwork: scrolling vine, lotus petals and beading. Tiles sideways. */
export const engraving = once(() => {
  const [c, g] = canvas(1024, 512)
  g.fillStyle = '#7a7a7a'; g.fillRect(0, 0, 1024, 512)
  g.lineCap = 'round'
  const stroke = (w: number, col: string, f: () => void) => { g.lineWidth = w; g.strokeStyle = col; g.beginPath(); f(); g.stroke() }
  for (let i = 0; i < 8; i++) {
    const x = i * 128
    for (const [w, col] of [[11, '#2a2a2a'], [5, '#e8e8e8']] as const) {
      stroke(w, col, () => { g.moveTo(x, 256); g.bezierCurveTo(x + 32, 130, x + 96, 130, x + 128, 256); g.moveTo(x, 256); g.bezierCurveTo(x + 32, 382, x + 96, 382, x + 128, 256) })
      for (const s of [-1, 1]) stroke(w * 0.8, col, () => { for (let k = 0; k <= 40; k++) { const a = k * 0.24, r = 40 * (1 - k / 44); g[k ? 'lineTo' : 'moveTo'](x + 64 + Math.cos(a * s) * r, 256 + s * 8 + Math.sin(a * s) * r) } })
      for (const s of [-1, 1]) stroke(w * 0.7, col, () => { g.ellipse(x + 128, 256 + s * 74, 11, 30, 0, 0, 7); g.moveTo(x + 128, 256 + s * 44); g.lineTo(x + 128, 256 + s * 104) })
    }
  }
  for (const y of [26, 486]) for (let i = 0; i < 64; i++) { const r = g.createRadialGradient(i * 16 + 8, y, 1, i * 16 + 8, y, 8); r.addColorStop(0, '#fff'); r.addColorStop(1, '#333'); g.fillStyle = r; g.beginPath(); g.arc(i * 16 + 8, y, 7.5, 0, 7); g.fill() }
  for (const y of [52, 60, 452, 460]) stroke(3, y % 8 ? '#222' : '#ddd', () => { g.moveTo(0, y); g.lineTo(1024, y) })
  return finish(c)
})

/** Pierced palace lattice: eight-pointed stars. White where the gold is. */
export const lattice = once(() => {
  const [c, g] = canvas(512)
  g.fillStyle = '#000'; g.fillRect(0, 0, 512, 512); g.strokeStyle = '#fff'; g.lineWidth = 7
  const star = (x: number, y: number, r: number) => { for (const o of [0, Math.PI / 4]) { g.save(); g.translate(x, y); g.rotate(o); g.strokeRect(-r, -r, r * 2, r * 2); g.restore() } g.beginPath(); g.arc(x, y, r * 0.55, 0, 7); g.stroke() }
  for (let i = 0; i <= 2; i++) for (let j = 0; j <= 2; j++) { star(i * 256, j * 256, 62); star(i * 256 + 128, j * 256 + 128, 62) }
  return finish(c)
})

/** Invented sigils, not letters from any real script. */
function sigil(g: CanvasRenderingContext2D, x: number, y: number, r: number, k: number) {
  g.save(); g.translate(x, y); g.beginPath()
  const p = (n: number) => { const v = Math.sin(k * 91.7 + n * 47.3) * 43758.5; return v - Math.floor(v) }
  g.arc(0, 0, r * (0.35 + 0.3 * p(1)), p(2) * 6, p(2) * 6 + 3 + 3 * p(3))
  for (let i = 0; i < 3; i++) { const a = Math.round(p(i + 4) * 8) * Math.PI / 4, b = Math.round(p(i + 9) * 8) * Math.PI / 4; g.moveTo(Math.cos(a) * r, Math.sin(a) * r); g.lineTo(Math.cos(b) * r * 0.3, Math.sin(b) * r * 0.3) }
  g.stroke()
  for (let i = 0; i < 2; i++) { const a = p(i + 14) * 6.28; g.beginPath(); g.arc(Math.cos(a) * r * 0.8, Math.sin(a) * r * 0.8, r * 0.1, 0, 7); g.fill() }
  g.restore()
}

/** A strip of sigils for pillar bands and the edge of the platform. */
export const sigilBand = once(() => {
  const [c, g] = canvas(1024, 128)
  g.fillStyle = '#000'; g.fillRect(0, 0, 1024, 128); g.strokeStyle = g.fillStyle = '#fff'; g.lineWidth = 5; g.lineCap = 'round'
  for (let i = 0; i < 12; i++) sigil(g, (i + 0.5) * 1024 / 12, 64, 30, i + 1)
  g.lineWidth = 3; g.strokeRect(-10, 8, 1044, 112)
  return finish(c)
})

/** The circle the lamp stands in. */
export const sigilRing = once(() => {
  const [c, g] = canvas(1024)
  g.fillStyle = '#000'; g.fillRect(0, 0, 1024, 1024); g.translate(512, 512); g.strokeStyle = g.fillStyle = '#fff'; g.lineCap = 'round'
  for (const [r, w] of [[500, 5], [484, 2], [392, 5], [380, 2], [250, 4]] as const) { g.lineWidth = w; g.beginPath(); g.arc(0, 0, r, 0, 7); g.stroke() }
  g.lineWidth = 5
  for (let i = 0; i < 18; i++) { const a = (i / 18) * Math.PI * 2; g.save(); g.rotate(a); g.translate(0, -438); sigil(g, 0, 0, 32, i + 30); g.restore() }
  g.lineWidth = 3
  for (const o of [0, 1, 2]) { g.beginPath(); for (let i = 0; i <= 4; i++) { const a = (i / 4) * Math.PI * 2 + o * Math.PI / 6; g.lineTo(Math.cos(a) * 380, Math.sin(a) * 380) } g.stroke() }
  return finish(c)
})
