import { readFileSync } from 'node:fs'
import { cleanup, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it } from 'vitest'
import { createInitialDashboardStore, dashboardStoreReducer } from '../store'
import VehiclePopup from './VehiclePopup'

afterEach(cleanup)

describe('VehiclePopup', () => {
  it('links an advisory replay to the correct vehicle through the dashboard reducer', () => {
    const path = import.meta.env.VITE_VYRO_TEST_ADVISORY
    const timestamp = '2026-12-17T08:47:05.328945Z'
    const events = path ? JSON.parse(readFileSync(path, 'utf8')) : [
      { topic: 'vyro/v1/vehicle/state', vehicle_id: '31', speed_mps: 0, latitude: 40.2,
        longitude: 44.49, heading_deg: 0, timestamp, schema_version: '0.2' },
      { topic: 'vyro/v1/vehicle/advisory', vehicle_id: '31', advisory_type: 'congestion',
        message: 'Slow traffic observed on approach 487117469#10', timestamp, schema_version: '0.2' },
    ]
    const [position, alert] = events
    expect(position.vehicle_id).toBe(alert.vehicle_id)
    expect(position.timestamp).toBe(alert.timestamp)
    const now = Date.parse(alert.timestamp)
    const state = events.reduce((store, value) => dashboardStoreReducer(store, {
      type: 'message', value, receivedAt: now,
    }), createInitialDashboardStore())
    expect(state.droppedMessages).toBe(0)
    const current = state.vehicles[position.vehicle_id].value
    render(<VehiclePopup vehicle={current} advisoryItem={state.advisories[current.vehicle_id]}
      now={now} />)
    expect(screen.getByText(alert.message)).toBeTruthy()
    expect(screen.getByText(current.vehicle_id)).toBeTruthy()
    expect(screen.queryByText('Advisory is stale')).toBeNull()
  })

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
