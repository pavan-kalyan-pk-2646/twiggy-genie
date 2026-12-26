import { useFrame } from '@react-three/fiber'
import { useEffect, useMemo } from 'react'
import * as THREE from 'three'
import { seeded } from './film'

const DOT = /* glsl */ `uniform float a;varying float vA;varying vec3 vC;void main(){float d=length(gl_PointCoord-.5)*2.;float g=pow(max(0.,1.-d),2.7);gl_FragColor=vec4(vC*(1.+g*3.),g*vA*a);}`
function usePoints(count: number, attributes: () => Record<string, THREE.BufferAttribute>, vertexShader: string, uniforms: Record<string, THREE.IUniform>) {
  const made = useMemo(() => {
    const geo = new THREE.BufferGeometry()
    geo.setAttribute('position', new THREE.BufferAttribute(new Float32Array(count * 3), 3))
    for (const [k, v] of Object.entries(attributes())) geo.setAttribute(k, v)
    return { geo, mat: new THREE.ShaderMaterial({ transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, uniforms: { t: { value: 0 }, a: { value: 1 }, px: { value: 1 }, ...uniforms }, vertexShader, fragmentShader: DOT }) }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [count])
  useEffect(() => () => { made.geo.dispose(); made.mat.dispose() }, [made])
  return made
}
const seeds = (count: number) => { const s = new Float32Array(count * 4); for (let i = 0; i < count; i++) s.set([seeded(i) * 6.283, seeded(i + 0.3), seeded(i + 0.6), seeded(i + 0.9)], i * 4); return new THREE.BufferAttribute(s, 4) }

/** Embers that spiral up out of the lamp and around the Genie. */
export function Embers({ count, drive }: { count: number; drive: () => { alpha: number; speed: number; burst: number } }) {
  const { geo, mat } = usePoints(count, () => ({ seed: seeds(count) }), /* glsl */ `attribute vec4 seed;uniform float t,b,px;varying float vA;varying vec3 vC;
    void main(){float k=fract(seed.z+t*(.04+.07*seed.w));float a=seed.x+t*(.4+seed.w*.6)+k*5.5;float r=(.1+2.9*pow(k,.7)*(.35+seed.y))*(1.+b*1.4);
    vec3 p=vec3(cos(a)*r,-1.3+k*5.8,sin(a)*r*.75);vA=sin(k*3.1416)*max(.05,.4+.6*sin(t*3.+seed.x*9.));vC=mix(vec3(1.,.52,.12),vec3(.4,.42,1.),step(.8,seed.w));
    vec4 m=modelViewMatrix*vec4(p,1.);gl_Position=projectionMatrix*m;gl_PointSize=min(40.,(3.+13.*seed.w*seed.w)*px*(9./-m.z));}`, { b: { value: 0 } })
  useFrame(({ gl, size }, dt) => { const d = drive(), u = mat.uniforms; u.t!.value += Math.min(dt, 0.05) * d.speed; u.a!.value = d.alpha; u.b!.value = d.burst; u.px!.value = (gl.getPixelRatio() * size.height) / 900 })
  return <points geometry={geo} material={mat} frustumCulled={false} renderOrder={5} />
}

/** Dust hanging in the hall. It wraps around the camera, so a few hundred grains fill the whole palace. */
export function Dust({ count }: { count: number }) {
  const { geo, mat } = usePoints(count, () => ({ seed: seeds(count) }), /* glsl */ `attribute vec4 seed;uniform float t,px;varying float vA;varying vec3 vC;
    void main(){vec3 box=vec3(13.,8.,20.);vec3 p=vec3(seed.x/6.283,seed.y,seed.z)*box+vec3(sin(t*.1+seed.w*9.)*.6,t*.05*(.4+seed.w),cos(t*.08+seed.x)*.6);vec3 o=cameraPosition+vec3(0.,0.,-9.);
    p=mod(p-o,box)+o-box*.5;vec4 m=viewMatrix*vec4(p,1.);vA=(.25+.75*seed.w)*smoothstep(.4,2.,-m.z)*(.6+.4*sin(t*.8+seed.x*5.));vC=mix(vec3(.45,.5,1.),vec3(1.,.72,.4),step(.55,seed.y))*.55;
    gl_Position=projectionMatrix*m;gl_PointSize=min(14.,(1.4+3.4*seed.w)*px*(8./-m.z));}`, {})
  useFrame(({ gl, size }, dt) => { mat.uniforms.t!.value += Math.min(dt, 0.05); mat.uniforms.px!.value = (gl.getPixelRatio() * size.height) / 900 })
  return <points geometry={geo} material={mat} frustumCulled={false} renderOrder={4} />
}

/** Gold dust that leaves the Genie's hands and settles onto `targets`, the surface of the title. */
export function Swarm({ targets, drive }: { targets: Float32Array; drive: () => { k: number; alpha: number } }) {
  const count = targets.length / 3
  const { geo, mat } = usePoints(count, () => ({ seed: seeds(count), goal: new THREE.BufferAttribute(targets, 3) }), /* glsl */ `attribute vec4 seed;attribute vec3 goal;uniform float t,k,px;varying float vA;varying vec3 vC;
    void main(){float side=step(.5,seed.y)*2.-1.;vec3 hand=vec3(side*2.5,1.,.7);float q=clamp((k*1.55-seed.z*.55),0.,1.);float e=q*q*(3.-2.*q);float an=seed.x+t*2.2+e*5.;float r=(1.-e)*(.25+1.7*sin(e*3.1416)*(.5+seed.w));
    vec3 p=mix(hand,goal,e)+vec3(cos(an)*r,sin(an)*r*.8+sin(e*3.1416)*.8,sin(an*1.3)*r*.6+sin(e*3.14)*.8);vA=smoothstep(0.,.06,q)*(.5+.5*sin(t*9.+seed.x*20.)*(1.-e));vC=mix(vec3(1.,.5,.12),vec3(1.,.82,.45),seed.w);
    vec4 m=modelViewMatrix*vec4(p,1.);gl_Position=projectionMatrix*m;gl_PointSize=min(26.,(2.6+7.*seed.w*seed.w)*px*(9./-m.z));}`, { k: { value: 0 } })
  useEffect(() => { geo.setAttribute('goal', new THREE.BufferAttribute(targets, 3)) }, [geo, targets])
  useFrame(({ gl, size }, dt) => { const d = drive(), u = mat.uniforms; u.t!.value += Math.min(dt, 0.05); u.k!.value = d.k; u.a!.value = d.alpha; u.px!.value = (gl.getPixelRatio() * size.height) / 900 })
  return <points geometry={geo} material={mat} frustumCulled={false} renderOrder={7} />
}
