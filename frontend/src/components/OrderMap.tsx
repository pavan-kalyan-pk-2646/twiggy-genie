import L from 'leaflet'
import 'leaflet/dist/leaflet.css'
import { useEffect, useRef, useState } from 'react'
import type { Order } from '../lib/types'

const WHERE = { exact: 'the point you chose', area: 'the centre of the area you chose', city: 'the city centre, because this address has no area' }
const dot = (p: L.LatLngTuple, fillColor: string, label: string) => {
  const e = document.createElement('span'); e.textContent = label // text only: a name can never become markup
  return L.circleMarker(p, { radius: 11, color: '#17120f', weight: 3, fillColor, fillOpacity: 1 }).bindTooltip(e, { permanent: true, direction: 'top', offset: [0, -10] })
}

/** The two real ends of the journey and the straight line between them. No rider is drawn: this app has no rider position to show. */
export default function OrderMap({ o }: { o: Order }) {
  const box = useRef<HTMLDivElement>(null), [down, setDown] = useState(false), from = o.restaurant_at, to = o.destination_at
  useEffect(() => {
    if (!from || !box.current) return
    const m = L.map(box.current, { scrollWheelZoom: false, zoomAnimation: false, fadeAnimation: false, markerZoomAnimation: false }), a: L.LatLngTuple = [from.latitude, from.longitude]
    L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', { maxZoom: 18, minZoom: 8, attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors' }).on('tileerror', () => setDown(true)).on('tileload', () => setDown(false)).addTo(m)
    dot(a, '#b23a2e', o.restaurant_name).addTo(m)
    if (to) {
      const b: L.LatLngTuple = [to.latitude, to.longitude]
      L.polyline([a, b], { color: '#b23a2e', weight: 4, dashArray: '2 9' }).addTo(m)
      dot(b, '#f5b52e', o.deliver_to.label || 'Delivery address').addTo(m)
      m.fitBounds(L.latLngBounds([a, b]), { padding: [56, 56], maxZoom: 15, animate: false })
    } else m.setView(a, 14)
    return () => { m.remove() }
    // Only the two ends matter. A status update must not rebuild the map.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [o.order_id, from?.latitude, from?.longitude, to?.latitude, to?.longitude])
  if (!from) return <p className="text-oat">This restaurant has no published coordinates, so there is no map.</p>
  return (
    <div>
      <div ref={box} className="isolate h-72 overflow-hidden rounded-xl bg-ocean ring-1 ring-line sm:h-80" role="region" aria-label={`Map from ${o.restaurant_name} to your delivery address`} />
      <p className="mt-3 text-base text-oat">{to ? `${o.distance_km} km by our estimate. The dashed line is direct, not the road route, and it ends at ${WHERE[to.precision]}.` : 'This order was placed before delivery points were saved, so only the restaurant is shown.'} There is no live rider position.</p>
      {down && <p role="status" className="text-coral">The street map isn’t loading. The markers are still in the right places.</p>}
    </div>
  )
}
