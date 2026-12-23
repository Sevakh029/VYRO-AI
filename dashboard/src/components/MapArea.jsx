import { memo, useEffect, useMemo, useRef, useState, useSyncExternalStore } from 'react'
import { useMap, GeoJSON, SVGOverlay, MapContainer, Marker, Popup } from 'react-leaflet'
import { divIcon, latLngBounds } from 'leaflet'
import { position, roadFeature, vehicleBearing } from './localNetwork'
import './localNetwork.css'
import { stoppedBySpeed } from '../kpiMetrics'
import { isStale } from '../store'
import VehiclePopup from './VehiclePopup'
import { SignalMarker } from './SignalMarker'
import { getSignalId } from './signalId'
import { generateMockIntersectionStates } from '../mockSignals'
import { aggregateEdgeSpeeds, getRoadSpeedObservation, getRoadSpeedStyle } from './roadSpeed'

const FIT = { padding: [32, 32], maxZoom: 18 }
const streetBounds = [[40.22 - 3200 / 111040, 44.48], [40.22, 44.48 + 2400 / 85110]]

// Decorative canopy sits underneath the project road and building layers.
const canopy = Array.from({ length: 1050 }, (_, i) => (
  <use key={i} href="#vyro-tree"
    transform={'translate(' + (1170 + Math.sin(i * 17.57) * 122) + ' ' +
      (1838 + Math.cos(i * 12.78) * 105) + ') rotate(' + i * 61 + ') scale(' + (.72 + i % 4 * .14) + ')'}
    fill={i % 2 ? '#42634d' : '#4a6854'} />
))


// Keep the static SVG separate from frequent WebSocket updates.
const Streets = memo(function Streets({ art }) {
  const map = useMap()
  useEffect(() => {
    function scale() {
      // SUMO reports the front bumper. Use the local metres-per-pixel ratio.
      const px = 256 * 2 ** map.getZoom() / (40075017 * Math.cos(40.20344 * Math.PI / 180))
      const style = map.getContainer().style
      style.setProperty('--car-length', Math.max(7, 5 * px) + 'px')
      style.setProperty('--car-width', Math.max(4, 1.85 * px) + 'px')
      style.setProperty('--lamp-scale', Math.max(.45, Math.min(1, px / 3)).toString())
    }
    scale()
    map.on('zoomend', scale)
    return () => { map.off('zoomend', scale) }
  }, [map])
  return (
    <SVGOverlay bounds={streetBounds} pane="tilePane"
      attributes={{ viewBox: '0 0 2400 3200', preserveAspectRatio: 'none' }}>
      <defs>
        <g id="vyro-tree">
          <path d="M-1.4-.7 Q-1.6-2 0-1.8 Q1-2.4 1.3-1.1 Q2.4-.6 1.8.6 Q1.7 1.9 .5 1.8 Q-.5 2.4-1.2 1.4 Q-2.5 1-1.9 0Z" stroke="#213b30" strokeWidth=".12"/>
          <path d="M-1.1-.7Q0-1.9.7-.8L.3-.3Q-.6-.7-1.1-.1Z" fill="#86a475" opacity=".38"/>
          <circle r=".18" fill="#213b30"/>
        </g>
      </defs>
      {canopy}
      <g dangerouslySetInnerHTML={art} />
    </SVGOverlay>
  )
})

// The checked-in Yerevan network and its Webster plan both use GG, yy, rr.
function SignalLamp({ position, phase, label, children }) {
  const marker = useRef(null)
  const icon = useMemo(() => divIcon({
    className: 'signal-position',
    iconSize: [16, 34],
    html: '<span class="vyro-lamp"><i></i><i></i><i></i></span>',
  }), [])
  useEffect(() => {
    const node = marker.current?.getElement()
    if (!node) return
    const light = ['green', 'yellow', 'red'][phase] ?? 'unknown'
    node.setAttribute('aria-label', 'Signal ' + label + ', ' + light)
    node.dataset.light = light
    node.querySelectorAll('i').forEach((lamp, i) => lamp.classList.toggle('lit', 2 - i === phase))
  }, [phase, label])
  return (
    <Marker ref={marker} position={position} icon={icon} title={String(label)} zIndexOffset={500}>
      {children}
    </Marker>
  )
}

