import { Environment, Lightformer, useTexture } from '@react-three/drei'
import { useFrame, useThree } from '@react-three/fiber'
import { useEffect, useMemo, useRef } from 'react'
import * as THREE from 'three'
import { useReducedMotion } from '../lib/format'
import { CUE, FilmContext, PLINTH, type Film } from './world/film'
import { GenieLamp } from './world/GenieLamp'
import { lathe } from './world/geometry'
import { FLAT, NOISE } from './world/glsl'

const ORB = `uniform float t;varying vec3 vN,vV;${NOISE}
  void main(){vec3 n=normalize(vN),v=normalize(vV);float f=pow(1.-max(0.,dot(n,v)),2.6);vec2 p=n.xy*1.5/(.5+n.z)+vec2(t*.08,-t*.05);vec2 q=vec2(fbm(p+t*.1),fbm(p+3.1-t*.07));float a=fbm(p*1.4+q*2.);float vein=pow(1.-abs(2.*fbm(p*1.8+q*2.6)-1.),12.);
  vec3 c=mix(vec3(.03,.008,.13),vec3(.012,.12,.32),q.x);c=mix(c,vec3(.24,.06,.55),a*a*1.6);c+=vein*vec3(1.,.55,.2)*.8+vec3(1.,.5,.15)*pow(max(0.,1.-length(n.xy)*1.7),2.)*.55;c+=f*vec3(.3,.2,.9)*.8;gl_FragColor=vec4(pow(c,vec3(1.7))*.7,1.);
  #include <tonemapping_fragment>
  #include <colorspace_fragment>
  }`

