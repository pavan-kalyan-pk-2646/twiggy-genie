import { create } from 'zustand'

const EFFECTS = ['wake', 'ignite', 'emerge', 'title', 'tick'] as const
export type Effect = (typeof EFFECTS)[number]
const LEVEL: Record<Effect, number> = { wake: 0.55, ignite: 0.6, emerge: 0.6, title: 0.55, tick: 0.12 }
const MUSIC = 0.32

const read = (k: string, fallback: boolean) => { try { const v = localStorage.getItem(k); return v === null ? fallback : v === '1' } catch { return fallback } }
const write = (k: string, v: boolean) => { try { localStorage.setItem(k, v ? '1' : '0') } catch { /* storage can be blocked */ } }

interface Sound { muted: boolean; music: boolean; toggleMuted: () => void; toggleMusic: () => void }
/** What the visitor chose. Remembered between visits. */
export const useSound = create<Sound>((set, get) => ({
  muted: read('twiggy.muted', false), music: read('twiggy.music', true),
  toggleMuted: () => { const muted = !get().muted; set({ muted }); write('twiggy.muted', muted); audio.apply(); if (!muted) void audio.unlock() },
  toggleMusic: () => { const music = !get().music; set({ music }); write('twiggy.music', music); audio.apply() },
}))

/** Every sound goes through here. One audio context for the life of the page; React never owns a playing sound. */
class AudioController {
  private ctx: AudioContext | null = null
  private master!: GainNode
  private bed!: GainNode
  private buffers = new Map<string, Promise<AudioBuffer | null>>()
  private playing = new Set<AudioBufferSourceNode>()
  private music: AudioBufferSourceNode | null = null
  private wantsMusic = false
  private take = 0

  private open() {
    if (this.ctx || typeof AudioContext === 'undefined') return this.ctx
    this.ctx = new AudioContext()
    this.master = this.ctx.createGain(); this.master.connect(this.ctx.destination); this.master.gain.value = useSound.getState().muted ? 0 : 1
    this.bed = this.ctx.createGain(); this.bed.gain.value = 0; this.bed.connect(this.master)
    return this.ctx
  }

  /** Browsers keep sound off until a click or key press. Resolves to true once sound can play. */
  async unlock(): Promise<boolean> {
    const ctx = this.open()
    if (!ctx) return false
    if (ctx.state !== 'running') await Promise.race([ctx.resume().catch(() => {}), new Promise((r) => setTimeout(r, 250))])
    return ctx.state === 'running'
  }

  private load(url: string) {
    let b = this.buffers.get(url)
    if (!b) {
      b = fetch(url).then((r) => { if (!r.ok) throw new Error(String(r.status)); return r.arrayBuffer() }).then((d) => this.ctx!.decodeAudioData(d)).catch((e: Error) => { console.warn(`Sound unavailable: ${url}.`, e.message); return null })
      this.buffers.set(url, b)
    }
    return b
  }
  preload() { if (this.open()) { for (const e of EFFECTS) void this.load(`/audio/${e}.mp3`) } }

  private start(buffer: AudioBuffer, gain: number, offset = 0) {
    const s = this.ctx!.createBufferSource(), g = this.ctx!.createGain()
    s.buffer = buffer; g.gain.value = gain; s.connect(g).connect(this.master); s.start(0, offset)
    this.playing.add(s); s.onended = () => { this.playing.delete(s); s.disconnect(); g.disconnect() }
    return s
  }

  async effect(name: Effect) {
    if (this.ctx?.state !== 'running' || useSound.getState().muted) return
    const take = this.take, b = await this.load(`/audio/${name}.mp3`)
    if (b && take === this.take) this.start(b, LEVEL[name])
  }

  setMusic(on: boolean) { this.wantsMusic = on; this.apply() }

  /** Brings the graph in line with the visitor's choices. */
  apply() {
    const ctx = this.ctx, { muted, music } = useSound.getState()
    if (!ctx) return
    this.master.gain.setTargetAtTime(muted ? 0 : 1, ctx.currentTime, 0.04)
    const on = this.wantsMusic && music
    this.bed.gain.setTargetAtTime(on ? MUSIC : 0, ctx.currentTime, 0.6)
    if (on && !muted && !this.music) void this.load('/audio/ambience.mp3').then((b) => {
      if (!b || this.music || !this.wantsMusic) return
      const s = ctx.createBufferSource(); s.buffer = b; s.loop = true; s.loopStart = 0.05; s.loopEnd = Math.min(b.duration, 24.05); s.connect(this.bed); s.start(); this.music = s
    })
    if (!this.wantsMusic && this.music) { const m = this.music; this.music = null; m.stop(ctx.currentTime + 2); m.onended = () => m.disconnect() }
  }

  /** Cuts the effects, for Skip, Replay and leaving the page. */
  stopFilm() {
    this.take++
    for (const s of this.playing) { try { s.stop() } catch { /* already ended */ } }
    this.playing.clear(); this.apply()
  }
  /** Pauses everything while the tab is hidden, so sound and picture stop together. */
  pause(hidden: boolean) { if (!this.ctx) return; if (hidden) void this.ctx.suspend(); else void this.ctx.resume().catch(() => {}) }
}
export const audio = new AudioController()
