import * as THREE from 'three'

export const lathe = (points: number[][], segments = 64, steps = 60) =>
  new THREE.LatheGeometry(new THREE.SplineCurve(points.map(([x, y]) => new THREE.Vector2(x, y))).getPoints(steps), segments)
/** Straight edges between points, for carved stone. */
export const turned = (points: number[][], segments = 40) => new THREE.LatheGeometry(points.map(([x, y]) => new THREE.Vector2(x, y)), segments)

/** Pillar shaft with flutes cut into it and a slight swelling, as real stone columns have. */
export function flutedShaft(radius: number, height: number, flutes = 16) {
  const g = new THREE.CylinderGeometry(1, 1, height, flutes * 6, 12, true), p = g.attributes.position as THREE.BufferAttribute
  for (let i = 0; i < p.count; i++) {
    const x = p.getX(i), y = p.getY(i), z = p.getZ(i), a = Math.atan2(z, x), k = y / height + 0.5
    const r = radius * (1 - 0.12 * k + 0.05 * Math.sin(k * Math.PI)) * (1 - 0.055 * Math.abs(Math.cos(a * flutes / 2)) ** 3)
    p.setXYZ(i, Math.cos(a) * r, y, Math.sin(a) * r)
  }
  g.computeVertexNormals()
  return g
}

/** Outline of the palace's cusped arch, one unit half-width, springing from y = 0. */
export function cuspedPath(lobes = 7, rise = 1.15) {
  const pts: THREE.Vector2[] = []
  for (let i = 0; i < lobes; i++) for (let k = 0; k < 12; k++) {
    const u = (i + k / 12) / lobes, a = Math.PI * (1 - u), bulge = 1 + 0.13 * Math.sin((k / 12) * Math.PI), peak = 1 + 0.16 * Math.exp(-(((a - Math.PI / 2) / 0.22) ** 2))
    pts.push(new THREE.Vector2(Math.cos(a) * bulge, Math.sin(a) * rise * bulge * peak))
  }
  pts.push(new THREE.Vector2(1, 0))
  return pts
}

/** A wall panel with the cusped arch cut out of it, and the gold moulding that follows the cut. */
export function archPanel(half: number, opening: number, top: number, depth: number, rise = 1.15) {
  const path = cuspedPath(7, rise).map((p) => p.multiplyScalar(opening))
  const s = new THREE.Shape([new THREE.Vector2(-half, 0), new THREE.Vector2(-half, top), new THREE.Vector2(half, top), new THREE.Vector2(half, 0), new THREE.Vector2(opening, 0), ...path.slice(1, -1).reverse(), new THREE.Vector2(-opening, 0)])
  const stone = new THREE.ExtrudeGeometry(s, { depth, bevelEnabled: true, bevelSize: 0.05, bevelThickness: 0.05, bevelSegments: 2 })
  stone.translate(0, 0, -depth / 2)
  const line = new THREE.CatmullRomCurve3(path.map((p) => new THREE.Vector3(p.x, p.y, 0)), false, 'centripetal')
  const trim = new THREE.TubeGeometry(line, 170, 0.075, 8)
  const front = trim.clone().translate(0, 0, depth / 2 + 0.07)
  return { stone, trim: front, back: trim.translate(0, 0, -depth / 2 - 0.07) }
}
