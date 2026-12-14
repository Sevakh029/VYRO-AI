import { cleanup, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it } from 'vitest'
import VehiclePopup from './VehiclePopup'

afterEach(cleanup)

describe('VehiclePopup', () => {
  const vehicle = { vehicle_id: 'vehicle-1', speed_mps: 5 }

  it('shows the latest advisory associated with the vehicle', () => {
    render(
      <VehiclePopup
        vehicle={vehicle}
        advisoryItem={{
          value: {
            advisory_type: 'risk',
            message: 'Keep a safe following distance.',
          },
          lastUpdated: 1000,
          stale: false,
        }}
        now={2000}
      />,
    )

    expect(screen.getByText('Latest advisory')).toBeTruthy()
    expect(screen.getByText('risk')).toBeTruthy()
    expect(screen.getByText('Keep a safe following distance.')).toBeTruthy()
    expect(screen.queryByText('Advisory is stale')).toBeNull()
  })

  it('shows empty and stale advisory states', () => {
    const { rerender } = render(<VehiclePopup vehicle={vehicle} now={2000} />)
    expect(screen.getByText('No advisory received.')).toBeTruthy()

    rerender(
      <VehiclePopup
        vehicle={vehicle}
        advisoryItem={{
          value: { advisory_type: 'risk', message: 'Old advisory.' },
          lastUpdated: 1000,
          stale: true,
        }}
        now={2000}
      />,
    )
    expect(screen.getByText('Old advisory.')).toBeTruthy()
    expect(screen.getByText('Advisory is stale')).toBeTruthy()
  })
})