const VehicleMarker = memo(function VehicleMarker({ vehicle, stale, advisoryItem, now }) {
  const marker = useRef(null)
  const bearing = vehicleBearing(vehicle.heading_deg)
  const status = stale ? 'stale' : stoppedBySpeed(vehicle.speed_mps) ? 'stopped' : 'moving'
  const icon = useMemo(() => divIcon({
    className: 'vehicle-position',
    iconSize: [14, 14],
    html: '<span></span>',
  }), [])
  const center = useMemo(() => position([vehicle.longitude, vehicle.latitude]), [vehicle])
  useEffect(() => {
    const node = marker.current?.getElement()
    if (!node) return
    node.classList.remove('stale', 'moving', 'stopped')
    node.classList.add(status)
    node.title = vehicle.vehicle_id + ' · ' + status
    node.setAttribute('aria-label', 'Vehicle ' + node.title)
    const car = node.firstElementChild
    car.className = bearing === null ? 'unknown-bearing' : 'car-body'
    // Preserve the short turn across north, e.g. 359 to 1 degrees.
    const old = Number(car.dataset.rotation ?? bearing)
    const rotation = old + (((bearing - old) % 360 + 540) % 360 - 180)
    car.dataset.rotation = String(rotation)
    car.style.transform = bearing === null ? '' : 'rotate(' + rotation + 'deg)'
  }, [vehicle, status, bearing])
  if (!center) return null
  return (
    <Marker ref={marker} position={center} icon={icon} title={vehicle.vehicle_id}
      riseOnHover>
      <Popup autoPanPadding={[36, 68]}>
        {stale && <span>Last known position · Stale</span>}
        <VehiclePopup vehicle={vehicle} advisoryItem={advisoryItem} now={now} />
      </Popup>
    </Marker>
  )
})

let clockNow = Date.now()
let clockTimer
const clockSubscribers = new Set()


function getClockSnapshot() {
  return clockNow
}

function subscribeToClock(subscriber) {
  clockSubscribers.add(subscriber)
  if (clockSubscribers.size === 1) {
    clockNow = Date.now()
    clockTimer = window.setInterval(() => {
      clockNow = Date.now()
      clockSubscribers.forEach((notify) => notify())
    }, 1000)
    subscriber()
  }

  return () => {
    clockSubscribers.delete(subscriber)
    if (clockSubscribers.size === 0) {
      window.clearInterval(clockTimer)
      clockTimer = undefined
    }
  }
}

function isSignalFeature(feature) {
  const coordinates = feature?.geometry?.coordinates
  return (
    feature?.properties?.kind === 'signal' &&
    feature.geometry?.type === 'Point' &&
    position(coordinates) !== null
  )
}

