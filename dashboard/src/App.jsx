import { useEffect, useState } from 'react'
import Header from './components/Header'
import KpiPanel from './components/KpiPanel'
import ComparisonPage from './components/ComparisonPage'
import CongestionAlerts from './components/CongestionAlerts'
import MapArea from './components/MapArea'
import NetworkHealthPanel from './components/NetworkHealthPanel'
import NetworkActivity from './components/NetworkActivity'
import RunStatus from './components/RunStatus'
import ScenarioPage from './components/ScenarioPage'
import SignalPanel from './components/SignalPanel'
import WhyPhasePanel from './components/WhyPhasePanel'
import { mockDecision } from './decisionLog'
import { useWebSocket } from './useWebSocket'
import { createMockMetricsSnapshot } from './mockMetrics'
import { mockCongestionAlerts } from './mockAlerts'
import './App.css'

function App() {
  const [simulatedAlerts, setSimulatedAlerts] = useState(0)
  const [signalIds, setSignalIds] = useState([])
  const [networkStatus, setNetworkStatus] = useState('loading')
  const [route, setRoute] = useState(window.location.hash || '#/dashboard')
  const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
  const backendHost = import.meta.env.VITE_BACKEND_WS_HOST || '127.0.0.1:8000'
  const backendApiHost =
    import.meta.env.VITE_BACKEND_API_HOST || backendHost
  const backendApiBaseUrl = `${protocol === 'wss:' ? 'https:' : 'http:'}//${backendApiHost}`
  const { status, store, ingestMockMessage } = useWebSocket(
    `${protocol}//${backendHost}/ws`,
  )
  const useMockKpis =
    import.meta.env.VITE_USE_MOCK_KPIS === 'true' && !store.hasLiveMetricsData
  useEffect(() => {
    if (!useMockKpis) return undefined

    let tick = 0
    const emit = () => ingestMockMessage(createMockMetricsSnapshot(tick++))
    emit()
    const timer = window.setInterval(emit, 1000)
    return () => window.clearInterval(timer)
  }, [ingestMockMessage, useMockKpis])
  useEffect(() => {
    const updateRoute = () => setRoute(window.location.hash || '#/dashboard')
    window.addEventListener('hashchange', updateRoute)
    return () => window.removeEventListener('hashchange', updateRoute)
  }, [])
  const connectionStatus =
    status === 'open'
      ? 'Live'
      : status === 'reconnecting'
        ? 'Reconnecting'
        : status === 'closed'
          ? 'Disconnected'
          : 'Connecting'
  const vehicleList = Object.values(store.vehicles).map((item) => item.value)
  const intersections = Object.values(store.intersections).map((item) => item.value)
  const alertCount =
    Object.keys(store.advisories).length + store.commandHistory.length + simulatedAlerts
  const hasStaleData =
    Boolean(store.metrics?.stale) ||
    Object.values(store.vehicles).some((item) => item.stale) ||
    Object.values(store.intersections).some((item) => item.stale) ||
    Object.values(store.advisories).some((item) => item.stale)
  return (
    <div className="dashboard">
      <nav className="app-nav" aria-label="Dashboard navigation">
        <a href="#/dashboard" aria-current={route === '#/dashboard' ? 'page' : undefined}>
          Live dashboard
        </a>
        <a href="#/comparison" aria-current={route === '#/comparison' ? 'page' : undefined}>
          Policy comparison
        </a>
        <a href="#/scenario" aria-current={route === '#/scenario' ? 'page' : undefined}>
          Demo menu
        </a>
      </nav>
      {route === '#/comparison' ? <ComparisonPage /> : route === '#/scenario' ? (
        <ScenarioPage apiBaseUrl={backendApiBaseUrl} />
      ) : (
        <>
          <Header
            status={{ label: connectionStatus, tone: status === 'open' ? 'ok' : 'alert' }}
            stale={hasStaleData}
          />
          <main className="dashboard-main">
        <KpiPanel
          snapshot={store.metrics}
          history={store.metricsHistory}
          status={status}
        />
        <CongestionAlerts
          alerts={
            import.meta.env.VITE_USE_MOCK_ALERTS === 'true'
              ? mockCongestionAlerts
              : []
          }
          status={status}
          useMockAlerts={import.meta.env.VITE_USE_MOCK_ALERTS === 'true'}
        />
        <WhyPhasePanel
          decision={
            import.meta.env.VITE_USE_MOCK_DECISIONS === 'true'
              ? mockDecision
              : null
          }
        />
        <RunStatus apiBaseUrl={backendApiBaseUrl} />
        <div className="dashboard-grid">
          <MapArea
            vehicles={vehicleList}
            vehicleItems={Object.values(store.vehicles)}
            advisoriesByVehicle={store.advisories}
            onSignalIdsChange={setSignalIds}
            onNetworkStatusChange={setNetworkStatus}
            intersectionsById={store.intersections}
            useMockSignals={
              import.meta.env.VITE_USE_MOCK_SIGNALS === 'true' &&
              !store.hasLiveIntersectionData
            }
            onMockMessage={ingestMockMessage}
          />
          <NetworkActivity
            online={vehicleList.length}
            offline={0}
            alertCount={alertCount}
            onSimulateAlert={() => setSimulatedAlerts((count) => count + 1)}
            intersections={intersections}
          />
        </div>
        <SignalPanel
          signalIds={signalIds}
          intersectionsById={store.intersections}
          commandHistory={store.commandHistory}
          status={status}
          networkStatus={networkStatus}
          hasLiveCommandData={store.hasLiveCommandData}
          useMockCommands={
            import.meta.env.VITE_USE_MOCK_COMMANDS === 'true' &&
            !store.hasLiveCommandData
          }
          onMockMessage={ingestMockMessage}
        />
        <NetworkHealthPanel
          apiBaseUrl={backendApiBaseUrl}
          commandHistory={store.commandHistory}
          status={status}
          useMockHealth={import.meta.env.VITE_USE_MOCK_HEALTH === 'true'}
        />
          </main>
        </>
      )}
    </div>
  )
}

export default App
