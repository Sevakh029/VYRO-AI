import { useEffect, useMemo, useState, useSyncExternalStore } from 'react'
import { CircleMarker, GeoJSON, MapContainer, Popup, TileLayer } from 'react-leaflet'
import VehiclePopup from './VehiclePopup'
import { SignalMarker } from './SignalMarker'
import { getSignalId } from './signalId'
import { generateMockIntersectionStates } from '../mockSignals'
import { aggregateEdgeSpeeds, getRoadSpeedStyle } from './roadSpeed'

const CENTER = [40.20408, 44.49249]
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
    Array.isArray(coordinates) &&
    Number.isFinite(coordinates[0]) &&
    Number.isFinite(coordinates[1])
  )
}

function MapArea({
  vehicles = [],
  advisories = {},
  intersectionsById = {},
  useMockSignals = false,
  onMockMessage,
  vehicleItems = [],
}) {
  const [network, setNetwork] = useState(null)
  const [networkError, setNetworkError] = useState(false)
  const staleVehicles = new Set(vehicleItems.filter((v) => v.stale).map((v) => v.value.vehicle_id))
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
    fetch('/yerevan_network.geojson')
      .then((response) => {
        if (!response.ok) {
          throw new Error(`Network GeoJSON request failed: ${response.status}`)
        }
        return response.json()
      })
      .then((data) => {
        if (!Array.isArray(data?.features) || !data.features.length) {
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
      features: features.filter((feature) => feature.geometry?.type === 'LineString'),
    }),
    [features],
  )
  const signals = useMemo(
    () => features.filter(isSignalFeature),
    [features],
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
      <div className="panel-heading">
        <h2 id="map-heading">Network map</h2>
        <p>Live vehicle positions in Yerevan. Select a ring for signal timing or a dot for vehicle details.</p>
        {networkError && <p role="alert">Road and signal geometry unavailable. Reload the map.</p>}
        {!network && !networkError && <p role="status">Loading road and signal geometry…</p>}
      </div>
      <div className="map">
        <MapContainer center={CENTER} zoom={14} scrollWheelZoom aria-label="Yerevan network map">
          <TileLayer
            attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
            url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
          />
          {roads.features.length > 0 && (
            <GeoJSON
              data={roads}
              style={(feature) => getRoadSpeedStyle(feature, edgeSpeeds)}
            />
          )}
          {signals.map((feature, index) => (
            <SignalMarker
              key={getSignalId(feature, index)}
              feature={feature}
              index={index}
              intersectionsById={intersectionsById}
              now={now}
            />
          ))}
          {vehicles.map((vehicle) => (
            <CircleMarker
              key={vehicle.vehicle_id}
              center={[vehicle.latitude, vehicle.longitude]}
              radius={6}
              pathOptions={{
                className: 'vehicle-position',
                color: staleVehicles.has(vehicle.vehicle_id)
                  ? '#9299a3' : vehicle.speed_mps > 0 ? '#3ecfb8' : '#f0b429',
                fillOpacity: 0.95,
              }}
            >
              <Popup>
                {staleVehicles.has(vehicle.vehicle_id) && <span>Last known position · Stale</span>}
                <VehiclePopup
                  vehicle={vehicle}
                  advisoryItem={advisories[vehicle.vehicle_id]}
                  now={now}
                />
              </Popup>
            </CircleMarker>
          ))}
        </MapContainer>
      </div>
      <div className="road-speed-legend" aria-label="Road speed legend">
        <span><i className="legend-swatch free" /> Free (&gt;= 8 m/s)</span>
        <span><i className="legend-swatch moderate" /> Moderate (3–8 m/s)</span>
        <span><i className="legend-swatch congested" /> Congested (&lt; 3 m/s)</span>
        <span><i className="legend-swatch missing" /> Missing observation</span>
      </div>
      <p className="map-note">
        Road and signal positions are from the selected OpenStreetMap candidate;{' '}
        <a href="https://www.openstreetmap.org/copyright">© OpenStreetMap contributors</a>{' '}
        (ODbL). The network is not survey-grade.
      </p>
    </section>
  )
}

export default MapArea
