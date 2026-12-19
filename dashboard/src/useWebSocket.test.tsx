import { act, cleanup, renderHook } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { useWebSocket } from './useWebSocket'

class MockWebSocket {
  static instances: MockWebSocket[] = []

  onopen: ((event: Event) => void) | null = null
  onclose: ((event: CloseEvent) => void) | null = null
  onerror: ((event: Event) => void) | null = null
  onmessage: ((event: MessageEvent) => void) | null = null
  close = vi.fn(() => {
    this.onclose?.(new CloseEvent('close'))
  })

  constructor(_url: string) {
    MockWebSocket.instances.push(this)
  }
}

afterEach(() => {
  cleanup()
  vi.useRealTimers()
  vi.unstubAllGlobals()
  MockWebSocket.instances = []
})

describe('useWebSocket', () => {
  it('reconnects after close and marks retained metrics stale until fresh data arrives', () => {
    vi.useFakeTimers()
    vi.stubGlobal('WebSocket', MockWebSocket)
    const { result, unmount } = renderHook(() => useWebSocket('ws://backend.test/ws'))
    const firstSocket = MockWebSocket.instances[0]

    act(() => {
      firstSocket.onopen?.(new Event('open'))
      result.current.ingestMockMessage({
        topic: 'vyro/v1/metrics/snapshot',
        schema_version: '0.2',
        vehicle_count: 2,
        mean_speed_mps: 8,
        stopped_vehicle_count: 1,
        mean_waiting_time_s: 3,
        timestamp: new Date().toISOString(),
      })
    })
    expect(result.current.status).toBe('open')
    expect(result.current.store.metrics?.stale).toBe(false)

    act(() => firstSocket.onclose?.(new CloseEvent('close')))
    expect(result.current.status).toBe('reconnecting')
    expect(result.current.store.metrics?.stale).toBe(true)

    act(() => vi.advanceTimersByTime(1000))
    expect(MockWebSocket.instances).toHaveLength(2)
    act(() => MockWebSocket.instances[1].onopen?.(new Event('open')))
    expect(result.current.status).toBe('open')
    expect(result.current.store.metrics?.stale).toBe(true)

    act(() => {
      result.current.ingestMockMessage({
        topic: 'vyro/v1/metrics/snapshot',
        schema_version: '0.2',
        vehicle_count: 3,
        mean_speed_mps: 7,
        stopped_vehicle_count: 1,
        mean_waiting_time_s: 2,
        timestamp: new Date().toISOString(),
      })
    })
    expect(result.current.store.metrics?.stale).toBe(false)
    unmount()
  })
})


it('ignores queued callbacks from a retired connection after reconnect', () => {
  vi.useFakeTimers()
  vi.stubGlobal('WebSocket', MockWebSocket)
  const { result } = renderHook(() => useWebSocket('ws://backend.test/ws'))
  const retired = MockWebSocket.instances[0]
  act(() => retired.close())
  act(() => vi.advanceTimersByTime(1000))
  const current = MockWebSocket.instances[1]
  act(() => current.onopen?.(new Event('open')))
  const before = result.current.store
  act(() => {
    retired.onmessage?.(new MessageEvent('message', { data: 'invalid' }))
    retired.onclose?.(new CloseEvent('close'))
    retired.onopen?.(new Event('open'))
    vi.advanceTimersByTime(2000)
  })
  expect(result.current.status).toBe('open')
  expect(MockWebSocket.instances).toHaveLength(2)
  expect(result.current.store.droppedMessages).toBe(before.droppedMessages)
})
