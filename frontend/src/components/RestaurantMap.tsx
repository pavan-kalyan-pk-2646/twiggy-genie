import L from 'leaflet'
import 'leaflet/dist/leaflet.css'
import { MapPin } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { api } from '../lib/api'
import { useStore } from '../lib/store'
import type { Restaurant, User } from '../lib/types'
import { currentAddress } from './LocationDialog'

const el = (tag: string, text: string, className = '') => { const e = document.createElement(tag); e.textContent = text; e.className = className; return e } // text only, so a restaurant's name can never become markup

/** Restaurants at the coordinates the dataset gives them. A restaurant without coordinates is counted below the map, not placed by guesswork. */
export default function RestaurantMap({ places }: { places: Restaurant[] }) {
  const box = useRef<HTMLDivElement>(null), map = useRef<L.Map | null>(null), layer = useRef<L.LayerGroup | null>(null), pin = useRef<L.CircleMarker | null>(null), nav = useNavigate(), { user, setUser, say } = useStore()
  const [spot, setSpot] = useState<L.LatLng | null>(null), [busy, setBusy] = useState(false), [tilesDown, setTilesDown] = useState(false)
  const here = user ? currentAddress(user) : undefined, located = places.filter((r) => r.latitude != null && r.longitude != null)
  useEffect(() => {
    const m = L.map(box.current!, { scrollWheelZoom: false, zoomAnimation: false, fadeAnimation: false, markerZoomAnimation: false }).setView([17.42, 78.45], 11)
    L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', { maxZoom: 18, minZoom: 9, attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors' }).on('tileerror', () => setTilesDown(true)).on('tileload', () => setTilesDown(false)).addTo(m)
    layer.current = L.layerGroup().addTo(m)
    m.on('click', (e) => setSpot(e.latlng))
    map.current = m
    return () => { m.remove(); map.current = null }
  }, [])
  useEffect(() => {
    const m = map.current, g = layer.current
    if (!m || !g) return
    g.clearLayers()
    const at: L.LatLngTuple[] = []
    for (const r of located) {
      const p: L.LatLngTuple = [r.latitude!, r.longitude!], card = el('div', '', 'map-card')
      const open = el('button', 'See the menu', 'btn btn-gold btn-sm') as HTMLButtonElement
      open.type = 'button'; open.onclick = () => nav(`/restaurants/${r.restaurant_id}`)
      card.append(el('strong', r.name), el('span', [r.cuisines.join(', '), r.rating ? `★ ${r.rating.toFixed(1)}` : ''].filter(Boolean).join(' · ')), el('span', r.is_open ? `${r.distance_km} km, about ${r.eta_minutes} min` : 'Not taking orders'), open)
      L.circleMarker(p, { radius: 9, color: '#17120f', weight: 2, fillColor: r.is_open ? '#b23a2e' : '#9d8b7c', fillOpacity: 1 }).bindPopup(card).bindTooltip(el('span', r.name)).addTo(g)
      at.push(p)
    }
    if (here?.latitude != null && here.longitude != null) {
      const p: L.LatLngTuple = [here.latitude, here.longitude]
      L.circleMarker(p, { radius: 11, color: '#17120f', weight: 3, fillColor: '#f5b52e', fillOpacity: 1 }).bindTooltip(el('span', here.precision === 'exact' ? 'Delivering here' : `Delivering around ${here.area || `${here.city} centre`}`)).addTo(g); at.push(p)
    }
    if (at.length) m.fitBounds(L.latLngBounds(at), { padding: [30, 30], maxZoom: 14, animate: false })
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [places, here?.id, here?.latitude, here?.longitude])
  useEffect(() => { // where the customer pressed
    pin.current?.remove(); pin.current = null
    if (spot && map.current) pin.current = L.circleMarker(spot, { radius: 8, color: '#f5b52e', weight: 3, fillOpacity: 0 }).addTo(map.current)
  }, [spot])
  const deliver = async () => {
    if (!spot || !user) return
    setBusy(true)
    try {
      const { lat: latitude, lng: longitude } = spot, at = await api<{ served: boolean; city: string; area: string; distance_km: number }>('/api/locate', 'POST', { latitude, longitude })
      if (!at.served) say(`That’s about ${Math.round(at.distance_km)} km from ${at.city}, the nearest city we have restaurants in.`, true)
      else {
        const old = user.addresses.find((a) => a.label === 'Map pin'), body = { label: 'Map pin', line1: 'Point chosen on the map', area: at.area, city: at.city, latitude, longitude, is_default: true }
        await (old ? api(`/api/me/addresses/${old.id}`, 'PUT', body) : api('/api/me/addresses', 'POST', body))
        setUser(await api<User>('/api/me')); say(`Delivering to ${at.area || at.city}`); setSpot(null)
      }
    } catch (e) { say((e as Error).message, true) }
    setBusy(false)
  }
  return (
    <div>
      <div ref={box} className="isolate h-[26rem] overflow-hidden rounded-xl bg-plum ring-1 ring-line sm:h-[34rem]" role="region" aria-label="Map of restaurants" />
      <div className="mt-3 flex min-h-12 flex-wrap items-center gap-x-4 gap-y-2">
        {spot ? <><button type="button" className="btn btn-gold btn-sm" disabled={busy} onClick={() => void deliver()}><MapPin className="size-4" />Deliver to this point</button><button type="button" className="btn btn-glass btn-sm" onClick={() => setSpot(null)}>Never mind</button></> : <p className="text-oat">Press a marker for a restaurant, or anywhere else on the map to deliver there. Gold is your delivery location, red is open, grey is closed.</p>}
      </div>
      {tilesDown && <p role="status" className="text-coral">The street map isn’t loading. The markers are still in the right places.</p>}
      {places.length > located.length && <p className="text-oat">{places.length - located.length} without published coordinates {places.length - located.length === 1 ? 'is' : 'are'} only in the list.</p>}
    </div>
  )
}
