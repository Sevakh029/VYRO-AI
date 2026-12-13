import { useEffect, useMemo, useState, useSyncExternalStore } from 'react'
import { CircleMarker, GeoJSON, MapContainer, Popup, TileLayer } from 'react-leaflet'
import { SignalMarker } from './SignalMarker'
import VehiclePopup from './VehiclePopup'
import { getSignalId } from './signalId'
import { generateMockIntersectionStates } from '../mockSignals'
import { edgeSpeedColor, estimateEdgeSpeeds } from '../edgeSpeeds'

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
  intersectionsById = {},
  useMockSignals = false,
  onMockMessage,
  onSignalIdsChange,
  onNetworkStatusChange,
  vehicleItems = [],
  advisoriesByVehicle = {},
}) {
  const [network, setNetwork] = useState(null)
  const [networkError, setNetworkError] = useState(null)
  const [networkStatus, setNetworkStatus] = useState('loading')
  const now = useSyncExternalStore(
    subscribeToClock,
    getClockSnapshot,
    getClockSnapshot,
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
        if (active) {
          setNetwork(data)
          setNetworkError(null)
          setNetworkStatus('ready')
        }
      })
      .catch((error) => {
        console.error('Unable to load network GeoJSON', error)
        if (active) {
          setNetworkError(error.message)
          setNetworkStatus('error')
        }
      })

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
  const edgeSpeeds = useMemo(
    () =>
      estimateEdgeSpeeds(
        vehicleItems
          .filter((item) => !item.stale)
          .map((item) => item.value),
        roads.features,
      ),
    [roads.features, vehicleItems],
  )
  useEffect(() => {
    onSignalIdsChange?.(signalIds)
  }, [onSignalIdsChange, signalIds])

  useEffect(() => {
    onNetworkStatusChange?.(networkStatus)
  }, [networkStatus, onNetworkStatusChange])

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
        <p>Live vehicle positions within the selected Yerevan network.</p>
      </div>
      {networkError && (
        <p className="panel-state panel-error" role="alert">
          Network map failed to load: {networkError}
        </p>
      )}
      {!network && !networkError && (
        <p className="panel-state" role="status">Loading network map…</p>
      )}
      {network && features.length === 0 && (
        <p className="panel-state">The network map contains no features.</p>
      )}
      <div className="map">
        <div className="speed-legend" aria-label="Observed edge speed legend">
          <strong>Observed speed by nearest mapped edge · TODO(1.31)</strong>
          <span><i className="speed-swatch speed-slow" />Slow &lt; 5 km/h</span>
          <span><i className="speed-swatch speed-medium" />Moderate 5–20 km/h</span>
          <span><i className="speed-swatch speed-fast" />Fast ≥ 20 km/h</span>
          <span><i className="speed-swatch speed-none" />No fresh vehicle</span>
        </div>
        <MapContainer center={CENTER} zoom={14} scrollWheelZoom aria-label="Yerevan network map">
          <TileLayer
            attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
            url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
          />
          {roads.features.length > 0 && (
            <GeoJSON
              data={roads}
              style={(feature) => {
                const edgeId = feature?.properties?.edge_id
                const speed =
                  typeof edgeId === 'string' ? edgeSpeeds[edgeId] : undefined
                return {
                  color: edgeSpeedColor(speed),
                  weight: 5,
                  opacity: speed === undefined ? 0.45 : 0.9,
                }
              }}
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
                color: vehicle.speed_mps > 0 ? '#3ecfb8' : '#f0b429',
                fillOpacity: 0.95,
              }}
            >
              <Popup>
                <VehiclePopup
                  vehicle={vehicle}
                  advisoryItem={advisoriesByVehicle[vehicle.vehicle_id]}
                  now={now}
                />
              </Popup>
            </CircleMarker>
          ))}
        </MapContainer>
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
