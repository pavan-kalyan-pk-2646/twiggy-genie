import { useFrame } from '@react-three/fiber'
import { useEffect, useMemo } from 'react'
import * as THREE from 'three'
import { seeded } from './film'
import { SPOUT } from './GenieLamp'
import { NOISE } from './glsl'

export interface SmokeState { alpha: number; rise: number; speed: number }
/**
 * Smoke that leaves the spout, gathers above the lamp and winds upwards. `from` and `to` choose a stretch of that path,
 * so one component makes both the great plume behind the Genie and the tail that carries him. One draw call each.
 */
export function GenieSmoke({ count, from, to, front = false, drive }: { count: number; from: number; to: number; front?: boolean; drive: () => SmokeState }) {
  const { geo, mat } = useMemo(() => {
    const geo = new THREE.InstancedBufferGeometry(), quad = new THREE.PlaneGeometry(1, 1), seed = new Float32Array(count * 3)
    geo.index = quad.index; geo.setAttribute('position', quad.attributes.position!); geo.setAttribute('uv', quad.attributes.uv!)
    for (let i = 0; i < count; i++) seed.set([i / count, seeded(i), seeded(i + 0.37)], i * 3)
    geo.setAttribute('seed', new THREE.InstancedBufferAttribute(seed, 3)); geo.instanceCount = count
    const mat = new THREE.ShaderMaterial({ transparent: true, depthWrite: false, uniforms: { t: { value: 0 }, a: { value: 0 }, rise: { value: 0 }, range: { value: new THREE.Vector2(from, to) }, tip: { value: SPOUT }, front: { value: front ? 1 : 0 } },
      vertexShader: /* glsl */ `attribute vec3 seed;uniform float t,rise,front;uniform vec2 range;uniform vec3 tip;varying vec2 vUv;varying float vK,vS,vE;
        void main(){vUv=uv;float life=fract(seed.x+t*.1);float k=mix(range.x,range.y,life);vK=k;vS=seed.y;vE=smoothstep(0.,.14,life)*smoothstep(1.,.72,life);
          vec3 neck=vec3(0.,-1.02,-.05);vec3 c;float a=k*11.+t*.55+seed.y*1.9,s;
          if(k<.2){float j=k/.2;vec3 m=vec3(tip.x+.15,tip.y+.62,0.);c=mix(mix(tip,m,j),mix(m,neck,j),j);c.xz+=vec2(cos(a),sin(a))*.07*j*(seed.z+.2);s=.16+.75*j;}
          else{float j=(k-.2)/.8;float r=.1+2.3*pow(j,1.1)*(.55+.6*seed.z);c=neck+vec3(cos(a)*r,j*rise*5.4,sin(a)*r*.55+mix(-1.7*j,.35,front));s=.85+2.5*j;}
          vec4 mv=modelViewMatrix*vec4(c,1.);float q=seed.z*6.28+t*(seed.y-.5)*.6;mv.xy+=mat2(cos(q),-sin(q),sin(q),cos(q))*position.xy*s;gl_Position=projectionMatrix*mv;}`,
      fragmentShader: /* glsl */ `uniform float t,a;varying vec2 vUv;varying float vK,vS,vE;${NOISE}
        void main(){vec2 u=vUv-.5;float r=length(u)*2.;vec2 p=u*2.7+vS*17.;vec2 q=vec2(fbm(p+t*.09),fbm(p+4.7-t*.07));float f=fbm(p+q*1.7+vec2(0.,-t*.22));
          float d=smoothstep(1.,.05,r+(.5-f)*1.05)*smoothstep(.16,.72,f);float vein=pow(1.-abs(2.*fbm(p*1.35+q*2.4-t*.12)-1.),13.)*smoothstep(1.,.25,r);
          vec3 c=mix(vec3(.13,.05,.42),vec3(.03,.20,.52),smoothstep(.3,.85,vS+f*.3));c=mix(c,vec3(.42,.20,.88),f*f*1.1);c=mix(c,vec3(1.,.5,.16),pow(1.-min(1.,vK/.22),2.)*.8);
          c=c*(.45+f*1.35)+vec3(.55,.48,1.)*vein*1.15;gl_FragColor=vec4(pow(c,vec3(1.75))*.95,clamp((d*.85+vein*.55)*a*vE,0.,.86));}` })
    return { geo, mat }
  }, [count, from, to, front])
  useEffect(() => () => { geo.dispose(); mat.dispose() }, [geo, mat])
  useFrame((_, dt) => { const s = drive(), u = mat.uniforms; u.t!.value += Math.min(dt, 0.05) * s.speed; u.a!.value = s.alpha; u.rise!.value = s.rise })
  return <mesh geometry={geo} material={mat} frustumCulled={false} renderOrder={front ? 4 : 2} />
}
