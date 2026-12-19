import { cleanup, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import NetworkHealthPanel from './NetworkHealthPanel'

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

const commandHistory = [
  {
    value: { topic: 'vyro/v1/controller/command', command_id: 'c1' },
    source: 'live',
  },
  {
    value: { topic: 'vyro/v1/controller/command', command_id: 'c2' },
    source: 'live',
  },
  {
    value: { topic: 'vyro/v1/controller/ack', command_id: 'c1', applied: true },
    source: 'live',
  },
]

describe('NetworkHealthPanel', () => {
  it('shows backend latency, observed acknowledgement rate, and missing fallback count', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({
        ok: true,
        json: async () => ({ count: 4, mean_ms: 75, buckets: {} }),
      }),
    )
    render(
      <NetworkHealthPanel
        apiBaseUrl="http://backend.test"
        commandHistory={commandHistory}
        status="open"
      />,
    )

    expect(await screen.findByText('75.0 ms')).toBeTruthy()
    expect(screen.getByText('50.0%')).toBeTruthy()
    expect(screen.getByText('Awaiting bridge fallback counter')).toBeTruthy()
    expect(screen.getByText('4 backend samples')).toBeTruthy()
  })

  it('handles empty/error responses and labels the opt-in demo fixture', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({ ok: true, json: async () => ({ count: 0, mean_ms: 0 }) }),
    )
    render(
      <NetworkHealthPanel
        apiBaseUrl="http://backend.test"
        status="open"
        useMockHealth
      />,
    )

    expect(await screen.findByText('84.0 ms')).toBeTruthy()
    expect(screen.getByText('87.5%')).toBeTruthy()
    expect(screen.getByText('DEMO DATA · TODO(D07.07)')).toBeTruthy()
    expect(screen.getAllByText('Demo fixture')).toHaveLength(3)
  })

  it('does not count fixture command traffic as live acknowledgement data', () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({
        ok: true,
        json: async () => ({ count: 0, mean_ms: 0 }),
      }),
    )
    render(
      <NetworkHealthPanel
        apiBaseUrl="http://backend.test"
        commandHistory={[
          {
            value: { topic: 'vyro/v1/controller/command', command_id: 'demo-1' },
            source: 'mock',
          },
          {
            value: { topic: 'vyro/v1/controller/ack', command_id: 'demo-1' },
            source: 'mock',
          },
        ]}
        status="open"
      />,
    )

    const acknowledgementLabel = screen.getByText('Awaiting command/ack messages')
    expect(acknowledgementLabel.previousElementSibling.textContent).toBe('—')
  })

  it('surfaces endpoint failures and marks previous live measurements stale', async () => {
    const fetch = vi.fn()
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({ count: 2, mean_ms: 50 }),
      })
      .mockResolvedValueOnce({ ok: false, status: 503 })
    vi.stubGlobal('fetch', fetch)
    const { rerender } = render(
      <NetworkHealthPanel
        apiBaseUrl="http://backend.test"
        commandHistory={commandHistory}
        status="open"
      />,
    )
    expect(await screen.findByText('50.0 ms')).toBeTruthy()

    rerender(
      <NetworkHealthPanel
        apiBaseUrl="http://other.test"
        commandHistory={commandHistory}
        status="reconnecting"
      />,
    )
    expect(await screen.findByRole('alert')).toBeTruthy()
    expect(screen.getByText('Health data may be stale')).toBeTruthy()
  })
})

it('ignores lifecycle timeouts in the ACK rate and uses bridge reversions', async () => {
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue({
    ok: true, json: async () => ({ count: 1, mean_ms: 12 }),
  }))
  render(<NetworkHealthPanel apiBaseUrl="/api" status="open" bridgeFallbackCount={3}
    commandHistory={[...commandHistory, {
      source: 'live', value: { topic: 'vyro/v1/controller/ack', command_id: 'c2', status: 'timeout' },
    }]} />)
  expect(await screen.findByText('12.0 ms')).toBeTruthy()
  expect(screen.getByText('50.0%')).toBeTruthy()
  expect(screen.getByText('3')).toBeTruthy()
})
