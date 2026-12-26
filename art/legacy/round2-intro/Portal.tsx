import { useFrame } from '@react-three/fiber'
import { useEffect, useMemo, useRef } from 'react'
import * as THREE from 'three'
import { FLAT, NOISE } from './glsl'

/** A gold ring that tears open onto a spinning tunnel. `open` is 0 to 1 and is read every frame. */
export function Portal({ open, position = [0, 0.3, 5.4], size = 2.5, power = 1 }: { open: () => number; position?: [number, number, number]; size?: number; power?: number }) {
  const group = useRef<THREE.Group>(null), outer = useRef<THREE.Group>(null)
  const { vortex, halo, gold } = useMemo(() => ({
    vortex: new THREE.ShaderMaterial({ transparent: true, depthWrite: false, uniforms: { t: { value: 0 }, a: { value: 0 }, power: { value: power } }, vertexShader: FLAT, fragmentShader: `uniform float t,a,power;varying vec2 vUv;${NOISE}
      void main(){vec2 u=(vUv-.5)*2.;float r=length(u),an=atan(u.y,u.x);float z=.35/(r+.06);float tw=an+z*1.1-t*.9;float f=fbm(vec2(cos(tw),sin(tw))*1.6+vec2(z*1.7+t*1.5,z));float s=pow(1.-abs(2.*fbm(vec2(cos(tw),sin(tw))*2.6+vec2(z*2.4+t*2.1,3.))-1.),8.);
      vec3 c=mix(vec3(.05,.02,.24),vec3(.30,.13,.82),f*1.3);c=mix(c,vec3(.03,.42,.86),smoothstep(.45,.85,f)*.8);c+=s*vec3(.7,.6,1.)*.9;c+=vec3(1.,.72,.36)*pow(max(0.,1.-r*1.15),3.)*2.6;c+=vec3(1.,.5,.12)*pow(smoothstep(.6,1.,r),4.)*1.6;
      gl_FragColor=vec4(pow(c,vec3(2.1))*.3*power,a*smoothstep(1.,.965,r));}` }),
    halo: new THREE.ShaderMaterial({ transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, uniforms: { t: { value: 0 }, a: { value: 0 } }, vertexShader: FLAT, fragmentShader: `uniform float t,a;varying vec2 vUv;${NOISE}
      void main(){vec2 u=(vUv-.5)*3.2;float r=length(u),an=atan(u.y,u.x);float e=abs(r-1.02);float f=n(vec2(an*4.+t,r*5.-t*2.))*n(vec2(an*9.-t*1.4,2.));gl_FragColor=vec4(mix(vec3(1.,.55,.16),vec3(.42,.3,1.),smoothstep(0.,.45,e)),(exp(-e*13.)*.22+exp(-e*4.)*f*.28)*a*smoothstep(1.6,1.2,r));}` }),
    gold: new THREE.MeshStandardMaterial({ color: '#e5a63d', metalness: 1, roughness: 0.2, envMapIntensity: 1.1 }),
  }), [power])
  useEffect(() => () => { vortex.dispose(); halo.dispose(); gold.dispose() }, [vortex, halo, gold])
  useFrame((_, raw) => {
    const dt = Math.min(raw, 0.05), k = open()
    if (!group.current) return
    group.current.visible = k > 0.002; if (k <= 0.002) return
    group.current.scale.setScalar(Math.max(0.001, k) * size); vortex.uniforms.t!.value += dt; halo.uniforms.t!.value += dt
    vortex.uniforms.a!.value = halo.uniforms.a!.value = Math.min(1, k * 2)
    if (outer.current) outer.current.rotation.z += dt * 0.35
  })
  return (
    <group ref={group} position={position} visible={false}>
      <mesh material={vortex} renderOrder={8}><circleGeometry args={[1, 96]} /></mesh><mesh material={halo} position={[0, 0, 0.02]} renderOrder={9}><planeGeometry args={[3.2, 3.2]} /></mesh>
      <group ref={outer}>
        <mesh material={gold} renderOrder={10}><torusGeometry args={[1.02, 0.038, 20, 140]} /></mesh><mesh material={gold} renderOrder={10}><torusGeometry args={[1.12, 0.013, 10, 140]} /></mesh>
        {Array.from({ length: 24 }, (_, i) => { const a = (i / 24) * Math.PI * 2; return <mesh key={i} material={gold} position={[Math.cos(a) * 1.12, Math.sin(a) * 1.12, 0]} rotation={[0, 0, a]} scale={i % 3 ? 0.6 : 1.2} renderOrder={10}><octahedronGeometry args={[0.035]} /></mesh> })}
      </group>
    </group>
  )
}
