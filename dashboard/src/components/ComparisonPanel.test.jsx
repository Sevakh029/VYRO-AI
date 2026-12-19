import { readFileSync } from 'node:fs'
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
    expect(screen.getByText(/They do not establish an adaptive benefit/)).toBeTruthy()
    expect(screen.getByText('Seed 100 · waiting +1.000 s · time loss +1.000 s')).toBeTruthy()
    expect(screen.getByText('Scenario: normal | Seeds: 100, 101')).toBeTruthy()
    expect(screen.getByText('Scope reflects CSV rows; final result completeness is not verified.')).toBeTruthy()
    expect(screen.getAllByText('± 1.00 s')).toHaveLength(4)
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

it('does not pool unmatched policy seeds', async () => {
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue({
    ok: true,
    text: async () => 'policy,scenario,seed,waiting,timeLoss,duration,arrived\nfixed,normal,100,1,2,3,4',
  }))
  render(<ComparisonPanel />)
  expect(await screen.findByText(/Both policies must have matching/)).toBeTruthy()
  expect(screen.queryByText('fixed waiting')).toBeNull()
})

it('renders each row and the independently supplied aggregate at display precision', async () => {
  const dir = import.meta.env.VITE_VYRO_TEST_RESULTS
  // In a release rehearsal point this at a verified results/mvp archive.
  // CI can run the same assertions on a deterministic paired fixture.
  const policies = ['fixed', 'vyro']
  const matrix = dir ? readFileSync(dir + '/matrix.csv', 'utf8').trim() : [
    'scenario,policy,seed,waiting,timeLoss,duration,arrived',
    ...policies.flatMap((policy, i) => Array.from({ length: 10 }, (_, n) =>
      ['normal', policy, 100 + n, 10 + i + n % 2, 20 + i + n % 2, 70, 450].join(','))),
  ].join('\n')
  const aggregates = dir
    ? readFileSync(dir + '/aggregate.csv', 'utf8').trim().split(/\r?\n/).slice(1)
    : ['normal,fixed,10.5,0.5,20.5,0.5', 'normal,vyro,11.5,0.5,21.5,0.5']
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: true, text: async () => matrix }))
  const { container } = render(<ComparisonPanel />)
  expect(await screen.findByText(/Ten paired seeds/)).toBeTruthy()
  expect([...container.querySelectorAll('tbody tr')].map((row) =>
    [...row.cells].map((cell) => cell.textContent).join(',')))
    .toEqual(matrix.split(/\r?\n/).slice(1))
  expect(aggregates.length).toBe(2)
  if (dir) {
    expect(screen.getByText(/higher waiting on seeds 106, 108 and higher time loss on seeds 106, 108/)).toBeTruthy()
  }
  for (const line of aggregates) {
    const [, policy, waiting, waitingSd, loss, lossSd] = line.split(',')
    for (const [metric, mean, deviation] of [
      ['waiting', waiting, waitingSd], ['time loss', loss, lossSd],
    ]) {
      const row = screen.getByText(policy + ' ' + metric).parentElement
      expect(row.querySelector('strong').textContent).toBe(Number(mean).toFixed(2) + ' s')
      expect(row.querySelector('small').textContent).toBe('\u00b1 ' + Number(deviation).toFixed(2) + ' s')
    }
  }
})
