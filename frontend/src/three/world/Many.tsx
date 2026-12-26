import { useLayoutEffect, useRef } from 'react'
import * as THREE from 'three'

export type Place = [x: number, y: number, z: number, turnY?: number, scale?: number | [number, number, number], tiltX?: number, tiltZ?: number]

/** One draw call for many copies of the same thing. */
export function Many({ geometry, material, at, shadow, tint }: { geometry: THREE.BufferGeometry; material: THREE.Material; at: Place[]; shadow?: boolean; tint?: (i: number) => THREE.ColorRepresentation }) {
  const ref = useRef<THREE.InstancedMesh>(null)
  useLayoutEffect(() => {
    const mesh = ref.current!, o = new THREE.Object3D(), c = new THREE.Color()
    at.forEach(([x, y, z, ry = 0, s = 1, rx = 0, rz = 0], i) => {
      o.position.set(x, y, z); o.rotation.set(rx, ry, rz, 'YXZ')
      if (typeof s === 'number') o.scale.setScalar(s); else o.scale.set(...s)
      o.updateMatrix(); mesh.setMatrixAt(i, o.matrix)
      if (tint) mesh.setColorAt(i, c.set(tint(i)))
    })
    mesh.instanceMatrix.needsUpdate = true
    if (mesh.instanceColor) mesh.instanceColor.needsUpdate = true
    mesh.computeBoundingSphere()
  }, [at, tint])
  return <instancedMesh ref={ref} args={[geometry, material, at.length]} castShadow={shadow} receiveShadow={shadow} dispose={null} />
}
