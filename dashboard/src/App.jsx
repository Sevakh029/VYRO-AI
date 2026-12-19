import NetworkHealthPanel from './components/NetworkHealthPanel'
import CongestionAlerts from './components/CongestionAlerts'
import Header from './components/Header'
import KpiPanel from './components/KpiPanel'
import MapArea from './components/MapArea'
import NetworkActivity from './components/NetworkActivity'
import { CommandAckPanel } from './components/CommandAckPanel'
import DemoControls from './components/DemoControls'
import ComparisonPanel from './components/ComparisonPanel'
import { PerSignalPanel } from './components/PerSignalPanel'
import { useWebSocket } from './useWebSocket'
import './App.css'

function App() {
  const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
  const backendHost = import.meta.env.VITE_BACKEND_WS_HOST || window.location.host
  const { status, store, ingestMockMessage } = useWebSocket(
    `${protocol}//${backendHost}/ws`,
  )
  const metrics = store.metrics?.source === 'live' ? store.metrics.value : null
  const fresh = !!metrics && !store.metrics.stale && status === 'open'
  const connectionStatus =
    status === 'open'
      ? (fresh ? 'Live' : metrics ? 'Telemetry stale' : 'Waiting for telemetry')
      : status === 'reconnecting'
        ? 'Reconnecting'
        : status === 'closed'
          ? 'Disconnected'
          : 'Connecting'
  const vehicleList = Object.values(store.vehicles).map((item) => item.value)
  const intersections = Object.values(store.intersections).map((item) => ({
    ...item.value, stale: item.stale || status !== 'open',
  }))
  const alerts = (metrics?.congested_approaches ?? []).map((edge) => ({
    id: edge,
    message: 'Congestion on approach ' + edge,
    stale: !fresh || !metrics.observed_approaches?.includes(edge),
    source: 'live',
  }))
  const staleVehicles = Object.values(store.vehicles).filter((item) => item.stale).length
  const latestAdvisory = Object.values(store.advisories)
    .filter((item) => item.source === 'live')
    .sort((a, b) => b.lastUpdated - a.lastUpdated)[0]
  return (
    <div className="dashboard">
      <Header status={{ label: connectionStatus, tone: fresh ? 'ok' : 'alert' }} />
      <main className="dashboard-main">
        <DemoControls metrics={fresh ? metrics : null} />
        {latestAdvisory && (
          <p className="card advisory-summary">
            Last advisory for vehicle {latestAdvisory.value.vehicle_id}
            {' · '}{latestAdvisory.value.message}
            {(latestAdvisory.stale || status !== 'open') && ' · Stale'}
          </p>
        )}
        <KpiPanel
          store={store}
          onMockMessage={ingestMockMessage}
          useMockKpis={
            import.meta.env.VITE_USE_MOCK_KPIS === 'true' &&
            !store.hasLiveMetricsData
          }
        />
        <div className="dashboard-grid">
          <MapArea
            vehicles={vehicleList}
            advisories={store.advisories}
            vehicleItems={Object.values(store.vehicles)}
            intersectionsById={store.intersections}
            useMockSignals={
              import.meta.env.VITE_USE_MOCK_SIGNALS === 'true' &&
              !store.hasLiveIntersectionData
            }
            onMockMessage={ingestMockMessage}
          />
          <NetworkActivity
            online={vehicleList.length - staleVehicles}
            offline={staleVehicles}
            alertCount={fresh && metrics.observed_approaches?.length ? alerts.filter((a) => !a.stale).length : '-'}
            intersections={intersections}
          />
        </div>
        <div className="dashboard-grid">
          <NetworkHealthPanel
            apiBaseUrl="/api"
            commandHistory={store.commandHistory}
            status={status}
            bridgeFallbackCount={fresh ? metrics.fallback_count : null}
          />
          <CongestionAlerts
            alerts={alerts}
            status={status}
            available={fresh && !!metrics.observed_approaches?.length}
          />
        </div>
        <CommandAckPanel
          history={store.commandHistory}
          onMockMessage={ingestMockMessage}
          useMockCommands={
            import.meta.env.VITE_USE_MOCK_COMMANDS === 'true' &&
            !store.hasLiveCommandData
          }
        />
        <PerSignalPanel
          intersections={store.intersections}
          history={store.commandHistory}
          decisions={store.decisions}
        />
        <ComparisonPanel />
      </main>
    </div>
  )
}

export default App
