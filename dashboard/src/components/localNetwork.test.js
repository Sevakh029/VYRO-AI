import { describe, expect, it } from 'vitest'
import { position, roadFeature, vehicleBearing } from './localNetwork'

describe('local SUMO view', () => {
  it('aligns GeoJSON with vehicle coordinates', () => {
    expect(position([44.49, 40.2])).toEqual([40.2, 44.49])
    expect(position([44, 91])).toBeNull()
  })
  it('rejects incomplete paths and invalid points', () => {
    const road = (coordinates) => roadFeature({ geometry: { type: 'LineString', coordinates } })
    expect(road([[44, 40], [45, 41]])).toBe(true)
    expect(road([[44, 40]])).toBe(false)
    expect(road([[44, 40], [NaN, 42]])).toBe(false)
  })
  it('wraps headings and leaves missing bearings unknown', () => {
    expect(vehicleBearing(-90)).toBe(270)
    expect(vehicleBearing(370)).toBe(10)
    expect(vehicleBearing(undefined)).toBeNull()
  })
})
