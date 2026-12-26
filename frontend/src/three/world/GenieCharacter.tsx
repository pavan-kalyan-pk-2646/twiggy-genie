import { useGLTF, useTexture } from '@react-three/drei'
import { useFrame } from '@react-three/fiber'
import { useEffect, useMemo, useRef } from 'react'
import * as THREE from 'three'
import { clone } from 'three/examples/jsm/utils/SkeletonUtils.js'
import { NOISE } from './glsl'

const MODEL = '/models/genie-relief.glb', SKIN = '/models/genie-relief.webp'
type V3 = readonly [number, number, number]
interface Pose { root?: V3; chest?: V3; head?: V3; armL?: V3; foreL?: V3; handL?: V3; armR?: V3; foreR?: V3; handR?: V3; near?: number; sparks?: number }
/** Joint offsets in radians from the painted pose. L and R are as the viewer sees them. */
const POSES = {
  idle: {},
  rise: { armL: [0, 0, 0.3], armR: [0, 0, -0.3], foreL: [0, 0, 0.25], foreR: [0, 0, -0.25], head: [0.22, 0, 0.04] },
  laugh: { head: [-0.24, 0.05, -0.05], chest: [-0.07, 0, 0], armL: [0, 0, 0.1], armR: [0, 0, -0.1] },
  welcome: { armL: [0, 0.12, -0.24], armR: [0, -0.12, 0.24], foreL: [0, 0, 0.1], foreR: [0, 0, -0.1], chest: [-0.05, 0, 0], sparks: 0.35 },
  tale: { armL: [0, 0, -0.1], foreL: [0, 0.2, -0.16], armR: [0, 0, -0.14], foreR: [0, 0, 0.1], head: [0.02, -0.16, 0.05], chest: [0, -0.07, 0] },
  cast: { armL: [0, 0.1, -0.3], armR: [0, -0.1, 0.3], foreL: [0, 0, -0.14], foreR: [0, 0, 0.14], head: [-0.05, 0, 0], sparks: 1 },
  lean: { chest: [0.13, 0.05, 0], head: [0.06, 0.1, -0.08], armL: [0, 0, 0.14], armR: [0, 0, -0.06], foreR: [0, 0, 0.12], near: 0.75 },
  listening: { head: [0.07, 0.14, -0.12], chest: [0.07, 0.03, 0], armL: [0, 0, 0.16], armR: [0, 0, -0.16], near: 0.25 },
  thinking: { head: [-0.08, -0.2, 0.1], armR: [0, 0, 0.08], foreR: [0, -0.15, 0.24], armL: [0, 0, 0.2], sparks: 0.3 },
  tool: { armL: [0, 0.1, -0.24], armR: [0, -0.1, 0.24], foreL: [0, 0, -0.1], foreR: [0, 0, 0.1], sparks: 1 },
  speaking: { armL: [0, 0, -0.04], armR: [0, 0, 0.05], head: [0.02, 0, 0], sparks: 0.15 },
} satisfies Record<string, Pose>
export type PoseName = keyof typeof POSES
const JOINTS = { root: 'Root', chest: 'Chest', head: 'Head', armL: 'ArmL', foreL: 'ForeL', handL: 'HandL', armR: 'ArmR', foreR: 'ForeR', handR: 'HandR' } as const
type Joint = keyof typeof JOINTS
const KEYS = Object.keys(JOINTS) as Joint[]

/** Read every frame. */
export interface Direction {
  pose: PoseName
  /** 0 to 1: how open the mouth is while he talks. */
  voice: number
  /** How far he has formed, 0 to 1. He burns into being from the waist up. */
  formed: number
  /** Light falling on him, 0 to 1. His eyes shine even at 0. */
  lit: number
  /** Light in his eyes. */
  eyes: number
}

/**
 * The Genie: a skinned mesh with ten bones. Its surface is a sculpted relief built from one painting (see art/relief.py), so it has real
 * depth, takes real light and bends at the joints, but it has no back. Cameras stay within about 35 degrees of the front.
 * Jaw and eyelids are moved in the fragment shader, by sliding the painted features.
 */
