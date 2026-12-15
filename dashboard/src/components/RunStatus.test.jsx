import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import RunStatus from './RunStatus'

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

describe('RunStatus', () => {
  it('loads status and resets the current backend scenario', async () => {
    const fetch = vi.fn()
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({
          scenario: { name: 'heavy', status: 'running', policy: 'vyro' },
        }),
      })
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({ name: 'heavy', status: 'stopped', policy: 'vyro' }),
      })
    vi.stubGlobal('fetch', fetch)
    render(<RunStatus apiBaseUrl="http://backend.test" />)

    expect(await screen.findByText('heavy · running')).toBeTruthy()
    expect(screen.getByText('Scenario: heavy · Seed: Not provided')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Reset run' }))

    await waitFor(() => expect(screen.getByText('heavy · stopped')).toBeTruthy())
    expect(fetch).toHaveBeenLastCalledWith(
      'http://backend.test/scenario',
      expect.objectContaining({
        method: 'POST',
        body: JSON.stringify({ name: 'heavy', action: 'reset' }),
      }),
    )
  })

  it('surfaces unavailable and malformed status responses', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn()
        .mockResolvedValueOnce({ ok: false, status: 503 })
        .mockResolvedValueOnce({ ok: true, json: async () => ({}) }),
    )
    const { rerender } = render(<RunStatus apiBaseUrl="http://backend.test" />)
    expect(await screen.findByRole('alert')).toBeTruthy()

    rerender(<RunStatus apiBaseUrl="http://other.test" />)
    expect(
      await screen.findByText(/does not include a valid scenario status/),
    ).toBeTruthy()
  })

  it('marks the last good status stale after a polling error', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn()
        .mockResolvedValueOnce({
          ok: true,
          json: async () => ({ scenario: { name: 'normal', status: 'running' } }),
        })
        .mockResolvedValueOnce({ ok: false, status: 503 }),
    )
    const { rerender } = render(<RunStatus apiBaseUrl="http://backend.test" />)
    await screen.findByText('normal · running')

    rerender(<RunStatus apiBaseUrl="http://other.test" />)

    expect(await screen.findByText('Status is stale')).toBeTruthy()
    expect(screen.getByText('normal · running')).toBeTruthy()
  })

  it('reports reset failures without claiming success', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn()
        .mockResolvedValueOnce({
          ok: true,
          json: async () => ({ scenario: { name: 'normal', status: 'running' } }),
        })
        .mockResolvedValueOnce({ ok: false, status: 500 }),
    )
    render(<RunStatus apiBaseUrl="http://backend.test" />)

    await screen.findByText('normal · running')
    fireEvent.click(screen.getByRole('button', { name: 'Reset run' }))

    expect((await screen.findByRole('alert')).textContent).toContain(
      'Scenario reset failed (500).',
    )
    expect(screen.getByText('normal · running')).toBeTruthy()
  })
})
