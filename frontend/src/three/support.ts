export interface Quality { particles: number; smoke: number; dpr: [number, number]; dishes: number }

let cached: boolean | null = null
export function hasWebGL(): boolean {
  if (cached !== null) return cached
  try {
    const gl = document.createElement('canvas').getContext('webgl2')
    cached = !!gl
    gl?.getExtension('WEBGL_lose_context')?.loseContext() // browsers limit live contexts, so hand this one back
  } catch { cached = false }
  return cached
}

export function quality(): Quality {
  const small = matchMedia('(max-width: 767px)').matches
  const weak = small || (navigator.hardwareConcurrency ?? 8) <= 4
  return weak ? { particles: 260, smoke: 4, dpr: [1, 1.3], dishes: 3 } : { particles: 900, smoke: 7, dpr: [1, 1.75], dishes: 5 }
}

export type GenieMode = 'idle' | 'listening' | 'thinking' | 'tool' | 'speaking'
