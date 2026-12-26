import { Environment, Lightformer } from '@react-three/drei'
import { useFrame } from '@react-three/fiber'
import { useEffect, useMemo, useRef } from 'react'
import * as THREE from 'three'

/** Values a GSAP timeline animates. Scenes read them every frame without re-rendering React. */
export interface Reveal { portal: number; smoke: number; genie: number; energy: number }
export type RevealRef = { current: Reveal }

const NOISE = /* glsl */ `
float h(vec2 p){return fract(sin(dot(p,vec2(127.1,311.7)))*43758.5453);}
float n(vec2 p){vec2 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);return mix(mix(h(i),h(i+vec2(1,0)),f.x),mix(h(i+vec2(0,1)),h(i+vec2(1,1)),f.x),f.y);}
float fbm(vec2 p){float s=0.,a=.5;for(int i=0;i<4;i++){s+=a*n(p);p=p*2.03+vec2(3.1,1.7);a*=.5;}return s;}`
/** Built by hand rather than in JSX: React Three Fiber copies a `uniforms` prop, which would cut the link to our animated values. */
function useShader(make: () => THREE.ShaderMaterialParameters & { uniforms: Record<string, THREE.IUniform> }, deps: unknown[]) {
  const m = useMemo(() => new THREE.ShaderMaterial({ transparent: true, depthWrite: false, ...make() }), deps) // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => () => m.dispose(), [m])
  return m
}
const PLANE = /* glsl */ `varying vec2 vUv;void main(){vUv=uv;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}`

const SMOKE = `uniform float t,a;uniform vec3 c1,c2;varying vec2 vUv;${NOISE}
  void main(){vec2 u=vUv-.5;float r=length(u)*2.;float f=fbm(u*3.+vec2(t*.06,-t*.10)+fbm(u*2.-t*.05));float d=smoothstep(1.,.15,r+(.5-f)*.9);
  gl_FragColor=vec4(mix(c1,c2,f*1.3)*(.85+f*1.1),clamp(d*f*1.5*a,0.,.8));}`

function Puff({ i, position, size, reveal }: { i: number; position: [number, number, number]; size: number; reveal: RevealRef }) {
  const m = useShader(() => ({ vertexShader: PLANE, fragmentShader: SMOKE, uniforms: {
    t: { value: i * 7 }, a: { value: 0 }, c1: { value: new THREE.Color(i % 2 ? '#087EAB' : '#6A35D0') }, c2: { value: new THREE.Color(i % 3 ? '#5427A8' : '#36B4F0') } } }), [i])
  useFrame((_, dt) => { m.uniforms.t!.value += Math.min(dt, 0.05); m.uniforms.a!.value = reveal.current.smoke * 0.62 })
  return <mesh position={position} scale={size} renderOrder={2} material={m}><planeGeometry /></mesh>
}

export function Smoke({ count, reveal, spread = 3.2, y = -1.9, z = 0 }: { count: number; reveal: RevealRef; spread?: number; y?: number; z?: number }) {
  return <>{Array.from({ length: count }, (_, i) => {
    const t = count > 1 ? i / (count - 1) : 0.5
    return <Puff key={i} i={i} reveal={reveal} size={3 + ((i * 53) % 10) / 6} position={[(t - 0.5) * 2 * spread, y + Math.sin(i * 2.4) * 0.35, z - 0.5 + ((i * 37) % 10) / 10]} />
  })}</>
}

export function Sparks({ count, reveal, radius = 2.1, height = 4.6 }: { count: number; reveal: RevealRef; radius?: number; height?: number }) {
  const attr = useMemo(() => {
    const rnd = (n: number) => { const x = Math.sin(n * 127.1 + 3.7) * 43758.5453; return x - Math.floor(x) }
    const seed = new Float32Array(count * 4)
    for (let i = 0; i < count; i++) seed.set([rnd(i) * 6.283, 0.55 + rnd(i + 0.3) * 0.9, rnd(i + 0.6), rnd(i + 0.9)], i * 4)
    return { seed, pos: new Float32Array(count * 3) }
  }, [count])
  const m = useShader(() => ({ blending: THREE.AdditiveBlending, uniforms: { t: { value: 0 }, a: { value: 0 }, e: { value: 0 }, px: { value: 1 }, H: { value: height } },
    vertexShader: `attribute vec4 seed;uniform float t,e,px,H;varying float vA;varying vec3 vC;
        void main(){float k=fract(seed.z+t*(.05+.07*seed.w));float an=seed.x+t*(.5+seed.w*.6)+k*5.;float r=${radius.toFixed(2)}*seed.y*(1.+.22*sin(k*9.+seed.x)-.25*e*k);
        vec3 p=vec3(cos(an)*r,(k-.5)*H,sin(an)*r*.7);vA=sin(k*3.1416)*(.45+.55*sin(t*3.+seed.x*9.));vC=mix(vec3(1.,.66,.18),vec3(.55,.42,1.),step(.86,seed.w));
        vec4 m=modelViewMatrix*vec4(p,1.);gl_Position=projectionMatrix*m;gl_PointSize=(9.+24.*seed.w*seed.w)*px*(8./-m.z);}`,
    fragmentShader: `uniform float a;varying float vA;varying vec3 vC;
        void main(){float d=length(gl_PointCoord-.5)*2.;float g=pow(max(0.,1.-d),2.6);gl_FragColor=vec4(vC*(1.2+g),min(1.,g*1.5)*vA*a);}` }), [radius, height])
  useFrame(({ gl, size }, dt) => {
    const r = reveal.current
    m.uniforms.t!.value += Math.min(dt, 0.05) * (0.35 + r.energy * 0.9)
    m.uniforms.a!.value = Math.max(r.portal * 0.9, r.smoke * 0.6); m.uniforms.e!.value = r.energy
    m.uniforms.px!.value = gl.getPixelRatio() * size.height / 900
  })
  return (
    <points frustumCulled={false} renderOrder={4} material={m}>
      <bufferGeometry>
        <bufferAttribute attach="attributes-position" args={[attr.pos, 3]} />
        <bufferAttribute attach="attributes-seed" args={[attr.seed, 4]} />
      </bufferGeometry>
    </points>
  )
}

