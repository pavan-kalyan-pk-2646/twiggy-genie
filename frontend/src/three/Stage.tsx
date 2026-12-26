import { Canvas } from '@react-three/fiber'
import { Component, Suspense, useEffect, useRef, useState, type ReactNode } from 'react'
import { useReducedMotion } from '../lib/format'
import { hasWebGL, quality } from './support'

class Guard extends Component<{ fallback: ReactNode; children: ReactNode }, { failed: boolean }> {
  state = { failed: false }
  static getDerivedStateFromError() { return { failed: true } }
  componentDidCatch(e: Error) { console.warn('3D scene unavailable, showing the still image instead.', e.message) }
  render() { return this.state.failed ? this.props.fallback : this.props.children }
}

/** A canvas that only spends frames while it is on screen, and shows a still image when 3D is unavailable or still loading. */
export default function Stage({ poster, children, className = '', fov = 35, camera, onUnavailable, shadows = false, wait = false }: {
  poster: ReactNode; children: ReactNode; className?: string; fov?: number; camera: [number, number, number]; onUnavailable?: () => void; shadows?: boolean
  /** Load, but draw nothing yet. Drawing while shaders are still being built forces the browser to build them one at a time. */
  wait?: boolean
}) {
  const box = useRef<HTMLDivElement>(null)
  const [seen, setSeen] = useState(true)
  const [awake, setAwake] = useState(!document.hidden)
  const [ready, setReady] = useState(false)
  const [lost, setLost] = useState(false)
  const reduced = useReducedMotion()
  const usable = hasWebGL() && !lost
  const q = quality()

  useEffect(() => { if (!usable) onUnavailable?.() }, [usable, onUnavailable])
  useEffect(() => {
    const io = new IntersectionObserver(([e]) => setSeen(e!.isIntersecting), { rootMargin: '80px' })
    if (box.current) io.observe(box.current)
    const vis = () => setAwake(!document.hidden)
    document.addEventListener('visibilitychange', vis)
    return () => { io.disconnect(); document.removeEventListener('visibilitychange', vis) }
  }, [])

  return (
    <div ref={box} className={`absolute inset-0 ${className}`} aria-hidden="true">
      <div className={`absolute inset-0 transition-opacity duration-700 ${usable && ready && !wait ? 'opacity-0' : 'opacity-100'}`}>{poster}</div>
      {usable && (
        <Guard fallback={null}>
          <Canvas shadows={shadows && 'percentage'} className={`!absolute inset-0 transition-opacity duration-700 ${ready && !wait ? 'opacity-100' : 'opacity-0'}`} dpr={q.dpr} camera={{ position: camera, fov }}
            frameloop={wait || !seen || !awake ? 'never' : reduced ? 'demand' : 'always'} gl={{ antialias: false, powerPreference: 'high-performance' }}
            onCreated={({ gl }) => gl.domElement.addEventListener('webglcontextlost', (e) => { e.preventDefault(); setLost(true) }, { once: true })}>
            <Suspense fallback={null}>{children}<Ready onReady={() => { setReady(true) }} /></Suspense>
          </Canvas>
        </Guard>
      )}
    </div>
  )
}

function Ready({ onReady }: { onReady: () => void }) {
  useEffect(() => { const id = setTimeout(onReady, 60); return () => clearTimeout(id) }, [onReady])
  return null
}