export function GenieCharacter({ direct, scale = 0.8, position = [0, -0.35, 0], follow = true }: { direct: (dt: number) => Direction; scale?: number; position?: V3; follow?: boolean }) {
  const { scene } = useGLTF(MODEL, false, false), map = useTexture(SKIN)
  const outer = useRef<THREE.Group>(null), glowL = useRef<THREE.Mesh>(null), glowR = useRef<THREE.Mesh>(null)
  const u = useMemo(() => ({ uT: { value: 0 }, uJaw: { value: -0.7 }, uBlink: { value: 0 }, uEyes: { value: 1 }, uCut: { value: 1 }, uLit: { value: 1 } }), [])
  const { root, bones, mat } = useMemo(() => {
    map.flipY = false; map.colorSpace = THREE.SRGBColorSpace; map.anisotropy = 8; map.needsUpdate = true
    const root = clone(scene), bones = {} as Record<string, THREE.Object3D>
    const mat = new THREE.MeshStandardMaterial({ map, transparent: true, alphaTest: 0.02, roughness: 0.46, metalness: 0.05, envMapIntensity: 0.25, side: THREE.DoubleSide })
    mat.onBeforeCompile = (s) => {
      Object.assign(s.uniforms, u)
      s.vertexShader = s.vertexShader.replace('#include <common>', '#include <common>\nvarying vec3 vRest;').replace('#include <begin_vertex>', '#include <begin_vertex>\nvRest=position;')
      s.fragmentShader = s.fragmentShader.replace('#include <common>', `#include <common>\nvarying vec3 vRest;uniform float uT,uJaw,uBlink,uEyes,uCut,uLit;vec3 gEye;${NOISE}`)
        .replace('#include <map_fragment>', /* glsl */ `
          vec2 P=vMapUv*vec2(672.,512.);const vec2 D=vec2(-.22,.975),S=vec2(.975,.22); // down and across his face, which is tilted
          vec2 q=P-vec2(354.,199.);float s=dot(q,S),d=dot(q,D);
          float w=smoothstep(0.,7.,d)*(1.-smoothstep(60.,92.,d))*(1.-smoothstep(26.,54.,abs(s)));
          vec4 c=texture2D(map,(P-D*uJaw*9.5*w)/vec2(672.,512.));
          float skin=smoothstep(.015,.13,c.b-c.r);c.rgb=mix(c.rgb,vec3(c.r*.36,c.g*1.05+c.b*.075,c.b*1.12),skin*.72); // violet paint towards deep blue
          gEye=vec3(0.);
          for(int i=0;i<2;i++){vec2 e=P-(i==0?vec2(333.,151.2):vec2(376.8,161.6));vec2 l=vec2(dot(e,S)/(i==0?11.5:10.5),dot(e,D)/(i==0?10.:9.));float r=length(l),in_=1.-smoothstep(.93,1.06,r);
            float lid=in_*smoothstep(-.06,.06,mix(-1.3,1.25,uBlink)-l.y+l.x*l.x*.25);c.rgb=mix(c.rgb,vec3(.045,.05,.19)*(1.1+.7*l.y),lid);
            gEye+=vec3(1.,.56,.1)*(in_*(1.-lid)*(.35+.65*(1.-r))*.95+.09*exp(-r*r*.42)*(1.-uBlink))*uEyes;}
          float melt=P.y+(fbm(P*.022+vec2(0.,uT*.55))-.5)*110.;c.a*=1.-smoothstep(376.,466.,melt);
          diffuseColor*=c;`)
        .replace('#include <clipping_planes_fragment>', /* glsl */ `#include <clipping_planes_fragment>
          float edge=mix(-1.3,5.4,uCut)-vRest.y+(fbm(vRest.xy*2.6+vec2(0.,-uT*.6))-.5)*1.5;`)
        .replace('#include <alphatest_fragment>', 'if(uCut<.999)diffuseColor.a*=smoothstep(0.,.35,edge);\n#include <alphatest_fragment>')
        .replace('#include <emissivemap_fragment>', /* glsl */ `#include <emissivemap_fragment>
          totalEmissiveRadiance+=diffuseColor.rgb*.42*uLit+gEye;
          if(uCut<.999)totalEmissiveRadiance+=vec3(.42,.3,1.)*4.*exp(-max(0.,edge)*5.)+vec3(1.,.55,.2)*3.*exp(-max(0.,edge)*13.);`)
    }
    mat.customProgramCacheKey = () => 'genie-relief'
    root.traverse((o) => {
      if (o.name) bones[o.name] = o
      const m = o as THREE.SkinnedMesh
      if (m.isSkinnedMesh) { if (!m.geometry.attributes.normal) m.geometry.computeVertexNormals(); m.material = mat; m.frustumCulled = false; m.renderOrder = 3; m.castShadow = false }
    })
    return { root, bones, mat }
  }, [scene, map, u])
  const orb = useMemo(() => new THREE.ShaderMaterial({ transparent: true, depthWrite: false, depthTest: false, blending: THREE.AdditiveBlending, uniforms: { a: { value: 0 }, t: u.uT }, vertexShader: 'varying vec2 vUv;void main(){vUv=uv;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}',
    fragmentShader: `uniform float a,t;varying vec2 vUv;${NOISE}void main(){vec2 p=(vUv-.5)*2.;float r=length(p),an=atan(p.y,p.x);float g=pow(max(0.,1.-r),2.6),k=pow(1.-abs(2.*n(vec2(an*2.2+t*1.7,r*4.-t*2.5))-1.),9.)*smoothstep(1.,.2,r);gl_FragColor=vec4(mix(vec3(.36,.3,1.),vec3(1.,.78,.42),g)*(g*2.6+k*1.4),a);}` }), [u])
  useEffect(() => () => { mat.dispose(); orb.dispose() }, [mat, orb])

  const live = useRef({ t: 0, blink: 2.4, jaw: -0.7, near: 0, sparks: 0, j: Object.fromEntries(KEYS.map((k) => [k, [0, 0, 0]])) as unknown as Record<Joint, [number, number, number]> })
  useFrame(({ pointer }, raw) => {
    const dt = Math.min(raw, 0.05), L = live.current, A = direct(dt), P: Pose = POSES[A.pose], damp = THREE.MathUtils.damp, s = Math.sin
    L.t += dt; const t = L.t, talk = A.voice
    for (const k of KEYS) for (const i of [0, 1, 2] as const) L.j[k][i] = damp(L.j[k][i], P[k]?.[i] ?? 0, 3.2, dt)
    L.near = damp(L.near, P.near ?? 0, 2, dt); L.sparks = damp(L.sparks, P.sparks ?? 0, 4, dt)
    const laugh = A.pose === 'laugh' ? s(t * 27) * 0.022 : 0
    const turn = (k: Joint, x: number, y: number, z: number) => { const b = bones[JOINTS[k]]; if (b) b.rotation.set(L.j[k][0] + x, L.j[k][1] + y, L.j[k][2] + z) }
    turn('root', 0, 0, s(t * 0.7) * 0.02)
    turn('chest', s(t * 1.15) * 0.014 + laugh, s(t * 0.5) * 0.03, s(t * 0.62 + 1) * 0.012)
    turn('head', s(t * 0.9) * 0.02 + talk * s(t * 5.1) * 0.035 - (follow ? pointer.y * 0.09 : 0) + laugh, s(t * 0.47) * 0.05 + (follow ? pointer.x * 0.2 : 0), s(t * 0.71) * 0.025 + talk * s(t * 3.1) * 0.025)
    turn('armL', 0, 0, s(t * 0.95) * 0.03 + laugh); turn('armR', 0, 0, -s(t * 0.88 + 1) * 0.03 - laugh)
    const busy = L.sparks * 0.07
    turn('foreL', 0, 0, s(t * 1.35 + 1) * 0.04 + talk * s(t * 2.7) * 0.05 + s(t * 4.4) * busy); turn('foreR', 0, 0, -s(t * 1.22) * 0.04 - talk * s(t * 2.3 + 2) * 0.05 - s(t * 4.1 + 1) * busy)
    turn('handL', 0, 0, s(t * 1.6) * 0.06 + s(t * 5.2) * busy); turn('handR', 0, 0, -s(t * 1.5 + 0.7) * 0.06 - s(t * 4.9) * busy)
    if (bones.Feather) bones.Feather.rotation.set(0, 0, s(t * 2.2) * 0.05 + s(t * 3.7) * 0.02)

    L.blink -= dt; if (L.blink < -0.15) L.blink = 2.4 + Math.abs(s(t * 91)) * 3.2
    L.jaw = damp(L.jaw, talk > 0.02 ? -0.85 + talk * 1.5 : A.pose === 'laugh' ? 0.2 : -0.72, 24, dt)
    u.uT.value = t; u.uJaw.value = L.jaw; u.uBlink.value = L.blink < 0 ? s((-L.blink / 0.15) * Math.PI) : 0
    u.uEyes.value = A.eyes; u.uCut.value = A.formed; u.uLit.value = A.lit; orb.uniforms.a!.value = L.sparks * A.formed
    for (const [ref, bone] of [[glowL, bones.HandL], [glowR, bones.HandR]] as const) if (ref.current && bone && outer.current) { bone.localToWorld(ref.current.position.set(ref === glowL ? 0.12 : -0.05, 0.62, 0.35)); outer.current.worldToLocal(ref.current.position); ref.current.visible = L.sparks > 0.02 }
    if (outer.current) { outer.current.visible = A.formed > 0.001; outer.current.position.set(position[0], position[1] + s(t * 1.05) * 0.055 - (1 - A.formed) * 0.7, position[2] + L.near); outer.current.scale.setScalar(scale * (0.86 + 0.14 * A.formed)) }
  })
  return <group ref={outer}><primitive object={root} />{[glowL, glowR].map((r, i) => <mesh key={i} ref={r} material={orb} renderOrder={5}><planeGeometry args={[1.5, 1.5]} /></mesh>)}</group>
}
useGLTF.preload(MODEL, false, false)
