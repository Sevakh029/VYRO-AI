import { cleanup, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it } from 'vitest'
import SignalPanel from './SignalPanel'

afterEach(cleanup)

describe('SignalPanel', () => {
  it('lists every configured signal with phase, duration, command, and ack', () => {
    render(
      <SignalPanel
        signalIds={['signal-a', 'signal-b']}
        networkStatus="ready"
        status="open"
        intersectionsById={{
          'signal-a': {
            value: {
              signal_id: 'signal-a',
              phase: 2,
              time_in_phase_s: 12,
            },
            stale: false,
            source: 'live',
          },
        }}
        commandHistory={[
          {
            value: {
              topic: 'vyro/v1/controller/command',
              signal_id: 'signal-a',
              phase: 2,
              reason: 'queue_pressure',
            },
            source: 'live',
          },
          {
            value: {
              topic: 'vyro/v1/controller/ack',
              signal_id: 'signal-a',
              phase: 2,
              applied: true,
              reason: 'applied',
            },
            source: 'live',
          },
        ]}
      />,
    )

    expect(screen.getAllByRole('row')).toHaveLength(3)
    expect(screen.getByText('Phase 2')).toBeTruthy()
    expect(screen.getByText('12 s')).toBeTruthy()
    expect(screen.getByText('Phase 2 · queue_pressure')).toBeTruthy()
    expect(screen.getByText('Applied · applied')).toBeTruthy()
    expect(screen.getByText('signal-b').textContent).toBe('signal-b')
  })

  it('renders loading, empty, network error, and stale-data states', () => {
    const { rerender } = render(<SignalPanel networkStatus="loading" />)
    expect(screen.getByRole('status').textContent).toContain('Loading')

    rerender(<SignalPanel networkStatus="ready" signalIds={[]} />)
    expect(screen.getByText(/No configured signals/)).toBeTruthy()

    rerender(<SignalPanel networkStatus="error" signalIds={[]} />)
    expect(screen.getByRole('alert').textContent).toContain('network map failed')

    rerender(
      <SignalPanel
        networkStatus="ready"
        signalIds={['signal-a']}
        status="reconnecting"
        intersectionsById={{
          'signal-a': {
            value: { signal_id: 'signal-a', phase: 1 },
            stale: true,
            source: 'live',
          },
        }}
      />,
    )
    expect(screen.getByText('Stale')).toBeTruthy()
    expect(screen.getByText(/displayed signal data may be stale/)).toBeTruthy()
  })
})
