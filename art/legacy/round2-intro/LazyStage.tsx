import { lazy, Suspense, useEffect, useRef, useState, type ComponentProps } from 'react'

const Stage = lazy(() => import('../three/Stage'))

/** A 3D stage that costs nothing until it is about to scroll into view. */
export function LazyStage(props: ComponentProps<typeof Stage>) {
  const box = useRef<HTMLDivElement>(null), [near, setNear] = useState(false)
  useEffect(() => {
    if (near || !box.current) return
    const io = new IntersectionObserver(([e]) => { if (e!.isIntersecting) setNear(true) }, { rootMargin: '500px' })
    io.observe(box.current)
    return () => io.disconnect()
  }, [near])
  return <div ref={box} className="absolute inset-0">{near ? <Suspense fallback={props.poster}><Stage {...props} /></Suspense> : props.poster}</div>
}