/** Gold ring with lamps around it and a slow vortex inside. */
export function Portal({ reveal, y = 0.35, z = -1.5, size = 2.15 }: { reveal: RevealRef; y?: number; z?: number; size?: number }) {
  const g = useRef<THREE.Group>(null), spin = useRef<THREE.Group>(null)
  const m = useShader(() => ({ vertexShader: PLANE, uniforms: { t: { value: 0 }, a: { value: 0 }, e: { value: 0 } }, fragmentShader: `uniform float t,a,e;varying vec2 vUv;${NOISE}
          void main(){vec2 u=(vUv-.5)*2.;float r=length(u);float an=atan(u.y,u.x);float s=fbm(vec2(cos(an+r*3.2-t*.5),sin(an+r*3.2-t*.5))*1.7+vec2(r*2.5-t*.35));
          vec3 c=mix(vec3(.05,.02,.2),vec3(.33,.14,.72),s*1.25);c=mix(c,vec3(.03,.5,.75),smoothstep(.45,.85,s)*.75);c+=vec3(1.,.62,.16)*pow(smoothstep(.55,1.,r),3.)*(.75+e*.7);c+=vec3(.9,.6,1.)*pow(max(0.,1.-r),4.)*.35;
          gl_FragColor=vec4(c,a*smoothstep(1.02,.97,r)*.94);}` }), [])
  const lamps = useMemo(() => Array.from({ length: 28 }, (_, i) => { const a = (i / 28) * Math.PI * 2; return [Math.cos(a) * 1.13, Math.sin(a) * 1.13, 0.02] as [number, number, number] }), [])
  useFrame((_, dt) => {
    const r = reveal.current, d = Math.min(dt, 0.05)
    m.uniforms.t!.value += d * (0.4 + r.energy); m.uniforms.a!.value = r.portal; m.uniforms.e!.value = r.energy
    if (g.current) { g.current.scale.setScalar(Math.max(0.001, r.portal) * size); g.current.visible = r.portal > 0.001 }
    if (spin.current) spin.current.rotation.z += d * (0.05 + r.energy * 0.35)
  })
  return (
    <group ref={g} position={[0, y, z]}>
      <mesh position={[0, 0, -0.02]} material={m}>
        <circleGeometry args={[1.02, 72]} />
      </mesh>
      <mesh><torusGeometry args={[1.03, 0.045, 20, 120]} /><meshStandardMaterial color="#F0A22C" metalness={1} roughness={0.2} /></mesh>
      <group ref={spin}>
        <mesh><torusGeometry args={[1.13, 0.016, 10, 120]} /><meshStandardMaterial color="#FFC766" metalness={1} roughness={0.25} /></mesh>
        {lamps.map((p, i) => <mesh key={i} position={p}><sphereGeometry args={[i % 7 === 0 ? 0.048 : 0.024, 14, 10]} /><meshBasicMaterial color={i % 7 === 0 ? '#FFD98A' : '#FFB347'} toneMapped={false} /></mesh>)}
      </group>
    </group>
  )
}

/** Studio reflections built from light panels, so gold looks like gold with nothing to download. */
export function PalaceLight({ dim = 1 }: { dim?: number }) {
  return (
    <>
      <ambientLight intensity={0.35 * dim} color="#8f7be8" />
      <directionalLight position={[-3, 4, 5]} intensity={2.6 * dim} color="#FFDDB0" />
      <directionalLight position={[4, 1.5, 2]} intensity={1.7 * dim} color="#4DB8F0" />
      <pointLight position={[1.4, 2.6, -1.6]} intensity={34 * dim} color="#A05CFF" />
      <pointLight position={[-1.8, -0.6, -1.2]} intensity={16 * dim} color="#FF9A3D" />
      <Environment resolution={128} frames={1}>
        <color attach="background" args={['#1a0f42']} />
        <Lightformer intensity={5} color="#FFE2B0" position={[-3, 3, 4]} scale={[3, 2, 1]} />
        <Lightformer intensity={3} color="#7C4DFF" position={[4, 1, 1]} scale={[2, 4, 1]} />
        <Lightformer intensity={2.4} color="#38B6F2" position={[0, -3, 3]} scale={[5, 1, 1]} />
        <Lightformer intensity={4} color="#FFB04A" position={[0, 4, -3]} scale={[6, 1, 1]} />
      </Environment>
    </>
  )
}
