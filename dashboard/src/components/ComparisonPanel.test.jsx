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
          'policy,scenario,seed,waiting,timeLoss',
          'fixed,normal,100,6,22',
          'fixed,normal,101,8,24',
          'vyro,normal,100,7,23',
          'vyro,normal,101,9,25',
        ].join('\n'),
      }),
    )

    render(<ComparisonPanel />)

    expect(await screen.findByText('fixed waiting')).toBeTruthy()
    expect(screen.getByText('7.00 s')).toBeTruthy()
    expect(screen.getByText('8.00 s')).toBeTruthy()
    expect(screen.getByText('23.00 s')).toBeTruthy()
    expect(screen.getByText('24.00 s')).toBeTruthy()
  })
})
