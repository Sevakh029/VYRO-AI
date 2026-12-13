import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import ScenarioPage from './ScenarioPage'

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

describe('ScenarioPage', () => {
  it('loads the current scenario and starts the selected scenario using the API contract', async () => {
    const fetch = vi.fn()
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({
          scenario: { name: 'normal', status: 'stopped', policy: 'vyro' },
        }),
      })
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({ name: 'heavy', status: 'running', policy: 'vyro' }),
      })
    vi.stubGlobal('fetch', fetch)
    render(<ScenarioPage apiBaseUrl="http://backend.test" />)

    expect(await screen.findByText('normal · stopped')).toBeTruthy()
    expect(screen.getByLabelText('Traffic scenario').value).toBe('normal')
    fireEvent.change(screen.getByLabelText('Traffic scenario'), {
      target: { value: 'heavy' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Start scenario' }))

    await waitFor(() => expect(screen.getByText('heavy · running')).toBeTruthy())
    expect(fetch).toHaveBeenLastCalledWith(
      'http://backend.test/scenario',
      expect.objectContaining({
        method: 'POST',
        body: JSON.stringify({
          name: 'heavy',
          action: 'start',
          policy: 'vyro',
        }),
      }),
    )
  })

  it('shows loading and surfaces backend errors without claiming a run started', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn()
        .mockResolvedValueOnce({ ok: false, status: 503 })
        .mockResolvedValueOnce({ ok: false, status: 500 }),
    )
    render(<ScenarioPage apiBaseUrl="http://backend.test" />)

    expect(screen.getByRole('status').textContent).toContain('Loading')
    expect(await screen.findByRole('alert')).toBeTruthy()
    fireEvent.change(screen.getByLabelText('Traffic scenario'), {
      target: { value: 'heavy' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Start scenario' }))

    expect((await screen.findByRole('alert')).textContent).toContain(
      'Scenario start failed (500).',
    )
    expect(screen.queryByText('heavy · running')).toBeNull()
  })

  it('marks the last good scenario status stale after a polling error', async () => {
    const fetch = vi.fn()
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({
          scenario: { name: 'normal', status: 'running', policy: 'fixed' },
        }),
      })
      .mockResolvedValueOnce({ ok: false, status: 503 })
    vi.stubGlobal('fetch', fetch)
    const { rerender } = render(<ScenarioPage apiBaseUrl="http://backend.test" />)

    expect(await screen.findByText('normal · running')).toBeTruthy()
    rerender(<ScenarioPage apiBaseUrl="http://other.test" />)

    expect(await screen.findByText('Status is stale')).toBeTruthy()
    expect(screen.getByText('normal · running')).toBeTruthy()
  })
})
