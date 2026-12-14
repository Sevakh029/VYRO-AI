import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import ScenarioPage from './ScenarioPage'

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

describe('ScenarioPage', () => {
  it('loads current settings and starts the selected policy/scenario using the API contract', async () => {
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
    expect(screen.getByText('Scenario: normal · Seed: Not provided')).toBeTruthy()
    expect(screen.getByLabelText('Traffic scenario').value).toBe('normal')
    fireEvent.change(screen.getByLabelText('Traffic scenario'), {
      target: { value: 'heavy' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Start run' }))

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

  it('stops the selected run and links to the comparison page', async () => {
    const fetch = vi.fn()
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({
          scenario: { name: 'heavy', status: 'running', policy: 'fixed' },
        }),
      })
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({ name: 'heavy', status: 'stopped', policy: 'fixed' }),
      })
    vi.stubGlobal('fetch', fetch)
    render(<ScenarioPage apiBaseUrl="http://backend.test" />)

    expect(await screen.findByText('heavy · running')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Stop run' }))

    await waitFor(() => expect(screen.getByText('heavy · stopped')).toBeTruthy())
    expect(fetch).toHaveBeenLastCalledWith(
      'http://backend.test/scenario',
      expect.objectContaining({
        method: 'POST',
        body: JSON.stringify({ name: 'heavy', action: 'stop', policy: 'fixed' }),
      }),
    )
    expect(screen.getByRole('link', { name: 'Policy comparison' }).getAttribute('href'))
      .toBe('#/comparison')
  })

  it('shows loading and surfaces backend errors without claiming a run started', async () => {
    const fetch = vi.fn((_url, options) =>
      Promise.resolve(
        options?.method === 'POST'
          ? { ok: false, status: 500 }
          : { ok: false, status: 503 },
      ),
    )
    vi.stubGlobal('fetch', fetch)
    render(<ScenarioPage apiBaseUrl="http://backend.test" />)

    expect(screen.getByRole('status').textContent).toContain('Loading')
    expect(await screen.findByRole('alert')).toBeTruthy()
    fireEvent.change(screen.getByLabelText('Traffic scenario'), {
      target: { value: 'heavy' },
    })
    fireEvent.change(screen.getByLabelText('Policy'), {
      target: { value: 'fixed' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Start run' }))

    expect(await screen.findByText('Scenario start failed (500).')).toBeTruthy()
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
