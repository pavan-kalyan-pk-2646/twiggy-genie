import { useFrame, useThree } from '@react-three/fiber'
import { useEffect, useLayoutEffect, useMemo, useRef } from 'react'
import * as THREE from 'three'
import { EffectComposer } from 'three/examples/jsm/postprocessing/EffectComposer.js'
import { OutputPass } from 'three/examples/jsm/postprocessing/OutputPass.js'
import { RenderPass } from 'three/examples/jsm/postprocessing/RenderPass.js'
import { ShaderPass } from 'three/examples/jsm/postprocessing/ShaderPass.js'
import { UnrealBloomPass } from 'three/examples/jsm/postprocessing/UnrealBloomPass.js'
import { CUE, ease, pulse, useFilm } from './film'
import { FLAT } from './glsl'

const GRADE = {
  uniforms: { tDiffuse: { value: null }, t: { value: 0 }, fade: { value: 0 }, split: { value: 0 }, bars: { value: 0 } }, vertexShader: FLAT,
  fragmentShader: /* glsl */ `uniform sampler2D tDiffuse;uniform float t,fade,split,bars;varying vec2 vUv;float h(vec2 p){return fract(sin(dot(p,vec2(12.9898,78.233)))*43758.5453);}
    void main(){vec2 d=vUv-.5;float r=dot(d,d);vec2 o=d*r*(.0035+split*.08);vec3 c=vec3(texture2D(tDiffuse,vUv+o).r,texture2D(tDiffuse,vUv).g,texture2D(tDiffuse,vUv-o).b);
    if(split>.02){float j=h(vUv*731.+t);vec3 s=c;for(int i=0;i<12;i++)s+=texture2D(tDiffuse,vUv-d*split*(float(i)+j)*.09).rgb;c=mix(c,s/13.*1.15,smoothstep(.02,.1,split));}
    float l=dot(c,vec3(.3,.59,.11));c=mix(c,c*c*(3.-2.*c),.3);c+=vec3(-.006,-.002,.016)*(1.-l);c*=mix(vec3(1.),vec3(1.05,1.,.93),smoothstep(.35,.9,l));
    c*=1.-smoothstep(.14,.66,r)*.7;c*=step(bars,vUv.y)*step(vUv.y,1.-bars);c+=(h(vUv*vec2(1920.,1080.)+fract(t)*91.)-.5)*.02;gl_FragColor=vec4(max(c,vec3(0.))*fade,1.);}`,
}

/**
 * Depth of field. Each pixel is blurred by how far it is from the plane in focus, using the scene's own depth, so a focus pull really moves
 * through the lamp. Runs only in shots that ask for it.
 */
class LensPass extends ShaderPass {
  constructor() {
    super({
      uniforms: { tDiffuse: { value: null }, tDepth: { value: null }, focus: { value: 5 }, blur: { value: 0 }, near: { value: 0.1 }, far: { value: 100 }, texel: { value: new THREE.Vector2() } }, vertexShader: FLAT,
      fragmentShader: /* glsl */ `uniform sampler2D tDiffuse,tDepth;uniform float focus,blur,near,far;uniform vec2 texel;varying vec2 vUv;
        float dist(vec2 p){float d=textureLod(tDepth,p,0.).x;return near*far/(far-d*(far-near));}
        float spread(float z){return min(1.,abs(z-focus)/z*blur*1.6);}
        void main(){float turn=6.283*fract(52.9829189*fract(dot(gl_FragCoord.xy,vec2(.06711056,.00583715))));float z=dist(vUv),c=spread(z),R=max(c,.35*min(1.,blur))*.021;vec3 sum=textureLod(tDiffuse,vUv,0.).rgb;float total=1.;
          for(int i=1;i<40;i++){float k=sqrt(float(i)/40.),a=float(i)*2.39996+turn;vec2 p=vUv+vec2(cos(a)*texel.x/texel.y,sin(a))*k*R;float s=dist(p),cs=spread(s);
            float w=s<z-.02?smoothstep(k*.9,k*.9+.12,cs/max(c,.35*min(1.,blur))):smoothstep(0.,.1,c);vec3 v=textureLod(tDiffuse,p,0.).rgb;sum+=min(v,vec3(6.))*w;total+=w;}
          gl_FragColor=vec4(sum/total,1.);}`,
    })
    this.enabled = false
  }
  override render(renderer: THREE.WebGLRenderer, writeBuffer: THREE.WebGLRenderTarget, readBuffer: THREE.WebGLRenderTarget, dt: number, mask: boolean) {
    this.uniforms.tDepth!.value = readBuffer.depthTexture; (this.uniforms.texel!.value as THREE.Vector2).set(1 / readBuffer.width, 1 / readBuffer.height)
    super.render(renderer, writeBuffer, readBuffer, dt, mask)
  }
}

