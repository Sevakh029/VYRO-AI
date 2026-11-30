import { describe, expect, it } from 'vitest'
import { getRoadSpeedObservation, getRoadSpeedStyle } from './roadSpeed'

describe('road-edge speed styles', () => {
  it('distinguishes missing observations from congestion', () => {
    expect(getRoadSpeedObservation({ properties: { edge_id: 'edge-1' } })).toBeNull()
    expect(getRoadSpeedStyle({ properties: { edge_id: 'edge-1' } }).color).toBe('#9299a3')
  })

  it('uses mean speed to classify congested and free roads', () => {
    expect(getRoadSpeedStyle({ properties: { mean_speed_mps: 2 } }).color).toBe('#e5534b')
    expect(getRoadSpeedStyle({ properties: { mean_speed_mps: 5 } }).color).toBe('#f0b429')
    expect(getRoadSpeedStyle({ properties: { mean_speed_mps: 12 } }).color).toBe('#3ecfb8')
  })
})
