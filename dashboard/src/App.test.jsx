import { cleanup, render, screen } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import App from './App'
import { createInitialDashboardStore, dashboardStoreReducer } from './store'
import { useWebSocket } from './useWebSocket'

vi.mock('./useWebSocket', () => ({ useWebSocket: vi.fn() }))
vi.mock('./components/MapArea', () => ({
  default: ({ advisories }) => <p>{advisories['probe-7']?.value.message}</p>,
}))

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

// Captured from the authenticated MQTT -> backend -> WebSocket test, with fresh timestamps.
const [advisory, metrics] = [
  {
    "vehicle_id": "probe-7",
    "advisory_type": "congestion",
    "message": "Slow traffic ahead",
    "schema_version": "0.2",
    "topic": "vyro/v1/vehicle/advisory"
  },
  {
    "vehicle_count": 2,
    "mean_speed_mps": 1.2,
    "stopped_vehicle_count": 1,
    "mean_waiting_time_s": 3.25,
    "fallback_count": 1,
    "seed": 102,
    "scenario_label": "normal",
    "congested_approaches": [
      "north"
    ],
    "observed_approaches": [
      "north"
    ],
    "schema_version": "0.2",
    "topic": "vyro/v1/metrics/snapshot"
  }
]

it('shows bridge evidence and keeps the latest advisory when events arrive out of order', async () => {
  const now = Date.now()
  let store = createInitialDashboardStore()
  const receive = (payload, at) => {
    store = dashboardStoreReducer(store, {
      type: 'message', receivedAt: now, value: { ...payload, timestamp: new Date(at).toISOString() },
    })
  }
  receive(advisory, now)
  receive({ ...advisory, message: 'Obsolete' }, now - 2000)
  receive(metrics, now)
  vi.stubGlobal('fetch', vi.fn(async (url) => ({
    ok: true,
    json: async () => url === '/api/state'
      ? { scenario: { name: 'normal', policy: 'vyro', status: 'running' } }
      : { count: 1, mean_ms: 12, buckets: {} },
    text: async () => '',
  })))
  useWebSocket.mockReturnValue({ status: 'open', store })
  const { rerender } = render(<App />)
  expect(await screen.findByText(/vyro .* running/)).toBeTruthy()
  expect(screen.getByText('Live')).toBeTruthy()
  const run = screen.getByLabelText('Current simulation')
  expect(run.closest('header')).toBeTruthy()
  expect(run.textContent).toBe('normal Seed 102')
  expect(screen.getByRole('combobox', { name: 'Demand scenario' }).value).toBe('normal')
  expect(screen.getByText('Slow traffic ahead')).toBeTruthy()
  expect(screen.getByText(/Last advisory for vehicle probe-7/)).toBeTruthy()
  expect(screen.getByText('Congestion on approach north')).toBeTruthy()
  expect(screen.getByText(/Scenario normal .* Seed 102/)).toBeTruthy()
  expect(screen.getByText('Signal reversions reported by bridge')).toBeTruthy()
  expect(screen.getByRole('button', { name: 'Start controller' }).disabled).toBe(false)
  expect(screen.getByRole('link', { name: 'Policy comparison' }).hash).toBe('#comparison')
  useWebSocket.mockReturnValue({
    status: 'open', store: { ...store, metrics: { ...store.metrics, stale: true } },
  })
  rerender(<App />)
  expect(screen.getByText('Telemetry stale')).toBeTruthy()
  expect(screen.queryByText('Live')).toBeNull()
  expect(screen.queryByLabelText('Current simulation')).toBeNull()
  expect(screen.getByRole('button', { name: 'Start controller' }).disabled).toBe(true)
  useWebSocket.mockReturnValue({ status: 'reconnecting', store })
  rerender(<App />)
  expect(screen.getByText('Alert data is stale')).toBeTruthy()
  expect(screen.queryByLabelText('Current simulation')).toBeNull()
  expect(screen.getByRole('button', { name: 'Start controller' }).disabled).toBe(true)
  expect(screen.queryByText('Signal reversions reported by bridge')).toBeNull()
})

it('keeps navigation usable without a feed', async () => {
  useWebSocket.mockReturnValue({ status: 'closed', store: createInitialDashboardStore() })
  vi.stubGlobal('fetch', vi.fn(async () => ({ ok: false, status: 503 })))
  vi.stubGlobal('scrollTo', vi.fn())
  render(<App />)
  expect(screen.getByRole('link', { name: 'Operations' }).getAttribute('href')).toBe('#operations')
  expect(screen.getByText('Disconnected')).toBeTruthy()
  for (const link of screen.getByRole('navigation').querySelectorAll('a')) {
    expect(document.querySelector(link.hash)).toBeTruthy()
  }
  expect(screen.getByRole('link', { name: 'Junction' }).hash).toBe('#signals')
  expect(screen.getByRole('link', { name: 'Analysis' }).hash).toBe('#comparison')
})