/** Bloom, colour grade, lens effects and grain. Lowers its own resolution when the graphics chip can't keep up. */
export function PostFX({ strong }: { strong: boolean }) {
  const film = useFilm(), { gl, scene, camera, size, setDpr, viewport } = useThree(), pace = useRef({ time: 0, n: 0, level: 0 })
  const best = Math.min(window.devicePixelRatio || 1, strong ? 1.5 : 1.25, 2560 / Math.max(1, size.width))
  useLayoutEffect(() => setDpr(best), [best, setDpr])
  const fx = useMemo(() => {
    const composer = new EffectComposer(gl, new THREE.WebGLRenderTarget(4, 4, { type: THREE.HalfFloatType, samples: strong ? 4 : 0, depthTexture: new THREE.DepthTexture(4, 4) }))
    const bloom = new UnrealBloomPass(new THREE.Vector2(256, 256), 0.4, 0.65, 0.85), grade = new ShaderPass(GRADE), lens = new LensPass()
    composer.addPass(new RenderPass(scene, camera)); composer.addPass(lens); composer.addPass(bloom); composer.addPass(new OutputPass()); composer.addPass(grade)
    return { composer, bloom, grade, lens }
  }, [gl, scene, camera, strong])
  useEffect(() => () => { fx.composer.passes.forEach((p) => p.dispose()); fx.composer.dispose() }, [fx])
  useLayoutEffect(() => { fx.composer.setPixelRatio(viewport.dpr); fx.composer.setSize(size.width, size.height) }, [fx, size.width, size.height, viewport.dpr])

  useFrame((_, raw) => {
    const { t, fade, focus, blur } = film.current, u = fx.grade.uniforms as Record<string, THREE.IUniform>, L = fx.lens.uniforms, c = camera as THREE.PerspectiveCamera
    fx.lens.enabled = strong && (blur > 0.02 || fade === 0) && // also in the dark before the film, so its shader is built by then
      pace.current.level < 2
    if (fx.lens.enabled) { L.focus!.value = focus; L.blur!.value = blur; L.near!.value = c.near; L.far!.value = c.far }
    fx.bloom.strength = 0.2 + 0.25 * pulse(t, CUE.ignite + 0.15, 0.12, 1) + 0.2 * pulse(t, CUE.title + 0.3, 0.5, 1.4)
    u.t!.value = t; u.fade!.value = fade; u.split!.value = 0.05 * pulse(t, CUE.ignite + 0.15, 0.1, 0.7)
    // Widescreen bars, which open as the film becomes the website. Wide windows only: a phone needs its height.
    u.bars!.value = size.width / size.height > 1.4 ? 0.056 * (1 - ease(t, CUE.leave, CUE.end)) : 0
    const w = pace.current
    if (raw < 0.5) { w.time += raw; w.n++ }
    if (w.n >= 40) { if (w.time / w.n > 1 / 33 && w.level < 3) { w.level++; setDpr(Math.max(0.6, best * [1, 0.8, 0.64, 0.5][w.level]!)); if (w.level === 3) fx.bloom.enabled = false } w.time = w.n = 0 }
    fx.composer.render(raw)
  }, 1)
  return null
}