/** Three objects for the three steps, on one turning pedestal. `step` 0 lamp, 1 orb, 2 a dish under a gold cover. */
export default function RelicScene({ step }: { step: number }) {
  const film = useRef<Film>({ t: CUE.end, fade: 1, voice: 0 }), kids = useRef<(THREE.Group | null)[]>([]), lid = useRef<THREE.Group>(null), steam = useRef<THREE.Mesh>(null), k = useRef([1, 0, 0]), { invalidate } = useThree(), reduced = useReducedMotion()
  const plate = useTexture('/food/biryani-cut.webp', (x) => { x.colorSpace = THREE.SRGBColorSpace })
  const { gold, dark, orb, mist, geo } = useMemo(() => ({
    gold: new THREE.MeshStandardMaterial({ color: '#d9983a', metalness: 1, roughness: 0.2, envMapIntensity: 1.5, side: THREE.DoubleSide }), dark: new THREE.MeshStandardMaterial({ color: '#1c1230', metalness: 0.4, roughness: 0.35 }),
    orb: new THREE.ShaderMaterial({ uniforms: { t: { value: 0 } }, vertexShader: 'varying vec3 vN,vV;void main(){vec4 p=modelViewMatrix*vec4(position,1.);vN=normalMatrix*normal;vV=-p.xyz;gl_Position=projectionMatrix*p;}', fragmentShader: ORB }),
    mist: new THREE.ShaderMaterial({ transparent: true, depthWrite: false, uniforms: { t: { value: 0 }, a: { value: 0 } }, vertexShader: FLAT, fragmentShader: `uniform float t,a;varying vec2 vUv;${NOISE}void main(){vec2 u=vUv;float f=fbm(vec2(u.x*4.+fbm(u*3.-t*.2)*1.6,u.y*2.-t*.45));gl_FragColor=vec4(vec3(1.,.86,.68),smoothstep(.45,.9,f)*smoothstep(0.,.2,u.y)*smoothstep(1.,.3,u.y)*smoothstep(.5,.1,abs(u.x-.5))*.5*a);}` }),
    geo: {
      base: lathe([[0, 0], [1.75, 0], [1.75, 0.12], [1.62, 0.2], [1.62, 0.36], [1.7, 0.44], [1.5, 0.5], [0, 0.5]], 96, 80), claw: lathe([[0, 0], [0.8, 0], [0.82, 0.08], [0.5, 0.2], [0.3, 0.42], [0.38, 0.6], [0.62, 0.74], [0.58, 0.78], [0, 0.6]], 80, 80),
      tray: lathe([[0, 0], [1.2, 0.02], [1.5, 0.1], [1.54, 0.15], [1.48, 0.15], [1.2, 0.07], [0, 0.05]], 96, 60), dome: lathe([[1.34, 0], [1.38, 0.03], [1.34, 0.08], [1.3, 0.38], [1.1, 0.78], [0.72, 1.06], [0.24, 1.18], [0.1, 1.2], [0.07, 1.28], [0.15, 1.36], [0.15, 1.44], [0.05, 1.54], [0, 1.6]], 96, 120),
    },
  }), [])
  useEffect(() => () => { for (const m of [gold, dark, orb, mist]) m.dispose(); for (const g of Object.values(geo)) g.dispose() }, [gold, dark, orb, mist, geo])
  useEffect(() => { invalidate() }, [step, invalidate])
  useFrame(({ clock, camera, size, pointer }, raw) => {
    const dt = Math.min(raw, 0.05), t = clock.elapsedTime, w = size.width / size.height; film.current.t += dt; orb.uniforms.t!.value = mist.uniforms.t!.value = t
    k.current.forEach((v, i) => {
      const x = (k.current[i] = reduced ? +(i === step) : THREE.MathUtils.damp(v, +(i === step), 4.5, dt)), g = kids.current[i]
      if (g) { g.visible = x > 0.01; g.scale.setScalar(Math.max(0.001, x)); g.position.y = (i < step ? 1 : -1) * (1 - x) * 1.6 + (i === 1 ? Math.sin(t) * 0.04 : 0); g.rotation.y = (1 - x) * 2 + (reduced ? 0.3 : Math.sin(t * 0.35) * 0.45) }
    })
    const up = THREE.MathUtils.smoothstep(k.current[2]!, 0.75, 0.99)
    if (lid.current) { lid.current.position.set(-0.75 * up, 0.14 + 1.35 * up, -0.3 * up); lid.current.rotation.z = 0.55 * up }
    mist.uniforms.a!.value = up; if (steam.current) steam.current.quaternion.copy(camera.quaternion)
    camera.position.set(pointer.x * 0.4, 0.75 + pointer.y * 0.2, 7.2 + Math.max(0, 1.05 - w) * 6); camera.lookAt(0, 0.05, 0)
  })
  const slot = (i: number) => (g: THREE.Group | null) => { kids.current[i] = g }
  return (
    <FilmContext.Provider value={film}>
      <Environment resolution={128} frames={1}><color attach="background" args={['#0a0518']} /><Lightformer intensity={7} color="#ffd9a0" position={[-3, 3, 4]} scale={[2.5, 1.4, 1]} /><Lightformer intensity={6} color="#7a3dff" position={[4, 1, -1]} scale={[1.4, 5, 1]} /><Lightformer intensity={5} color="#2f7dff" position={[-4, 0, -2]} scale={[1.2, 5, 1]} /><Lightformer intensity={3} color="#ff9a3a" position={[0, -3, 2]} scale={[4, 0.7, 1]} /></Environment>
      <spotLight position={[-3, 5, 5]} angle={0.5} penumbra={1} intensity={90} color="#ffdcae" decay={1.7} /><pointLight position={[3, 1, -2]} intensity={40} color="#7a48ff" /><pointLight position={[-3, 1, -2]} intensity={34} color="#1f8dff" />
      <group position={[0, -1.35, 0]}><mesh geometry={geo.base} material={dark} />{[0.12, 0.44].map((y) => <mesh key={y} position={[0, y, 0]} rotation={[Math.PI / 2, 0, 0]} material={gold}><torusGeometry args={[1.73, 0.03, 10, 120]} /></mesh>)}</group>
      <group position={[0, -0.85, 0]}>
        <group ref={slot(0)}><group position={[0, -PLINTH, 0]}><GenieLamp still /></group></group>
        <group ref={slot(1)}><mesh geometry={geo.claw} material={gold} /><mesh position={[0, 1.55, 0]} material={orb}><sphereGeometry args={[0.95, 96, 64]} /></mesh></group>
        <group ref={slot(2)}><mesh geometry={geo.tray} material={gold} /><mesh position={[0, 0.5, 0.35]} rotation={[-0.35, 0, 0]} renderOrder={1}><planeGeometry args={[2.3, 1.72]} /><meshBasicMaterial map={plate} transparent alphaTest={0.05} toneMapped={false} /></mesh><group ref={lid}><mesh geometry={geo.dome} material={gold} /></group><mesh ref={steam} position={[0, 1.4, 0.4]} material={mist} renderOrder={2}><planeGeometry args={[1.8, 2]} /></mesh></group>
      </group>
    </FilmContext.Provider>
  )
}
