import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import { dashboardStoreReducer, createInitialDashboardStore } from '../store'
import { parseTopicMessage } from '../types'
import { CommandAckPanel } from './CommandAckPanel'
import KpiTrendChart from './KpiTrendChart'
import { stoppedBySpeed } from '../kpiMetrics'

afterEach(cleanup)

const base = { schema_version: '0.2', signal_id: '3835488429', command_id: 'test-1' }
const command = { ...base, topic: 'vyro/v1/controller/command', phase: 0, hold_s: 14,
  reason: 'hold_current_phase', ts_utc: '2026-12-22T09:28:45.137621Z' }
const pending = { ...base, topic: 'vyro/v1/controller/ack', status: 'pending',
  ts_utc: '2026-12-22T09:28:45.138751+00:00' }
const raw = { ...command, topic: pending.topic, applied: true, reason: 'phase applied' }
const complete = { ...pending, status: 'applied', reason: 'phase applied', ack: raw,
  ts_utc: '2026-12-22T09:28:45.466830+00:00' }

it.each([[pending, raw, complete], [complete, pending, raw], [raw, pending, complete]])(
  'preserves the applied outcome across UTC formats and delivery orders', (...events) => {
    const store = [command, ...events].reduce((s, value) =>
      dashboardStoreReducer(s, { type: 'message', value, receivedAt: Date.parse(value.ts_utc) }),
    createInitialDashboardStore())
    expect(store.droppedMessages).toBe(0)
    expect(store.commandHistory).toHaveLength(2)
    render(<CommandAckPanel history={store.commandHistory} useMockCommands={false} onMockMessage={vi.fn()}/>)
    expect(screen.getByText('applied')).toBeTruthy()
    expect(screen.getByText('phase applied')).toBeTruthy()
  })

it('rejects invalid times, non-UTC offsets and impossible fleet totals', () => {
  for (const ts_utc of ['2026-12-22T09:28:45', '2026-12-22T09:28:45+04:00', 'badZ']) {
    expect(parseTopicMessage({ ...pending, ts_utc })).toBeNull()
  }
  const stats = { topic: 'vyro/v1/metrics/snapshot', schema_version: '0.2', vehicle_count: 1,
    stopped_vehicle_count: 2, mean_speed_mps: 2, mean_waiting_time_s: 1 }
  expect(parseTopicMessage(stats)).toBeNull()
  expect(parseTopicMessage({ ...stats, stopped_vehicle_count: 1 })).toBeTruthy()
  expect([0, .099, .1, .101].map(stoppedBySpeed)).toEqual([true, true, true, false])
})

it('breaks traces across lost telemetry and provides keyboard sample inspection', () => {
  const samples = [0, 1000, 8000].map((lastUpdated, i) =>
    ({ lastUpdated, value: { stopped_vehicle_count: i, mean_speed_mps: 10 + i } }))
  const { container } = render(<KpiTrendChart samples={samples}/>)
  expect(container.querySelectorAll('polyline')).toHaveLength(4)
  const slider = screen.getByRole('slider', { name: /Speed/ })
  fireEvent.keyDown(slider, { key: 'Home' })
  expect(slider.getAttribute('aria-valuetext')).toContain('36.0')
  fireEvent.keyDown(slider, { key: 'ArrowRight' })
  expect(slider.getAttribute('aria-valuetext')).toContain('39.6')
})

it('matches each fleet snapshot to its own position batch and expires it on loss', () => {
  let s = createInitialDashboardStore()
  const ingest = (value, receivedAt) => {
    s = dashboardStoreReducer(s, { type: 'message', receivedAt,
      value: { schema_version: '0.2', timestamp: new Date(receivedAt).toISOString(), ...value } })
  }
  const vehicle = { topic: 'vyro/v1/vehicle/state', vehicle_id: '12', latitude: 40.203,
    longitude: 44.49, heading_deg: 0, speed_mps: 1 }
  const stats = { topic: 'vyro/v1/metrics/snapshot', vehicle_count: 1,
    stopped_vehicle_count: 0, mean_speed_mps: 1, mean_waiting_time_s: 0 }
  ingest(vehicle, 10)
  ingest(stats, 20)
  ingest({ ...vehicle, vehicle_id: '24' }, 1000)
  expect(s.vehicleFrame.map(item => item.value.vehicle_id)).toEqual(['12'])
  ingest(stats, 1010)
  expect(s.vehicleFrame.map(item => item.value.vehicle_id)).toEqual(['24'])
  s = dashboardStoreReducer(s, { type: 'reconnecting' })
  expect(s.vehicleFrame[0].stale).toBe(true)
  s = dashboardStoreReducer(s, { type: 'prune', now: 18000 })
  expect(s.vehicleFrame).toEqual([])
  ingest({ ...stats, vehicle_count: 0 }, 18001)
  expect(s.vehicleFrame).toEqual([])
})