function MapArea({
  demand,
  expectedVehicles,
  connected = true,
  advisories = {},
  intersectionsById = {},
  useMockSignals = false,
  onMockMessage,
  vehicleItems = [],
}) {
  const [showSpeed, setShowSpeed] = useState(true)
  const mapRef = useRef(null)
  const [network, setNetwork] = useState(null)
  const [networkError, setNetworkError] = useState(false)
  useEffect(() => {
    const map = mapRef.current
    if (!map || typeof ResizeObserver === 'undefined') return
    const observer = new ResizeObserver(() => map.invalidateSize({ animate: false }))
    observer.observe(map.getContainer())
    return () => observer.disconnect()
  }, [network])
  const now = useSyncExternalStore(
    subscribeToClock,
    getClockSnapshot,
    getClockSnapshot,
  )
  const edgeSpeeds = useMemo(
    () => aggregateEdgeSpeeds(vehicleItems, now),
    [vehicleItems, now],
  )

  useEffect(() => {
    let active = true
    Promise.all([fetch('/yerevan_network.geojson'), import('../streets')])
      .then(async ([response, { streets }]) => {
        if (!response.ok) {
          throw new Error(`Network GeoJSON request failed: ${response.status}`)
        }
        return { ...await response.json(), art: { __html: streets } }
      })
      .then((data) => {
        if (!Array.isArray(data?.features) || !data.features.some(roadFeature)) {
          throw new Error('Missing map features')
        }
        if (active) setNetwork(data)
      })
      .catch(() => { if (active) setNetworkError(true) })

    return () => {
      active = false
    }
  }, [])

  const features = useMemo(
    () => (Array.isArray(network?.features) ? network.features : []),
    [network],
  )
  const roads = useMemo(
    () => ({
      type: 'FeatureCollection',
      features: features.filter(roadFeature),
    }),
    [features],
  )
  const signals = useMemo(
    () => features.filter(isSignalFeature),
    [features],
  )
  const bounds = useMemo(() => {
    const area = latLngBounds([])
    for (const road of roads.features) {
      for (const point of road.geometry.coordinates) area.extend(position(point))
    }
    for (const signal of signals) area.extend(position(signal.geometry.coordinates))
    return area
  }, [roads, signals])
  const focus = useMemo(
    () => signals.length ? latLngBounds(signals.map((s) => position(s.geometry.coordinates))) : bounds,
    [signals, bounds],
  )
  const signalIds = useMemo(
    () => signals.map((feature, index) => getSignalId(feature, index)),
    [signals],
  )

  useEffect(() => {
    if (!useMockSignals || !onMockMessage || signalIds.length === 0) return

    let tick = 0
    const emit = () => {
      const messages = generateMockIntersectionStates(signalIds, tick, Date.now())
      tick += 1
      messages.forEach(onMockMessage)
    }

    emit()
    const timer = window.setInterval(emit, 1000)
    return () => window.clearInterval(timer)
  }, [onMockMessage, signalIds, useMockSignals])

  return (
    <section className="card map-card" aria-labelledby="map-heading">
      <div className="network-header">
        <h2 id="map-heading">Yerevan</h2>
        <span className={demand && !useMockSignals ? 'current' : ''}>{useMockSignals ? 'Mock signals' : demand === 'normal' ? 'Normal demand' : demand || 'Awaiting data'}</span>
      </div>
      <div className="mode"><b>2D</b><button disabled title="Unavailable">3D</button></div>
      <div className="map-message">
        {networkError && <p role="alert">Road and signal geometry unavailable. Reload the map.</p>}
        {!network && !networkError && <p role="status">Loading road and signal geometry…</p>}
      </div>
      <div className="map local-network">
        {network && (
          <MapContainer ref={mapRef} center={[40.20344, 44.49375]} zoom={19.25} zoomSnap={0.25} minZoom={14} maxZoom={21} maxBounds={streetBounds}
            scrollWheelZoom aria-label="Yerevan network map">
            <Streets art={network.art} />
            <GeoJSON
              data={roads}
              interactive={false}
              style={(feature) => {
                return !connected || !showSpeed || getRoadSpeedObservation(feature, edgeSpeeds) === null
                  ? { opacity: 0, weight: 0 }
                  : { ...getRoadSpeedStyle(feature, edgeSpeeds), weight: 3 }
              }}
            />
            {signals.map((feature, index) => (
              <SignalMarker
                Lamp={SignalLamp}
                key={getSignalId(feature, index)}
                feature={feature}
                index={index}
                intersectionsById={connected ? intersectionsById : {}}
                now={now}
              />
            ))}
            {vehicleItems.map(item => (
              <VehicleMarker key={item.value.vehicle_id} vehicle={item.value}
                stale={!connected || isStale(item, now)}
                advisoryItem={advisories[item.value.vehicle_id]} now={now} />
            ))}
          </MapContainer>
        )}
      </div>
      <div className="fleet-key" aria-label="Vehicle legend">

        {expectedVehicles != null && expectedVehicles !== vehicleItems.length &&
          <small role="status">{vehicleItems.length} positions · {expectedVehicles} in SUMO</small>}
        <span>Moving</span><span>Stopped</span><span>Stale</span>

      </div>
      <details className="map-tools" onKeyDown={event => {
        if (event.key === 'Escape') {
          event.currentTarget.open = false
          event.currentTarget.querySelector('summary').focus()
        }
      }}>
        <summary aria-label="Map options" title="Map options">☷</summary>
        <label>Locate signal
          <select value="" onChange={event => {
            const id = event.target.value
            const index = signalIds.indexOf(id)
            if (index < 0) return
            const map = mapRef.current
            map.setView(position(signals[index].geometry.coordinates), 20, { animate: false })
            map.eachLayer(layer => {
              if (layer.options?.title === id && layer.options.icon?.options.className === 'signal-position') {
                layer.openPopup()
              }
            })
            event.target.closest('details').open = false
          }}>
            <option disabled value="">Select ID</option>
            {signalIds.map(id => <option key={id} value={id}>{id}</option>)}
          </select>
        </label>
        <label>Locate vehicle
          <select value="" disabled={!vehicleItems.length} onChange={event => {
            const id = event.target.value
            const vehicle = vehicleItems.find(item => item.value.vehicle_id === id)?.value
            if (!vehicle) return
            const map = mapRef.current
            map.setView([vehicle.latitude, vehicle.longitude], 19.5, { animate: false })
            map.eachLayer(layer => {
              if (layer.options?.title === id && layer.options.icon?.options.className === 'vehicle-position') {
                layer.openPopup()
              }
            })
            event.target.closest('details').open = false
          }}>
            <option disabled value="">Select ID</option>
            {vehicleItems.map(({ value }) => <option key={value.vehicle_id} value={value.vehicle_id}>
              {value.vehicle_id}{advisories[value.vehicle_id] ? ' · advisory' : ''}
            </option>)}
          </select>
        </label>
        <button disabled={!network} onClick={() => mapRef.current?.fitBounds(bounds, FIT)}>Full network</button>
        <button onClick={() => mapRef.current?.fitBounds(focus, FIT)}>Focus signals</button>
        <button onClick={() => mapRef.current?.setView([40.20344, 44.49375], 19.25)}>Recenter</button>
        <button aria-pressed={showSpeed} onClick={() => setShowSpeed(!showSpeed)}>
          Road speeds {showSpeed ? 'on' : 'off'}
        </button>
      {showSpeed && (
        <div className="road-speed-legend" aria-label="Road speed legend">
          <strong>Roads</strong>
          <span><i className="legend-swatch free" /> Free ≥ 8 m/s</span>
          <span><i className="legend-swatch moderate" /> Moderate 3 to &lt;8 m/s</span>
          <span><i className="legend-swatch congested" /> Congested &lt; 3 m/s</span>
          <span><i className="legend-swatch missing" /> No data</span>
        </div>
      )}
      </details>
      <p className="map-note">

        <a href="https://www.openstreetmap.org/copyright">© OpenStreetMap contributors</a>{' '}
        ODbL
      </p>
    </section>
  )
}

export default memo(MapArea)
