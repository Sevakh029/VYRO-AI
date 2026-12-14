import { cleanup, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import ComparisonPanel from './ComparisonPanel'

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

describe('ComparisonPanel', () => {
  it('shows mean waiting and time loss across the selected seeds', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({
        ok: true,
        text: async () => [
          'policy,scenario,seed,waiting,timeLoss,duration,arrived',
          'fixed,normal,100,6,22,50,450',
          'fixed,normal,101,8,24,52,450',
          'vyro,normal,100,7,23,51,450',
          'vyro,normal,101,9,25,53,450',
        ].join('\n'),
      }),
    )

    render(<ComparisonPanel />)

    expect(await screen.findByText('fixed waiting')).toBeTruthy()
    expect(screen.getByText('Scenario: normal | Seeds: 100, 101')).toBeTruthy()
    expect(screen.getByText('Scope reflects CSV rows; final result completeness is not verified.')).toBeTruthy()
    expect(screen.getByText('7.00 s')).toBeTruthy()
    expect(screen.getByText('8.00 s')).toBeTruthy()
    expect(screen.getByText('23.00 s')).toBeTruthy()
    expect(screen.getByText('24.00 s')).toBeTruthy()
  })

  it('rejects blank metric values instead of displaying them as zero', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({
        ok: true,
        text: async () => [
          'policy,scenario,seed,waiting,timeLoss,duration,arrived',
          'fixed,normal,100,,22,50,450',
        ].join('\n'),
      }),
    )

    render(<ComparisonPanel />)

    expect(
      await screen.findByText('Invalid comparison CSV row 2: waiting must be a non-negative number'),
    ).toBeTruthy()
    expect(screen.queryByText('fixed waiting')).toBeNull()
  })
})
