import { useFrame, useThree } from '@react-three/fiber'
import { useEffect, useMemo, useRef } from 'react'
import * as THREE from 'three'
import { TextGeometry } from 'three/examples/jsm/geometries/TextGeometry.js'
import { Font, type FontData } from 'three/examples/jsm/loaders/FontLoader.js'
import { MeshSurfaceSampler } from 'three/examples/jsm/math/MeshSurfaceSampler.js'
import face from '../../assets/title-font.json'
import { CUE, ease, pulse, useFilm } from './film'
import { FLAT, NOISE } from './glsl'
import { Swarm } from './MagicParticles'

const font = new Font(face as unknown as FontData)
function word(text: string, y: number) {
  const g = new TextGeometry(text, { font, size: 1, depth: 0.2, curveSegments: 10, bevelEnabled: true, bevelThickness: 0.055, bevelSize: 0.024, bevelSegments: 5 })
  g.computeBoundingBox(); const b = g.boundingBox!
  return g.translate(-(b.min.x + b.max.x) / 2, y - (b.min.y + b.max.y) / 2, -0.1)
}

/** TWIGGY GENIE in bevelled gold. Dust settles onto the letters, then the metal burns in behind it, left to right. */
export function Title3D({ grains }: { grains: number }) {
  const film = useFilm(), { size } = useThree(), wide = size.width / size.height > 0.95
  const group = useRef<THREE.Group>(null), glow = useRef<THREE.PointLight>(null), sheen = useRef<THREE.PointLight>(null)
  const u = useMemo(() => ({ cut: { value: 0 } }), [])
  const { parts, targets, width } = useMemo(() => {
    const parts = wide ? [word('TWIGGY GENIE', 0)] : [word('TWIGGY', 0.62), word('GENIE', -0.62)], v = new THREE.Vector3(), targets = new Float32Array(grains * 3)
    let width = 0
    parts.forEach((g, n) => {
      g.computeBoundingBox(); width = Math.max(width, g.boundingBox!.max.x - g.boundingBox!.min.x)
      const s = new MeshSurfaceSampler(new THREE.Mesh(g)).build()
      for (let i = n; i < grains; i += parts.length) { s.sample(v); targets.set([v.x, v.y, v.z], i * 3) }
    })
    return { parts, targets, width }
  }, [wide, grains])
  const mat = useMemo(() => {
    const m = new THREE.MeshPhysicalMaterial({ color: '#ffbf52', metalness: 1, roughness: 0.24, emissive: '#5e2c04', emissiveIntensity: 0.7, clearcoat: 0.5, clearcoatRoughness: 0.12, envMapIntensity: 4 })
    m.onBeforeCompile = (s) => {
      s.uniforms.cut = u.cut
      s.vertexShader = s.vertexShader.replace('#include <common>', '#include <common>\nvarying vec3 vRest;').replace('#include <begin_vertex>', '#include <begin_vertex>\nvRest=position;')
      s.fragmentShader = s.fragmentShader.replace('#include <common>', `#include <common>\nvarying vec3 vRest;uniform float cut;${NOISE}`)
        .replace('#include <clipping_planes_fragment>', '#include <clipping_planes_fragment>\nfloat edge=cut-vRest.x+(fbm(vRest.xy*3.)-.5)*1.6;if(edge<0.)discard;')
        .replace('#include <emissivemap_fragment>', '#include <emissivemap_fragment>\ntotalEmissiveRadiance+=vec3(1.,.5,.12)*5.*exp(-edge*5.);')
    }
    return m
  }, [u])
  useEffect(() => () => parts.forEach((g) => g.dispose()), [parts])
  const veil = useMemo(() => new THREE.ShaderMaterial({ transparent: true, depthWrite: false, uniforms: { a: { value: 0 } }, vertexShader: FLAT, fragmentShader: 'uniform float a;varying vec2 vUv;void main(){vec2 u=(vUv-.5)*2.;gl_FragColor=vec4(.004,.002,.012,a*smoothstep(1.,.1,dot(u,u)));}' }), [])
  useEffect(() => () => { mat.dispose(); veil.dispose() }, [mat, veil])
  const scale = wide ? 8.3 / width : 3.55 / width
  useFrame(() => {
    const t = film.current.t, away = ease(t, CUE.leave, CUE.hero)
    if (group.current) { group.current.visible = t > CUE.swarm - 0.1 && t < CUE.hero; group.current.position.set(0, (wide ? -1.12 : -1.5) - away * 0.4, 2.9 + 0.1 * Math.sin(t * 0.7)); group.current.scale.setScalar(scale * (1 - away * 0.7)); group.current.rotation.set(-0.04, Math.sin((t - CUE.title) * 0.55) * 0.07, 0) }
    u.cut.value = -width / 2 - 1 + (width + 2.2) * ease(t, CUE.title - 0.5, CUE.title + 1.1)
    veil.uniforms.a!.value = 0.86 * ease(t, CUE.swarm, CUE.title) * (1 - away)
    if (sheen.current) { const k = ((t - CUE.title) * 0.42) % 1.6; const g = group.current!; g.updateMatrixWorld(); g.localToWorld(sheen.current.position.set(-6 + k * 9, 0.7, 2)); sheen.current.intensity = g.visible && t > CUE.title ? 22 : 0
      if (glow.current) { g.localToWorld(glow.current.position.set(0, 2.4, 4.5)); glow.current.intensity = g.visible ? 90 : 0 } }
  })
  return (<>
    {/* Always present and dimmed to nothing. Adding a light mid-film would rebuild every material in the hall. */}
    <pointLight ref={glow} color="#ffe9c4" intensity={0} distance={11} decay={1.5} /><pointLight ref={sheen} color="#ffe2ad" intensity={0} distance={6} decay={1.4} />
    <group ref={group}>
      {/* Shade behind the letters, so gold never sits on gold. */}
      <mesh position={[0, 0, -0.9]} material={veil} renderOrder={5}><planeGeometry args={[width * 1.5, wide ? 5 : 6]} /></mesh>
      {parts.map((g, i) => <mesh key={i} geometry={g} material={mat} renderOrder={6} />)}
      <Swarm targets={targets} drive={() => { const t = film.current.t; return { k: ease(t, CUE.swarm, CUE.title + 0.6), alpha: ease(t, CUE.swarm, CUE.swarm + 0.4) * (1 - 0.85 * ease(t, CUE.title + 0.4, CUE.title + 2)) + 0.5 * pulse(t, CUE.leave + 0.3, 0.3, 0.6) } }} />
    </group>
  </>)
}
