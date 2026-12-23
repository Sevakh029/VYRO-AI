import NetworkHealthPanel from './components/NetworkHealthPanel'
import CongestionAlerts from './components/CongestionAlerts'
import { useEffect, useState } from 'react'
import KpiPanel from './components/KpiPanel'
import MapArea from './components/MapArea'
import NetworkActivity from './components/NetworkActivity'
import { CommandAckPanel } from './components/CommandAckPanel'
import DemoControls from './components/DemoControls'
import ComparisonPanel from './components/ComparisonPanel'
import { PerSignalPanel } from './components/PerSignalPanel'
import { useWebSocket } from './useWebSocket'
import './App.css'
import './console.css'

const sections = [['overview', 'Network'], ['signals', 'Junction'], ['comparison', 'Analysis']]

function App() {
  const [active, setActive] = useState('overview')
  useEffect(() => {
    function track() {
      const current = sections.filter(([id]) =>
        document.getElementById(id)?.getBoundingClientRect().top <= 110)
      setActive(window.scrollY > 0 && window.scrollY + window.innerHeight >= document.documentElement.scrollHeight - 2
        ? 'comparison' : current.at(-1)?.[0] ?? 'overview')
    }
    window.addEventListener('scroll', track)
    return () => window.removeEventListener('scroll', track)
  }, [])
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
  const vehicles = store.vehicleFrame ?? Object.values(store.vehicles)
  const intersections = Object.values(store.intersections).map((item) => ({
    ...item.value, stale: item.stale || status !== 'open',
  }))
  const alerts = (metrics?.congested_approaches ?? []).map((edge) => ({
    id: edge,
    message: 'Congestion on approach ' + edge,
    stale: !fresh || !metrics.observed_approaches?.includes(edge),
    source: 'live',
  }))
  const staleVehicles = vehicles.filter((item) => item.stale || status !== 'open').length
  const latestAdvisory = Object.values(store.advisories)
    .filter((item) => item.source === 'live')
    .sort((a, b) => b.lastUpdated - a.lastUpdated)[0]
  return (
    <div id="overview" className="dashboard">
      <header className="mast">
        <strong className="wordmark">
          <svg viewBox="0 0 44 26" aria-hidden="true">
            <path fill="#66efb8" d="M0 1h12l10 12L32 1h12L27 25H17z"/>
          </svg>VYRO
        </strong>
        <nav aria-label="Dashboard sections">
          {sections.map(([id, label]) => (
            <a key={id} href={'#' + id} aria-current={active === id ? 'location' : undefined}>{label}</a>
          ))}
        </nav>
        {fresh && metrics.scenario_label && metrics.seed != null && (
          <span className="live-run" aria-label="Current simulation">
            <span>{metrics.scenario_label}</span> <span>Seed {metrics.seed}</span>
          </span>
        )}
        <a className="custom-junction" href="#operations">Operations</a>
        <a href="#operations" title="Open operations and health" className={fresh ? 'feed ready' : 'feed'}>
          <span role="status">{connectionStatus}</span>
        </a>
      </header>
      <main className="dashboard-main">
        <div className="stage">
          <MapArea
            expectedVehicles={fresh ? metrics.vehicle_count : null}
            demand={fresh ? metrics.scenario_label : null}
            connected={status === 'open'}
            advisories={store.advisories}
            vehicleItems={vehicles}
            intersectionsById={store.intersections}
            useMockSignals={
              import.meta.env.VITE_USE_MOCK_SIGNALS === 'true' &&
              !store.hasLiveIntersectionData
            }
            onMockMessage={ingestMockMessage}
          />
          <KpiPanel
            store={store}
            onMockMessage={ingestMockMessage}
            useMockKpis={
              import.meta.env.VITE_USE_MOCK_KPIS === 'true' &&
              !store.hasLiveMetricsData
            }
          />
        </div>
        <h2 id="operations">Operations</h2>
        <p className="telemetry-note">
          SUMO counts all active vehicles. Stopped means speed at or below 0.1 m/s or a positive wait.
          Map markers use speed alone and show the front position from the latest SUMO snapshot.
          Mean speed averages up to 60 network snapshots. Charts show local clock time.
          {store.droppedMessages > 0 && <strong> Invalid messages ignored: {store.droppedMessages}</strong>}
        </p>
        <DemoControls metrics={fresh ? metrics : null} />
        {latestAdvisory && (
          <p className="card advisory-summary">
            Last advisory for vehicle {latestAdvisory.value.vehicle_id}
            {' · '}{latestAdvisory.value.message}
            {(latestAdvisory.stale || status !== 'open') && ' · Stale'}
          </p>
        )}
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
        <h2 id="signals">Signal intelligence</h2>
        <NetworkActivity
          online={vehicles.length - staleVehicles}
          offline={staleVehicles}
          alertCount={fresh && metrics.observed_approaches?.length ? alerts.filter((a) => !a.stale).length : '-'}
          intersections={intersections}
        />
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
