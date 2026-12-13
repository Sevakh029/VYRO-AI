import { cleanup, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it } from 'vitest'
import KpiPanel from './KpiPanel'

afterEach(cleanup)

const snapshot = {
  value: {
    vehicle_count: 21,
    mean_speed_mps: 8,
    stopped_vehicle_count: 3,
  },
  lastUpdated: Date.now(),
  stale: false,
  source: 'live',
}

describe('KpiPanel', () => {
  it('shows loading, empty, and disconnected states', () => {
    const { rerender } = render(<KpiPanel status="connecting" />)
    expect(screen.getByText('Loading metrics…')).toBeTruthy()

    rerender(<KpiPanel status="open" />)
    expect(screen.getByText('No metrics snapshot received yet.')).toBeTruthy()

    rerender(<KpiPanel status="closed" />)
    expect(screen.getByRole('alert').textContent).toContain('disconnected')
  })

  it('renders snapshot metrics, units, trend lines, and missing waiting-time data', () => {
    const history = [
      snapshot,
      {
        ...snapshot,
        value: { ...snapshot.value, vehicle_count: 25 },
      },
    ]
    render(<KpiPanel snapshot={history[1]} history={history} status="open" />)

    expect(screen.getByText('25')).toBeTruthy()
    expect(screen.getByText('28.8 km/h')).toBeTruthy()
    expect(screen.getByText('3')).toBeTruthy()
    expect(screen.getByText('—')).toBeTruthy()
    expect(screen.getByText(/TODO\(D01\.11\)/)).toBeTruthy()
    expect(screen.getByRole('img', { name: 'Vehicles trend across 2 snapshots' })).toBeTruthy()
  })

  it('shows a stale-data badge for old or disconnected snapshots', () => {
    const { rerender } = render(<KpiPanel snapshot={snapshot} status="open" />)
    expect(screen.queryByText('Metrics are stale')).toBeNull()

    rerender(
      <KpiPanel
        snapshot={{ ...snapshot, stale: true }}
        status="reconnecting"
      />,
    )
    expect(screen.getByText('Metrics are stale')).toBeTruthy()
  })
})
