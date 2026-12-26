/**
 * Twiggy Genie: cinematic opening and landing page, in one file.
 *
 * The opening and the hero are one continuous 3D shot, so there is no cut between them:
 *   0.0s  black. An ember falls towards a brass lamp
 *   1.7s  it lands: the lamp catches, the lid lifts, smoke pours out
 *   2.9s  Genie forms from the tail up, with a burning gold edge
 *   5.3s  he casts: a shockwave runs across the floor and the palace lights up behind him
 *   5.9s  title
 *   8.6s  the camera settles into the landing page
 */
import { AnimatePresence, motion } from 'framer-motion'
import { ArrowDown, Check, Play, RotateCcw, Volume2, VolumeX } from 'lucide-react'
import { lazy, Suspense, useCallback, useEffect, useRef, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import type * as Three from 'three'
import { Logo, Rating } from '../components/ui'
import { api } from '../lib/api'
import { cuisineArt, rupees, useLoad, useMedia, useReducedMotion, useTitle } from '../lib/format'
import { useStore } from '../lib/store'
import type { Restaurant } from '../lib/types'
import type { GenieMode } from '../three/support'

type Phase = 'dark' | 'title' | 'hero'
const END = 10.6

/* Your music: put the file at frontend/public/audio/intro.mp4. To use another name or format, change this line. */
const MUSIC = '/audio/intro.mp4'
const VOLUME = 0.7 // 0 is silent, 1 is full
const LOOP = true

/* ------------------------------------------------------------------ 3D shot */

const NOISE = /* glsl */ `
float h(vec2 p){return fract(sin(dot(p,vec2(127.1,311.7)))*43758.5453);}
float n(vec2 p){vec2 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);return mix(mix(h(i),h(i+vec2(1,0)),f.x),mix(h(i+vec2(0,1)),h(i+vec2(1,1)),f.x),f.y);}
float fbm(vec2 p){float s=0.,a=.5;for(int i=0;i<4;i++){s+=a*n(p);p=p*2.03+vec2(3.1,1.7);a*=.5;}return s;}`
const FLAT = /* glsl */ `varying vec2 vUv;void main(){vUv=uv;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}`

/** Three.js loads with this chunk, so the rest of the site stays light. */
const CinematicStage = lazy(async () => {
  const [THREE, fiber, drei, react, { default: Stage }, { GenieModel }, { quality }, { EffectComposer }, { RenderPass }, { UnrealBloomPass }, { OutputPass }, { ShaderPass }] = await Promise.all([
    import('three'), import('@react-three/fiber'), import('@react-three/drei'), import('react'), import('../three/Stage'), import('../three/GenieModel'), import('../three/support'),
    import('three/examples/jsm/postprocessing/EffectComposer.js'), import('three/examples/jsm/postprocessing/RenderPass.js'), import('three/examples/jsm/postprocessing/UnrealBloomPass.js'),
    import('three/examples/jsm/postprocessing/OutputPass.js'), import('three/examples/jsm/postprocessing/ShaderPass.js'),
  ])
  const { useFrame, useThree } = fiber
  const { Environment, Lightformer, MeshReflectorMaterial, useTexture } = drei
  const { useLayoutEffect, useMemo, useRef } = react
  const { clamp, damp, lerp } = THREE.MathUtils
  const FLOOR = -2.9
  const DISHES = ['biryani', 'dosa', 'pizza', 'dessert', 'beverage']

  /** 0 before a, 1 after b, eased between. The whole shot is written with this. */
  const ease = (t: number, a: number, b: number) => { const x = clamp((t - a) / (b - a), 0, 1); return x * x * (3 - 2 * x) }
  const pulse = (t: number, at: number, up: number, down: number) => ease(t, at - up, at) * (1 - ease(t, at, at + down))

  // time | camera xyz | look-at xyz | lens
  const SHOTS: number[][] = [
    [0, 1.7, -1.95, 3.5, 0.1, -2.35, 0, 30], [1.7, 1.15, -2.0, 3.1, 0.1, -2.3, 0, 30], [3.1, -1.5, -2.35, 5.0, 0, -1.35, 0, 36], [4.5, -1.9, -1.2, 5.6, 0, 0.35, 0, 38],
    [5.3, -0.5, 1.25, 4.5, 0, 1.25, 0, 34], [6.5, 0.25, 0.1, 10.4, 0, -0.1, 0, 34], [8.5, 0.5, 0.1, 11.0, 0, -0.1, 0, 34],
  ]
  /** Hermite curve through the shots, so the camera never stops dead between them. */
  function shotAt(keys: number[][], t: number, out: number[]) {
    let i = 0
    while (i < keys.length - 2 && t > keys[i + 1]![0]!) i++
    const a = keys[i]!, b = keys[i + 1]!, p = keys[i - 1] ?? a, q = keys[i + 2] ?? b, d = b[0]! - a[0]!, u = clamp((t - a[0]!) / d, 0, 1), u2 = u * u, u3 = u2 * u
    for (let k = 1; k < 8; k++) {
      const m0 = p === a ? 0 : ((b[k]! - p[k]!) / (b[0]! - p[0]!)) * d, m1 = q === b ? 0 : ((q[k]! - a[k]!) / (q[0]! - a[0]!)) * d
      out[k] = (2 * u3 - 3 * u2 + 1) * a[k]! + (u3 - 2 * u2 + u) * m0 + (-2 * u3 + 3 * u2) * b[k]! + (u3 - u2) * m1
    }
  }

  const shader = (o: Three.ShaderMaterialParameters) => new THREE.ShaderMaterial({ transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, ...o })
  interface Clock { t: number; fade: number }
  type ClockRef = { current: Clock }

  /** Brass oil lamp, turned on a lathe. The lid rides up on the smoke. */
  function Lamp({ clock }: { clock: ClockRef }) {
    const lid = useRef<Three.Group>(null), flame = useRef<Three.Mesh>(null)
    const geo = useMemo(() => {
      const v = (p: number[][]) => new THREE.SplineCurve(p.map(([x, y]) => new THREE.Vector2(x, y))).getPoints(70)
      const body = new THREE.LatheGeometry(v([[0, 0], [0.42, 0], [0.44, 0.05], [0.2, 0.12], [0.15, 0.2], [0.34, 0.28], [0.62, 0.4], [0.66, 0.52], [0.5, 0.64], [0.3, 0.69], [0.27, 0.73]]), 96)
      const top = new THREE.LatheGeometry(v([[0.29, 0], [0.31, 0.03], [0.22, 0.1], [0.1, 0.15], [0.05, 0.2], [0.08, 0.25], [0.03, 0.31], [0, 0.35]]), 64)
      const line = new THREE.CatmullRomCurve3([[0.42, 0.42], [0.78, 0.4], [1.02, 0.56], [1.2, 0.78], [1.36, 0.84]].map(([x, y]) => new THREE.Vector3(x, y, 0)))
      const spout = new THREE.TubeGeometry(line, 60, 0.2, 28), pos = spout.attributes.position as Three.BufferAttribute, c = new THREE.Vector3(), p = new THREE.Vector3()
      for (let i = 0; i <= 60; i++) { line.getPointAt(i / 60, c); const s = 1 - 0.68 * (i / 60) ** 0.7 + (i > 54 ? (i - 54) * 0.035 : 0); for (let j = 0; j <= 28; j++) { const k = i * 29 + j; p.fromBufferAttribute(pos, k).sub(c).multiplyScalar(s).add(c); pos.setXYZ(k, p.x, p.y, p.z) } }
      spout.computeVertexNormals()
      const grip = new THREE.TubeGeometry(new THREE.CatmullRomCurve3([[-0.5, 0.6], [-0.86, 0.86], [-1.16, 0.7], [-1.08, 0.4], [-0.84, 0.36], [-0.8, 0.5]].map(([x, y]) => new THREE.Vector3(x, y, 0))), 70, 0.045, 16)
      return { body, top, spout, grip }
    }, [])
    const gold = useMemo(() => new THREE.MeshStandardMaterial({ color: '#d98a1e', metalness: 1, roughness: 0.24, envMapIntensity: 1.3 }), [])
    const fire = useMemo(() => shader({ uniforms: { t: { value: 0 }, a: { value: 0 } }, vertexShader: FLAT, side: THREE.DoubleSide, fragmentShader: `uniform float t,a;varying vec2 vUv;${NOISE}
      void main(){vec2 u=vec2((vUv.x-.5)*2.,vUv.y);u.x+=(n(vec2(u.y*3.-t*3.,t))-.5)*.55*u.y;float w=.42*sin(3.14*pow(u.y,.55))*(1.-u.y*.5);float d=smoothstep(w,w*.15,abs(u.x))*smoothstep(0.,.08,u.y)*smoothstep(.97,.8,u.y);
      vec3 c=mix(vec3(1.,.28,.05),vec3(1.,.86,.45),d);gl_FragColor=vec4(c*2.6,d*a);}` }), [])
    useLayoutEffect(() => () => { Object.values(geo).forEach((g) => g.dispose()); gold.dispose(); fire.dispose() }, [geo, gold, fire])
    useFrame((_, dt) => {
      const t = clock.current.t, up = ease(t, 1.75, 2.5) * (1 - ease(t, 8.2, 9.6)), s = Math.sin(t * 2.2)
      fire.uniforms.t!.value += Math.min(dt, 0.05); fire.uniforms.a!.value = ease(t, 1.68, 1.85)
      if (lid.current) { lid.current.position.set(-0.75 * up, 0.72 + up * (0.55 + s * 0.05), 0.35 * up); lid.current.rotation.set(up * 0.35, 0, up * (0.75 + s * 0.06)) }
      if (flame.current) flame.current.scale.set(0.3, 0.42 + pulse(t, 1.8, 0.1, 0.8) * 0.9, 1)
    })
    return (
      <group position={[0, FLOOR, 0]}>
        <mesh geometry={geo.body} material={gold} /><mesh geometry={geo.spout} material={gold} /><mesh geometry={geo.grip} material={gold} />
        {[0.46, 0.6].map((y, i) => <mesh key={y} position={[0, y, 0]} rotation={[Math.PI / 2, 0, 0]} material={gold}><torusGeometry args={[i ? 0.565 : 0.665, 0.018, 12, 90]} /></mesh>)}
        {Array.from({ length: 12 }, (_, i) => { const a = (i / 12) * Math.PI * 2; return <mesh key={i} position={[Math.cos(a) * 0.645, 0.535, Math.sin(a) * 0.645]}><sphereGeometry args={[0.033, 16, 12]} /><meshStandardMaterial color={i % 2 ? '#c0121f' : '#0a86b8'} roughness={0.12} emissive={i % 2 ? '#7a0610' : '#04506f'} emissiveIntensity={0.7} /></mesh> })}
        <group ref={lid}><mesh geometry={geo.top} material={gold} /></group>
        <mesh ref={flame} position={[1.37, 1.02, 0]} material={fire}><planeGeometry args={[1, 1]} /></mesh>
      </group>
    )
  }

  /** Smoke that pours from the lamp in a helix and opens out around Genie. One draw call. */
  function Plume({ clock, count }: { clock: ClockRef; count: number }) {
    const { geo, mat } = useMemo(() => {
      const geo = new THREE.InstancedBufferGeometry(), quad = new THREE.PlaneGeometry(1, 1), seed = new Float32Array(count * 3)
      geo.index = quad.index; geo.setAttribute('position', quad.attributes.position!); geo.setAttribute('uv', quad.attributes.uv!)
      for (let i = 0; i < count; i++) seed.set([i / count, (i * 0.61803) % 1, (i * 0.37139) % 1], i * 3)
      geo.setAttribute('seed', new THREE.InstancedBufferAttribute(seed, 3)); geo.instanceCount = count
      const mat = shader({ blending: THREE.NormalBlending, uniforms: { t: { value: 0 }, a: { value: 0 }, rise: { value: 0 } },
        vertexShader: `attribute vec3 seed;uniform float t,rise;varying vec2 vUv;varying float vK;varying float vS;void main(){vUv=uv;float k=fract(seed.x+t*.085);vK=k;vS=seed.y;float a=k*9.+t*.35+seed.y*1.6;float r=.06+1.75*pow(k,1.15)*(.65+.5*seed.z);
          vec3 c=vec3(cos(a)*r,-2.15+k*rise*4.6,sin(a)*r*.7-1.5*k);vec4 m=modelViewMatrix*vec4(c,1.);float s=.45+2.3*k;float q=seed.z*6.28+t*(seed.y-.5)*.5;m.xy+=mat2(cos(q),-sin(q),sin(q),cos(q))*position.xy*s;gl_Position=projectionMatrix*m;}`,
        fragmentShader: `uniform float t,a;varying vec2 vUv;varying float vK;varying float vS;${NOISE}
          void main(){vec2 u=vUv-.5;float r=length(u)*2.;float f=fbm(u*2.6+vS*9.+vec2(0.,-t*.16)+fbm(u*2.+t*.07));float d=smoothstep(1.,.1,r+(.5-f)*.95)*f;
          vec3 c=mix(vec3(.20,.05,.46),vec3(.015,.25,.45),smoothstep(.35,.9,vS));c=mix(c,vec3(1.,.42,.08),pow(1.-vK,5.)*.85);gl_FragColor=vec4(c*(.35+f*1.1),clamp(d*1.25*a*smoothstep(0.,.08,vK)*(1.-smoothstep(.62,1.,vK)),0.,.7));}` })
      return { geo, mat }
    }, [count])
    useLayoutEffect(() => () => { geo.dispose(); mat.dispose() }, [geo, mat])
    useFrame((_, dt) => {
      const t = clock.current.t
      mat.uniforms.t!.value += Math.min(dt, 0.05) * (1 + 2.6 * pulse(t, 2.6, 0.8, 2.6))
      mat.uniforms.a!.value = ease(t, 1.7, 2.5) * lerp(1, 0.3, ease(t, 3.9, 5.1)); mat.uniforms.rise!.value = ease(t, 1.7, 3.6)
    })
    return <mesh geometry={geo} material={mat} frustumCulled={false} renderOrder={3} />
  }

  function Embers({ clock, count }: { clock: ClockRef; count: number }) {
    const { geo, mat } = useMemo(() => {
      const geo = new THREE.BufferGeometry(), seed = new Float32Array(count * 4), r = (n: number) => { const x = Math.sin(n * 127.1 + 3.7) * 43758.5453; return x - Math.floor(x) }
      for (let i = 0; i < count; i++) seed.set([r(i) * 6.283, r(i + 0.3), r(i + 0.6), r(i + 0.9)], i * 4)
      geo.setAttribute('position', new THREE.BufferAttribute(new Float32Array(count * 3), 3)); geo.setAttribute('seed', new THREE.BufferAttribute(seed, 4))
      const mat = shader({ uniforms: { t: { value: 0 }, a: { value: 0 }, b: { value: 0 }, px: { value: 1 } },
        vertexShader: `attribute vec4 seed;uniform float t,b,px;varying float vA;varying vec3 vC;void main(){float k=fract(seed.z+t*(.05+.08*seed.w));float a=seed.x+t*(.5+seed.w*.7)+k*5.5;float r=(.12+2.5*pow(k,.7)*(.45+seed.y))*(1.+b*1.3);
          vec3 p=vec3(cos(a)*r,-2.2+k*5.6,sin(a)*r*.8);vA=sin(k*3.1416)*max(.05,.4+.6*sin(t*3.+seed.x*9.));vC=mix(vec3(1.,.5,.1),vec3(.45,.35,1.),step(.86,seed.w));vec4 m=modelViewMatrix*vec4(p,1.);gl_Position=projectionMatrix*m;gl_PointSize=min(44.,(4.+17.*seed.w*seed.w)*px*(8./-m.z));}`,
        fragmentShader: `uniform float a;varying float vA;varying vec3 vC;void main(){float d=length(gl_PointCoord-.5)*2.;float g=pow(max(0.,1.-d),2.8);gl_FragColor=vec4(vC*(1.+g*3.),g*vA*a);}` })
      return { geo, mat }
    }, [count])
    useLayoutEffect(() => () => { geo.dispose(); mat.dispose() }, [geo, mat])
    useFrame(({ gl, size }, dt) => {
      const t = clock.current.t, u = mat.uniforms
      u.t!.value += Math.min(dt, 0.05) * (0.5 + 2.2 * pulse(t, 3.4, 1.4, 2)); u.a!.value = ease(t, 1.7, 2.8) * lerp(1, 0.7, ease(t, 7, 9)); u.b!.value = pulse(t, 5.6, 0.3, 1.6); u.px!.value = (gl.getPixelRatio() * size.height) / 900
    })
    return <points geometry={geo} material={mat} frustumCulled={false} renderOrder={4} />
  }

  /** Light fanning up out of the lamp, the ring that runs across the floor, and the ember that starts it all. */
  function Light({ clock }: { clock: ClockRef }) {
    const spark = useRef<Three.Mesh>(null), lampLight = useRef<Three.PointLight>(null), key = useRef<Three.SpotLight>(null), rimA = useRef<Three.PointLight>(null), rimB = useRef<Three.PointLight>(null), face = useRef<Three.PointLight>(null)
    const mats = useMemo(() => ({
      rays: shader({ side: THREE.DoubleSide, uniforms: { t: { value: 0 }, a: { value: 0 } }, vertexShader: FLAT, fragmentShader: `uniform float t,a;varying vec2 vUv;${NOISE}
        void main(){vec2 u=vec2((vUv.x-.5)*2.,vUv.y);float an=u.x/(.06+u.y*.95);float f=smoothstep(1.,.0,abs(an));float s=.35+.65*n(vec2(an*7.+t*.25,t*.2))*n(vec2(an*15.-t*.3,3.))*2.;
        vec3 c=mix(vec3(1.,.55,.16),vec3(.42,.2,1.),smoothstep(.05,.75,u.y));gl_FragColor=vec4(c*1.3,f*s*pow(1.-u.y,1.35)*a);}` }),
      ring: shader({ side: THREE.DoubleSide, uniforms: { k: { value: 0 }, a: { value: 0 } }, vertexShader: FLAT, fragmentShader: `uniform float k,a;varying vec2 vUv;${NOISE}
        void main(){vec2 u=(vUv-.5)*2.;float r=length(u);float e=r-k+.03*(fbm(u*9.)-.5);float d=exp(-e*e*900.)+.35*exp(-max(0.,-e)*9.)*step(e,0.);gl_FragColor=vec4(mix(vec3(1.,.6,.2),vec3(.35,.3,1.),k)*2.,d*a*smoothstep(1.,.7,r));}` }),
      dot: shader({ uniforms: { a: { value: 1 } }, vertexShader: FLAT, fragmentShader: `uniform float a;varying vec2 vUv;void main(){float d=length(vUv-.5)*2.;float g=pow(max(0.,1.-d),3.);gl_FragColor=vec4(vec3(1.,.62,.22)*(1.+g*6.),g*a);}` }),
    }), [])
    useLayoutEffect(() => () => Object.values(mats).forEach((m) => m.dispose()), [mats])
    const from = useMemo(() => new THREE.QuadraticBezierCurve3(new THREE.Vector3(-1.3, -1.2, 0.5), new THREE.Vector3(0.5, -1.0, 1.3), new THREE.Vector3(1.37, FLOOR + 0.92, 0)), [])
    useFrame(({ camera }, dt) => {
      const t = clock.current.t, fall = clamp(t / 1.7, 0, 1), flick = 1 + 0.12 * Math.sin(t * 17) + 0.08 * Math.sin(t * 29), hit = pulse(t, 1.78, 0.08, 0.9), cast = pulse(t, 5.45, 0.2, 1.3)
      if (spark.current) { from.getPoint(fall ** 1.7, spark.current.position); spark.current.quaternion.copy(camera.quaternion); spark.current.visible = t < 1.8; spark.current.scale.setScalar(0.55 + 0.12 * Math.sin(t * 30)) }
      mats.rays.uniforms.t!.value += dt; mats.rays.uniforms.a!.value = 0.75 * pulse(t, 3.2, 1.3, 2.6) + 0.1 * ease(t, 2, 4)
      const k = clamp((t - 5.35) / 1.7, 0, 1); mats.ring.uniforms.k!.value = 1 - (1 - k) ** 2.2; mats.ring.uniforms.a!.value = k > 0 && k < 1 ? (1 - k) ** 0.8 : 0
      if (lampLight.current) {
        const lit = ease(t, 1.68, 1.9)
        if (t < 1.75 && spark.current) lampLight.current.position.copy(spark.current.position); else lampLight.current.position.set(lerp(1.35, 0.15, ease(t, 1.9, 2.8)), lerp(-1.7, -1.75, lit), 0.55)
        lampLight.current.intensity = (lerp(1.6, 7, lit) + hit * 30 + cast * 12) * flick
      }
      const born = ease(t, 3.6, 5.6)
      if (key.current) key.current.intensity = 105 * born
      if (face.current) face.current.intensity = 5 * born
      if (rimA.current) rimA.current.intensity = 9 + 85 * ease(t, 2.6, 4.4) + cast * 60
      if (rimB.current) rimB.current.intensity = 2 + 60 * ease(t, 2.6, 4.4)
    })
    return (
      <>
        <pointLight ref={lampLight} color="#ff9a3a" distance={14} decay={1.7} />
        <spotLight ref={key} position={[-3.6, 4.6, 5.6]} angle={0.42} penumbra={1} color="#ffd9a6" decay={1.8} distance={22} />
        <pointLight ref={face} position={[0.6, 2.2, 2.6]} color="#ffb877" decay={1.6} distance={8} />
        <pointLight ref={rimA} position={[2.3, 2.7, -2.4]} color="#7a3dff" decay={1.7} distance={18} /><pointLight ref={rimB} position={[-2.8, 0.7, -2.1]} color="#0a9be0" decay={1.7} distance={18} />
        <mesh ref={spark} material={mats.dot} renderOrder={6}><planeGeometry /></mesh>
        <mesh position={[0, 1.15, -0.9]} material={mats.rays} renderOrder={1}><planeGeometry args={[7, 6.8]} /></mesh>
        <mesh position={[0, FLOOR + 0.012, 0]} rotation={[-Math.PI / 2, 0, 0]} material={mats.ring} renderOrder={2}><planeGeometry args={[22, 22]} /></mesh>
      </>
    )
  }

  function Dishes({ clock, count }: { clock: ClockRef; count: number }) {
    const tex = useTexture(DISHES.slice(0, count).map((d) => `/food/${d}-cut.webp`), (t) => { for (const x of [t].flat()) { x.colorSpace = THREE.SRGBColorSpace; x.anisotropy = 8 } })
    const g = useRef<Three.Group>(null)
    useFrame(() => {
      const t = clock.current.t
      g.current?.children.forEach((o, i) => {
        const a = (i / count) * Math.PI * 2 + t * 0.15, z = Math.sin(a), on = ease(t, 8.4 + i * 0.22, 9.4 + i * 0.22)
        o.visible = on > 0.001; o.position.set(Math.cos(a) * 1.95, -0.35 + Math.sin(t * 0.9 + i * 2) * 0.1 - z * 0.4 - (1 - on) * 0.8, z * 1.2); o.scale.set(1.25, 1, 1).multiplyScalar((1.05 + z * 0.18) * on); o.rotation.z = Math.sin(t * 0.6 + i) * 0.05; o.renderOrder = z > 0 ? 5 : 0
      })
    })
    return <group ref={g}>{tex.map((m, i) => <mesh key={i}><planeGeometry /><meshBasicMaterial map={m} color="#c9bfd0" transparent alphaTest={0.02} depthWrite={false} /></mesh>)}</group>
  }

  const GRADE = {
    uniforms: { tDiffuse: { value: null }, t: { value: 0 }, fade: { value: 0 }, ab: { value: 0 }, px: { value: 1 } }, vertexShader: FLAT,
    fragmentShader: `uniform sampler2D tDiffuse;uniform float t,fade,ab;varying vec2 vUv;float h(vec2 p){return fract(sin(dot(p,vec2(12.9898,78.233)))*43758.5453);}
      void main(){vec2 d=vUv-.5;float r=dot(d,d);vec2 o=d*r*(.004+ab);vec3 c=vec3(texture2D(tDiffuse,vUv+o).r,texture2D(tDiffuse,vUv).g,texture2D(tDiffuse,vUv-o).b);
      c=mix(c,c*c*(3.-2.*c),.35);c*=1.-smoothstep(.12,.62,r)*.75;c+=(h(vUv*vec2(1920.,1080.)+fract(t)*91.)-.5)*.022;gl_FragColor=vec4(max(c,vec3(0.))*fade,1.);}`,
  }

  function Shot({ play, hold, skip, onPhase }: { play: boolean; hold: boolean; skip: number; onPhase: (p: Phase) => void }) {
    const clock = useRef<Clock>({ t: play ? 0 : END, fade: 0 })
    const { gl, scene, camera, size, setDpr, viewport } = useThree()
    const [mode, setMode] = react.useState<GenieMode>('idle')
    const reduced = useReducedMotion(), q = useMemo(quality, []), strong = q.particles > 500
    const reveal = useRef({ portal: 1, smoke: 1, genie: 1, energy: 0 }), genie = useRef<Three.Group>(null), wall = useRef<Three.MeshBasicMaterial>(null)
    const palace = useTexture('/scene/palace.webp', (t) => { t.colorSpace = THREE.SRGBColorSpace })
    const cut = useMemo(() => ({ y: { value: -3 }, on: { value: 1 } }), [])
    const at = useRef<number[]>([]), said = useRef<string>(''), pace = useRef({ slow: 0, n: 0, level: 0 }), look = useMemo(() => new THREE.Vector3(), [])

    // Sharp up to a 4K-wide frame. Steps down by itself if the graphics chip can't keep up.
    const best = Math.min(window.devicePixelRatio || 1, strong ? 2 : 1.4, 3840 / Math.max(1, size.width))
    useLayoutEffect(() => setDpr(best), [best, setDpr])

    const post = useMemo(() => {
      const target = new THREE.WebGLRenderTarget(4, 4, { type: THREE.HalfFloatType, samples: strong ? 4 : 0 }), c = new EffectComposer(gl, target)
      const bloom = new UnrealBloomPass(new THREE.Vector2(256, 256), 0.5, 0.6, 0.82), grade = new ShaderPass(GRADE)
      c.addPass(new RenderPass(scene, camera)); c.addPass(bloom); c.addPass(new OutputPass()); c.addPass(grade)
      return { c, bloom, grade }
    }, [gl, scene, camera, strong])
    useLayoutEffect(() => () => { post.c.passes.forEach((p) => p.dispose()); post.c.dispose() }, [post])
    useLayoutEffect(() => { post.c.setPixelRatio(viewport.dpr); post.c.setSize(size.width, size.height) }, [post, size.width, size.height, viewport.dpr])

    // Teach Genie's materials to form from the tail upwards with a burning edge. Cloned, so other pages keep the plain ones.
    useLayoutEffect(() => {
      const made: Three.Material[] = []
      genie.current?.traverse((o) => {
        const mesh = o as Three.Mesh
        if (!mesh.isMesh) return
        const m = (mesh.material as Three.MeshStandardMaterial).clone()
        m.onBeforeCompile = (s) => {
          s.uniforms.cutY = cut.y; s.uniforms.cutOn = cut.on
          s.vertexShader = s.vertexShader.replace('#include <common>', '#include <common>\nvarying vec3 vW;').replace('#include <project_vertex>', '#include <project_vertex>\nvW=(modelMatrix*vec4(transformed,1.)).xyz;')
          s.fragmentShader = s.fragmentShader.replace('#include <common>', `#include <common>\nvarying vec3 vW;uniform float cutY,cutOn;${NOISE}`)
            .replace('#include <clipping_planes_fragment>', '#include <clipping_planes_fragment>\nfloat edge=cutY-vW.y+(fbm(vW.xy*4.+vW.z*3.)-.5)*.9;if(cutOn>.5&&edge<0.)discard;')
            .replace('#include <emissivemap_fragment>', '#include <emissivemap_fragment>\nif(cutOn>.5){totalEmissiveRadiance+=vec3(1.,.42,.08)*6.*exp(-edge*14.)+vec3(.3,.12,1.)*.8*exp(-edge*3.2);}')
        }
        m.customProgramCacheKey = () => 'twiggy-form'
        mesh.material = m; made.push(m)
      })
      return () => made.forEach((m) => m.dispose())
    }, [cut])

    useLayoutEffect(() => { if (skip) { clock.current.t = Math.max(clock.current.t, END); clock.current.fade = 0 } }, [skip])

    useFrame(({ camera: cam, pointer }, raw) => {
      const dt = Math.min(raw, 0.05), c = clock.current
      c.t += reduced || hold ? 0 : dt; c.fade = hold ? 0 : reduced ? 1 : Math.min(1, c.fade + dt * 1.4)
      const t = c.t, phase: Phase = t < 5.9 ? 'dark' : t < 8.6 ? 'title' : 'hero'
      if (phase !== said.current) { said.current = phase; onPhase(phase) }
      const want: GenieMode = t > 4.9 && t < 6.5 ? 'tool' : t > 3.4 && t < 4.9 ? 'thinking' : 'idle'
      if (want !== mode) setMode(want)
      if (genie.current) genie.current.visible = t > 2.6
      cut.y.value = lerp(-2.7, 3.7, ease(t, 2.7, 5.2)); cut.on.value = t < 5.6 ? 1 : 0

      // Camera: the shot list, then the landing-page framing, which depends on the shape of the window.
      const wide = size.width >= 768, aspect = size.width / size.height, o = at.current
      shotAt(SHOTS, Math.min(t, 8.5), o)
      const f = aspect < 1 ? Math.min(1.75, 0.85 / aspect) : 1
      for (const i of [1, 2, 3]) o[i] = lerp(o[i + 3]!, o[i]!, f)
      o[2] = Math.max(FLOOR + 0.35, o[2]!)
      const home = wide ? [0, 0.1, 0.55, 11.6, 0, 0.2, 0, 34] : [0, 0, -1.6, 21, 0, -2.75, 0, 32], side = wide ? -Math.min(2.5, aspect * 1.35) : 0, h = ease(t, 8.3, END)
      for (let i = 1; i < 8; i++) o[i] = lerp(o[i]!, home[i]! + (i === 1 || i === 4 ? side : 0), h)
      const scroll = Math.min(1, window.scrollY / Math.max(1, window.innerHeight)) * h, shake = pulse(t, 5.5, 0.08, 0.7) * 0.035 + pulse(t, 1.8, 0.05, 0.4) * 0.012
      const p = cam as Three.PerspectiveCamera, k = h > 0.98 ? 3.5 : 60
      p.position.set(damp(p.position.x, o[1]! + pointer.x * 0.35 * h, k, dt || 1) + Math.sin(t * 61) * shake, damp(p.position.y, o[2]! + pointer.y * 0.18 * h + scroll * 0.5, k, dt || 1) + Math.sin(t * 73) * shake, damp(p.position.z, o[3]! - scroll * 1.6, k, dt || 1))
      p.fov = o[7]!; p.updateProjectionMatrix(); p.lookAt(look.set(o[4]!, o[5]!, o[6]!))

      if (wall.current) wall.current.color.setRGB(0.5, 0.36, 0.52).multiplyScalar(0.02 + 0.4 * ease(t, 5.4, 7.2))
      scene.environmentIntensity = 0.12 + 0.5 * ease(t, 2.4, 5.6)
      post.bloom.strength = 0.42 + 0.9 * pulse(t, 1.8, 0.08, 0.8) + 0.55 * pulse(t, 5.45, 0.15, 1.1)
      const u = post.grade.uniforms as Record<string, { value: number }>
      u.t!.value = t; u.fade!.value = c.fade; u.ab!.value = 0.03 * pulse(t, 5.45, 0.1, 0.9)

      const w = pace.current
      if (raw < 0.5) { w.slow += raw; w.n++ }
      if (w.n >= 45) { if (w.slow / w.n > 1 / 34 && w.level < 3) { w.level++; setDpr(Math.max(0.75, best * [1, 0.75, 0.55, 0.42][w.level]!)); if (w.level === 3) post.bloom.enabled = false } w.slow = w.n = 0 }
      post.c.render(dt)
    }, 1)

    const lens = size.width / size.height, back = 26 * Math.max(1, lens / 1.78)
    return (
      <>
        <color attach="background" args={['#030109']} /><fogExp2 attach="fog" args={['#070314', 0.034]} />
        <Environment resolution={128} frames={1}>
          <color attach="background" args={['#05020e']} />
          <Lightformer intensity={6} color="#ffd9a0" position={[-3, 3, 4]} scale={[2.5, 1.6, 1]} /><Lightformer intensity={5} color="#7a3dff" position={[4, 1, -1]} scale={[1.6, 5, 1]} />
          <Lightformer intensity={4} color="#4d5cff" position={[-4, 0, -2]} scale={[1.4, 5, 1]} /><Lightformer intensity={5} color="#ff9a3a" position={[0, -3, 2]} scale={[4, 0.8, 1]} />
        </Environment>
        <mesh position={[0, 2.2, -11]} scale={[back, back * 0.5625, 1]}><planeGeometry /><meshBasicMaterial ref={wall} map={palace} fog={false} color="#000" /></mesh>
        <mesh position={[0, FLOOR, 0]} rotation={[-Math.PI / 2, 0, 0]}><planeGeometry args={[60, 34]} />
          {strong ? <MeshReflectorMaterial resolution={768} mirror={0.55} mixBlur={6} mixStrength={5} blur={[260, 90]} roughness={0.75} metalness={0.5} color="#0b0620" depthScale={0.6} minDepthThreshold={0.4} maxDepthThreshold={1.3} />
            : <meshStandardMaterial color="#0b0620" roughness={0.35} metalness={0.7} />}</mesh>
        <Light clock={clock} /><Lamp clock={clock} />
        <group ref={genie}><GenieModel mode={mode} reveal={reveal} /></group>
        <Plume clock={clock} count={strong ? 46 : 24} /><Embers clock={clock} count={strong ? 1100 : 380} /><Dishes clock={clock} count={q.dishes} />
      </>
    )
  }

  return {
    default: function Cinematic({ play, hold, skip, onPhase, poster, onUnavailable }: { play: boolean; hold: boolean; skip: number; onPhase: (p: Phase) => void; poster: React.ReactNode; onUnavailable: () => void }) {
      return <Stage poster={poster} camera={[1.7, -1.95, 3.5]} fov={30} onUnavailable={onUnavailable}><Shot play={play} hold={hold} skip={skip} onPhase={onPhase} /></Stage>
    },
  }
})

/* --------------------------------------------------------------- the page */

const CUISINES: [string, string][] = [
  ['Hyderabadi', 'Rice sealed under dough and opened at the table'], ['South Indian', 'Batter that ferments overnight, griddles that never cool'], ['Street Food', 'Everything crunchy, sour and gone in one bite'],
  ['North Indian', 'Clay ovens, slow lentils and a lot of butter'], ['Coastal', 'Coconut, kokum and the morning catch'], ['Chinese', 'Wok smoke and chilli vinegar, the way India likes it'], ['Jain', 'No onion, no garlic, nothing missing'],
]
const STEPS: [string, string][] = [
  ['Say what you feel like', '“Something spicy under ₹300 in 30 minutes, no peanuts, I’m vegetarian.”'],
  ['Genie searches real menus', 'It reads prices, prep times and allergen lists from restaurants open near you, and shows each step as it works.'],
  ['You check the bill', 'Every dish, fee and rupee, against your budget and your allergies. Change anything by asking.'],
  ['Nothing is ordered until you say yes', 'Your approval is tied to that exact bill. If a price or a dish changes, it asks again.'],
]

const seen = () => { try { return !!sessionStorage.getItem('twiggy.opening') } catch { return false } }
const wasMuted = () => { try { return localStorage.getItem('twiggy.muted') === '1' } catch { return false } }

/**
 * Background music. Browsers refuse sound until the visitor clicks or presses a key, so when playback is refused the opening waits
 * behind a "Begin" button. That one click lets picture and sound start together. A missing file never blocks the page.
 */
function useMusic(waitForSound: boolean) {
  const audio = useRef<HTMLAudioElement | null>(null), button = useRef<HTMLButtonElement>(null)
  const [muted, setMuted] = useState(wasMuted)
  const [works, setWorks] = useState(false)
  const [gate, setGate] = useState<'wait' | 'ask' | 'open'>(waitForSound && !muted ? 'wait' : 'open')
  const first = useRef({ muted, waitForSound })

  const play = useCallback(async () => {
    try { await audio.current?.play(); setWorks(true); return 'ok' } catch (e) { return (e as Error).name }
  }, [])

  useEffect(() => {
    const a = new Audio(MUSIC)
    a.loop = LOOP; a.volume = VOLUME; a.muted = first.current.muted; a.preload = 'auto'
    audio.current = a
    let live = true
    const broken = () => { if (live) { setWorks(false); setGate('open'); console.warn(`No playable music at ${MUSIC}. Put your file in frontend/public${MUSIC}.`) } }
    a.addEventListener('error', broken)
    const wake = (e: Event) => { if (!button.current?.contains(e.target as Node)) void play() } // first click or key anywhere
    const slow = setTimeout(() => live && setGate((g) => (g === 'wait' ? 'open' : g)), 3000) // a large file must not hold up the page
    void play().then((r) => {
      if (!live) return
      if (r === 'NotAllowedError') { setWorks(true); setGate((g) => (g === 'wait' ? 'ask' : g)); addEventListener('pointerdown', wake, { once: true }); addEventListener('keydown', wake, { once: true }) }
      else setGate('open')
    })
    return () => { live = false; clearTimeout(slow); removeEventListener('pointerdown', wake); removeEventListener('keydown', wake); a.removeEventListener('error', broken); a.pause(); a.removeAttribute('src'); audio.current = null }
  }, [play])

  const toggle = () => {
    const a = audio.current
    if (!a) return
    const quiet = !a.muted && !a.paused
    a.muted = quiet; setMuted(quiet)
    if (!quiet) void play()
    try { localStorage.setItem('twiggy.muted', quiet ? '1' : '0') } catch { /* fine */ }
  }
  const restart = () => { if (audio.current) { audio.current.currentTime = 0; void play() } }
  const begin = () => { restart(); setGate('open') }
  return { works, muted, gate, toggle, restart, begin, button }
}

const DARK = { background: 'radial-gradient(60rem 36rem at 85% 0%, #2a125f66, transparent 70%), radial-gradient(46rem 30rem at 0% 55%, #06506f33, transparent 70%), linear-gradient(#05020e, #0a0520 45%, #05020e)' }

export default function Landing() {
  useTitle('')
  const user = useStore((s) => s.user)
  const nav = useNavigate()
  const reduced = useReducedMotion()
  const wide = useMedia('(min-width: 768px)')
  const [take, setTake] = useState(0) // each replay is a fresh take
  const [play, setPlay] = useState(() => !seen())
  const [phase, setPhase] = useState<Phase>(play ? 'dark' : 'hero')
  const [skip, setSkip] = useState(0)
  const opening = play && !reduced && phase !== 'hero'
  const music = useMusic(opening)
  const held = opening && music.gate !== 'open'
  const onPhase = useCallback((p: Phase) => { setPhase(p); if (p === 'hero') try { sessionStorage.setItem('twiggy.opening', '1') } catch { /* fine */ } }, [])
  const finish = useCallback(() => { setSkip((n) => n + 1); onPhase('hero') }, [onPhase])
  const go = (to: string) => nav(user ? to : '/register', { state: { from: to } })

  useEffect(() => { // no scrolling during the opening, and never a stuck screen if graphics fail to load
    if (!opening || held) return
    window.scrollTo(0, 0)
    document.body.style.overflow = 'hidden'
    const keys = (e: KeyboardEvent) => { if (e.key === 'Escape') finish() }
    const late = setTimeout(finish, 25000)
    addEventListener('keydown', keys)
    return () => { document.body.style.overflow = ''; removeEventListener('keydown', keys); clearTimeout(late) }
  }, [opening, held, finish])

  const poster = opening ? <div className="absolute inset-0 bg-[#030109]" /> : <img src={wide ? '/scene/hero.webp' : '/scene/hero-tall.webp'} alt="" className="absolute inset-0 size-full object-cover brightness-[.45]" />
  const rise = (d: number) => ({ initial: false as const, animate: opening ? { opacity: 0, y: 26 } : { opacity: 1, y: 0 }, transition: { duration: opening ? 0 : 0.9, delay: opening ? 0 : d, ease: 'easeOut' as const } })

  return (
    <div style={DARK}>
      <section className={`relative isolate flex flex-col overflow-hidden ${opening ? 'h-dvh' : 'min-h-[46rem] md:h-dvh md:min-h-[40rem]'}`}>
        <div className="absolute inset-0 -z-10 bg-[#030109]">
          <Suspense fallback={poster}><CinematicStage key={take} play={play && !reduced} hold={held} skip={skip} onPhase={onPhase} onUnavailable={finish} poster={poster} /></Suspense>
          <motion.div {...rise(0)} className="absolute inset-0 bg-[linear-gradient(to_top,#05020e_6%,#05020ee0_40%,transparent_62%)] md:bg-[linear-gradient(90deg,#05020ed9_4%,#05020e8c_36%,transparent_60%),linear-gradient(to_top,#05020e,transparent_20%)]" />
        </div>

        <motion.header {...rise(0.5)} className="absolute inset-x-0 top-0 z-20" inert={opening}>
          <div className="mx-auto flex h-20 max-w-7xl items-center gap-3 px-5 sm:px-8">
            <Logo className="mr-auto" />
            <nav className="hidden items-center gap-1 lg:flex" aria-label="Page sections">
              {[['#flavours', 'Flavours'], ['#how', 'How it works'], ['#restaurants', 'Restaurants']].map(([h, t]) => <a key={h} href={h} className="rounded-lg px-4 py-2 font-semibold hover:bg-white/10">{t}</a>)}
            </nav>
            {user ? <Link to="/home" className="btn btn-glass btn-sm">Open the app</Link> : <Link to="/login" className="btn btn-glass btn-sm">Sign in</Link>}
          </div>
        </motion.header>

        <div className="mx-auto mt-auto w-full max-w-7xl px-5 pb-10 pt-[24rem] sm:px-8 md:my-auto md:py-24" inert={opening}>
          <motion.h1 {...rise(0.15)} className="max-w-[11ch] text-[clamp(2.9rem,6.6vw,6.8rem)] leading-[0.95]">A world of flavour. A touch of magic.</motion.h1>
          <motion.p {...rise(0.4)} className="mt-6 max-w-[34rem] text-lg text-ivory/90 sm:text-xl">Tell Genie your craving, your budget and what you can’t eat. It finds the dish, builds the bill, and orders only when you say yes.</motion.p>
          <motion.div {...rise(0.6)} className="mt-8 flex flex-wrap items-center gap-3">
            <button type="button" className="btn btn-gold px-7 text-lg" onClick={() => go('/genie')}>Meet your Genie</button>
            <a href="#flavours" className="btn btn-glass px-7 text-lg">Explore flavours<ArrowDown className="size-5" /></a>
            {!reduced && <button type="button" className="inline-flex min-h-11 items-center gap-2 px-2 font-semibold text-ivory/80 hover:text-gold" onClick={() => { setPlay(true); setPhase('dark'); setTake((n) => n + 1); setSkip(0); music.restart() }}><RotateCcw className="size-4" />Replay the entrance</button>}
          </motion.div>
        </div>

        <AnimatePresence>
          {opening && (
            <motion.div key="film" className="absolute inset-0 z-30" exit={{ opacity: 0 }} transition={{ duration: 0.7 }}>
              <motion.i className="absolute inset-x-0 top-0 block h-[9vh] bg-black" exit={{ y: '-100%' }} transition={{ duration: 0.8 }} /><motion.i className="absolute inset-x-0 bottom-0 block h-[9vh] bg-black" exit={{ y: '100%' }} transition={{ duration: 0.8 }} />
              {phase === 'title' && (
                <div className="absolute inset-x-0 bottom-[9vh] bg-[linear-gradient(to_top,#030109f2_25%,#030109a6_60%,transparent)] px-4 pb-[4vh] pt-[14vh] text-center">
                  <motion.p initial={{ opacity: 0, scale: 1.18, filter: 'blur(14px)' }} animate={{ opacity: 1, scale: 1, filter: 'blur(0px)', backgroundPosition: ['130% 0', '-30% 0'] }} transition={{ duration: 1.1, ease: 'easeOut', backgroundPosition: { duration: 2.3, delay: 0.3 } }}
                    className="bg-[linear-gradient(100deg,transparent_42%,#fffbe8_50%,transparent_58%),linear-gradient(#ffe9b0,#f3a629_48%,#a85c08)] bg-[length:220%_100%,100%_100%] bg-clip-text font-display text-[clamp(3.4rem,11.5vw,11rem)] leading-[1.05] text-transparent drop-shadow-[0_6px_30px_#000c]">Twiggy Genie</motion.p>
                  <motion.p initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ delay: 0.7, duration: 0.9 }} className="mt-1 text-xl text-ivory drop-shadow-[0_2px_10px_#000] sm:text-2xl">A world of flavour. A touch of magic.</motion.p>
                </div>
              )}
              {music.gate === 'ask' && (
                <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ duration: 0.8 }} className="absolute inset-0 grid place-content-center gap-7 bg-[#030109] text-center">
                  <Logo className="mx-auto text-2xl sm:text-4xl" />
                  <button type="button" autoFocus onClick={music.begin} className="btn btn-gold mx-auto px-9 text-lg"><Play className="size-5 fill-current" />Begin</button>
                  <p className="text-ivory/80">Best with sound on</p>
                </motion.div>
              )}
              {!held && <button type="button" onClick={finish} className="absolute right-4 top-[calc(9vh+0.5rem)] min-h-11 rounded-lg px-4 font-semibold text-ivory/80 hover:bg-white/10 hover:text-white">Skip</button>}
            </motion.div>
          )}
        </AnimatePresence>
      </section>

      {music.works && !held && (
        <button ref={music.button} type="button" onClick={music.toggle} aria-pressed={music.muted}
          className="fixed bottom-5 right-5 z-40 inline-flex min-h-11 items-center gap-2 rounded-full bg-[#140a33]/85 px-4 font-semibold text-ivory shadow-plate ring-1 ring-gold/50 backdrop-blur hover:bg-[#23124f]">
          {music.muted ? <><VolumeX className="size-5" />Unmute</> : <><Volume2 className="size-5 text-gold" />Mute</>}
        </button>
      )}

      {!opening && <>
      <Flavours open={(c) => go(`/restaurants?cuisine=${encodeURIComponent(c)}`)} />

      <section id="how" className="scroll-mt-6 border-y border-white/10 bg-[#0b0620] py-20 sm:py-28">
        <div className="mx-auto grid max-w-7xl gap-14 px-5 sm:px-8 lg:grid-cols-[1fr_1.15fr] lg:gap-20">
          <div>
            <h2 className="max-w-[12ch] text-5xl sm:text-6xl">From craving to doorstep</h2>
            <ol className="mt-10 space-y-8">
              {STEPS.map(([t, d], i) => (
                <li key={t} className="grid grid-cols-[3rem_1fr] gap-4">
                  <span className="font-display text-5xl leading-none text-gold" aria-hidden="true">{i + 1}</span>
                  <div><h3 className="text-2xl">{t}</h3><p className="mt-1.5 max-w-[46ch] text-lg">{d}</p></div>
                </li>
              ))}
            </ol>
          </div>
          <figure className="self-center">
            <div className="rounded-3xl bg-[#140a33] p-5 shadow-plate ring-1 ring-white/12 sm:p-8">
              <p className="ml-auto w-fit max-w-[85%] rounded-2xl rounded-br-md bg-violet px-5 py-3 text-lg">Something spicy under ₹300 in 30 minutes. No peanuts, I’m vegetarian.</p>
              <ul className="my-5 space-y-2 border-l-2 border-gold/60 pl-4 text-ivory/90">
                {['Searched restaurants', 'Added a dish to your cart', 'Checked the bill'].map((x) => <li key={x} className="flex items-center gap-2"><Check className="size-4 text-gold" />{x}</li>)}
              </ul>
              <p className="w-fit max-w-[88%] rounded-2xl rounded-bl-md bg-white/10 px-5 py-3 text-lg">I picked a Mysore Masala Dosa. It has no peanuts listed, and arrives in about 24 minutes. Shall I place the order?</p>
              <p className="ml-auto mt-5 w-fit rounded-2xl rounded-br-md bg-violet px-5 py-3 text-lg">Make it two.</p>
            </div>
            <figcaption className="mt-3 text-center text-ivory/75">An example conversation</figcaption>
          </figure>
        </div>
      </section>

      <Featured open={(r) => go(`/restaurants/${r}`)} />

      <section className="relative overflow-hidden py-24">
        <div className="mx-auto grid max-w-7xl items-center gap-12 px-5 sm:px-8 lg:grid-cols-[0.8fr_1fr]">
          <img src="/scene/genie.webp" alt="Genie, a violet character in a gold turban and coral waistcoat, waving" className="mx-auto max-h-[34rem]" loading="lazy" />
          <div>
            <h2 className="max-w-[14ch] text-5xl sm:text-6xl">Magic, with rules it can’t break</h2>
            <dl className="mt-9 space-y-6 text-lg">
              {[['Your diet and allergies', 'Checked by the server on every dish, every time. Genie can’t talk its way past them. If a restaurant hasn’t published allergens, we say so instead of guessing.'],
                ['Your budget', 'Fees and tax included. Going over needs your approval, and orders above ₹2,000 always need an extra yes.'],
                ['Your other assistants', 'Connect Claude, Cursor or any MCP client and order from there, with the same rules and the same cart.']].map(([t, d]) => (
                <div key={t} className="border-t border-white/20 pt-5"><dt className="font-display text-2xl text-gold">{t}</dt><dd className="mt-1 max-w-[56ch] text-ivory/90">{d}</dd></div>
              ))}
            </dl>
            <button type="button" className="btn btn-gold mt-10 px-7 text-lg" onClick={() => go('/genie')}>Meet your Genie</button>
          </div>
        </div>
      </section>

      <footer className="border-t border-white/12 bg-[#05020e]">
        <div className="mx-auto flex max-w-7xl flex-wrap items-end gap-x-12 gap-y-6 px-5 py-12 sm:px-8">
          <div className="mr-auto max-w-md"><Logo /><p className="mt-4 text-ivory/80">Payments and deliveries in this version are simulated. Food pictures are illustrations.</p></div>
          <nav className="flex flex-wrap gap-x-6 gap-y-2 font-semibold" aria-label="Footer">
            <a href="#flavours" className="py-1 hover:text-gold">Flavours</a><a href="#how" className="py-1 hover:text-gold">How it works</a><Link to="/login" className="py-1 hover:text-gold">Sign in</Link><Link to="/register" className="py-1 hover:text-gold">Create account</Link>
          </nav>
        </div>
      </footer>
      </>}
    </div>
  )
}

