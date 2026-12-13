import { cleanup, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it } from 'vitest'
import CongestionAlerts from './CongestionAlerts'
import { mockCongestionAlerts } from '../mockAlerts'

afterEach(cleanup)

describe('CongestionAlerts', () => {
  it('handles loading and empty alert feeds', () => {
    const { rerender } = render(<CongestionAlerts status="connecting" />)
    expect(screen.getByRole('status').textContent).toContain('Loading')

    rerender(<CongestionAlerts status="open" />)
    expect(screen.getByText('No active congestion alerts.')).toBeTruthy()
  })

  it('shows the opt-in fixture with an explicit demo label', () => {
    render(
      <CongestionAlerts
        alerts={mockCongestionAlerts}
        status="open"
        useMockAlerts
      />,
    )

    expect(screen.getByText('DEMO DATA · TODO(D08.08)')).toBeTruthy()
    expect(screen.getByText(mockCongestionAlerts[0].message)).toBeTruthy()
    expect(screen.getByText('1 congestion alert')).toBeTruthy()
  })

  it('surfaces disconnect errors and marks retained alerts stale', () => {
    render(
      <CongestionAlerts
        alerts={[{ id: 'alert-1', message: 'Queue warning', stale: true }]}
        status="closed"
      />,
    )

    expect(screen.getByText(/Alert feed disconnected/)).toBeTruthy()
    expect(screen.getByText('Alert data is stale')).toBeTruthy()
    expect(screen.getByText('Queue warning')).toBeTruthy()
  })
})