/** A row of palace windows. The one you point at opens. */
function Flavours({ open }: { open: (c: string) => void }) {
  const [on, setOn] = useState(0)
  return (
    <section id="flavours" className="scroll-mt-4 pb-24 pt-16 sm:pt-20">
      <div className="mx-auto max-w-7xl px-5 sm:px-8">
        <h2 className="max-w-[16ch] text-5xl sm:text-6xl">Seven kitchens behind seven windows</h2>
      </div>
      <div className="scrollbar-none mx-auto mt-10 flex max-w-7xl snap-x gap-3 overflow-x-auto px-5 sm:px-8 lg:gap-4">
        {CUISINES.map(([c, d], i) => (
          <button key={c} type="button" onClick={() => open(c)} onMouseEnter={() => setOn(i)} onFocus={() => setOn(i)}
            className={`group relative h-[27rem] w-60 shrink-0 snap-center text-left transition-[flex-grow] duration-500 ease-out lg:w-0 lg:min-w-0 lg:shrink ${on === i ? 'lg:grow-[3.4]' : 'lg:grow'}`}>
            <span className="arch absolute inset-0 bg-gold" /><span className="arch absolute inset-[5px] overflow-hidden bg-midnight">
              <img src={cuisineArt(c)} alt="" loading="lazy" className={`absolute left-1/2 top-0 h-full w-auto max-w-none -translate-x-1/2 object-cover transition duration-500 ${on === i ? 'lg:scale-105' : 'lg:opacity-75'}`} />
              <span className="absolute inset-0 bg-gradient-to-t from-midnight via-midnight/45 to-transparent to-65%" />
            </span>
            <span className="absolute inset-x-5 bottom-5">
              <span className={`block font-display text-3xl leading-tight ${on === i ? '' : 'lg:text-2xl'}`}>{c}</span>
              <span className={`mt-1 block text-ivory/90 ${on === i ? 'lg:block' : 'lg:hidden'}`}>{d}</span>
            </span>
          </button>
        ))}
      </div>
    </section>
  )
}

function Featured({ open }: { open: (id: string) => void }) {
  const { data, error, loading, reload } = useLoad(() => api<Restaurant[]>('/api/public/featured?city=Hyderabad'), [])
  return (
    <section id="restaurants" className="scroll-mt-4 border-y border-white/10 bg-[#0b0620] py-20 sm:py-28">
      <div className="mx-auto max-w-7xl px-5 sm:px-8">
        <h2 className="text-5xl sm:text-6xl">Top tables in Hyderabad</h2>
        {data?.some((r) => r.data_source === 'dev_seed') && <p className="mt-3 text-lg">Sample catalogue: these restaurants are invented for development.</p>}
        {error && <p className="mt-8 text-lg" role="alert">{error} <button type="button" className="font-bold text-gold underline" onClick={reload}>Try again</button></p>}
        {!error && !loading && !data?.length && <p className="mt-8 text-lg">No restaurants are loaded yet. Import a catalogue to see them here.</p>}
        <ul className="mt-10 border-t border-gold/70">
          {(data ?? []).map((r) => (
            <li key={r.restaurant_id} className="border-b border-white/15">
              <button type="button" onClick={() => open(r.restaurant_id)} className="group grid w-full grid-cols-[5.5rem_1fr_auto] items-center gap-x-5 py-4 text-left hover:bg-white/5 sm:grid-cols-[7rem_1.1fr_1fr_auto]">
                <img src={cuisineArt(r.cuisines[0] ?? '')} alt="" className="h-20 w-full rounded-xl object-cover sm:h-22" loading="lazy" />
                <span><span className="block font-display text-2xl leading-tight group-hover:text-gold sm:text-3xl">{r.name}</span><span className="text-lg">{r.area}{!r.is_open && ', closed now'}</span></span>
                <span className="hidden text-lg sm:block">{r.cuisines.join(' and ')}{r.price_for_two ? `, ${rupees(r.price_for_two)} for two` : ''}</span>
                <span className="text-xl"><Rating value={r.rating} /></span>
              </button>
            </li>
          ))}
          {loading && Array.from({ length: 5 }, (_, i) => <li key={i} className="border-b border-white/15 py-4"><div className="h-20 animate-pulse rounded-xl bg-white/8" /></li>)}
        </ul>
      </div>
    </section>
  )
}