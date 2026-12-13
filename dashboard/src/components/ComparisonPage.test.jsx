import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it } from 'vitest'
import ComparisonPage from './ComparisonPage'

afterEach(cleanup)

describe('ComparisonPage', () => {
  it('shows an empty state and imports source CSV values by policy', async () => {
    render(<ComparisonPage />)
    expect(screen.getByText(/No result CSVs loaded/)).toBeTruthy()
    const csv =
      'policy,scenario,seed,waiting_time_s,time_loss_s\n' +
      'Webster,normal,100,20,35\n' +
      'VYRO,normal,100,12,22\n'
    const file = new File([csv], 'results.csv', { type: 'text/csv' })
    Object.defineProperty(file, 'text', {
      value: async () => csv,
    })

    fireEvent.change(screen.getByLabelText('Select results/*.csv'), {
      target: { files: [file] },
    })

    expect(await screen.findByText(/2 rows from 1 source file/)).toBeTruthy()
    expect(screen.getByText('results.csv')).toBeTruthy()
    expect(screen.getByText('20.0 ± — s')).toBeTruthy()
    expect(screen.getByText('12.0 ± — s')).toBeTruthy()
    expect(screen.getByText(/freshness is not applicable/)).toBeTruthy()
    expect(screen.getByText('Scenario: normal · Seed: 100')).toBeTruthy()
  })

  it('reports CSV parsing errors rather than displaying invalid values', async () => {
    render(<ComparisonPage />)
    const file = new File(['policy,waiting_time_s\nWebster,20'], 'bad.csv')
    Object.defineProperty(file, 'text', {
      value: async () => 'policy,waiting_time_s\nWebster,20',
    })

    fireEvent.change(screen.getByLabelText('Select results/*.csv'), {
      target: { files: [file] },
    })

    await waitFor(() => {
      expect(screen.getByRole('alert').textContent).toContain(
        'header must include policy, waiting_time_s, and time_loss_s',
      )
    })
    expect(screen.queryByText('Webster')).toBeNull()
  })

  it('shows mean ± standard deviation separately for each policy and scenario', async () => {
    const csv =
      'policy,scenario,seed,waiting_time_s,time_loss_s\n' +
      'VYRO,normal,1,10,20\n' +
      'VYRO,normal,2,14,24\n' +
      'VYRO,heavy,1,30,40\n'
    const file = new File([csv], 'seeds.csv', { type: 'text/csv' })
    Object.defineProperty(file, 'text', { value: async () => csv })
    render(<ComparisonPage />)

    fireEvent.change(screen.getByLabelText('Select results/*.csv'), {
      target: { files: [file] },
    })

    expect(await screen.findByText('12.0 ± 2.8 s')).toBeTruthy()
    expect(screen.getByText('30.0 ± — s')).toBeTruthy()
    expect(screen.getByText('Policy and scenario summary')).toBeTruthy()
    expect(screen.getByText('heavy')).toBeTruthy()
    expect(screen.getByText('normal')).toBeTruthy()
  })

  it('does not present unseeded or duplicate rows as multi-seed statistics', async () => {
    const noSeedCsv = 'policy,scenario,waiting_time_s,time_loss_s\nVYRO,normal,10,20'
    const noSeedFile = new File([noSeedCsv], 'unseeded.csv', { type: 'text/csv' })
    Object.defineProperty(noSeedFile, 'text', { value: async () => noSeedCsv })
    render(<ComparisonPage />)
    fireEvent.change(screen.getByLabelText('Select results/*.csv'), {
      target: { files: [noSeedFile] },
    })
    expect(await screen.findByText(/without a seed are excluded/)).toBeTruthy()
    expect(screen.getByText(/No seeded CSV rows/)).toBeTruthy()

    cleanup()
    const duplicateCsv =
      'policy,scenario,seed,waiting_time_s,time_loss_s\n' +
      'VYRO,normal,1,10,20\n' +
      'VYRO,normal,1,11,21\n'
    const duplicateFile = new File([duplicateCsv], 'duplicate.csv')
    Object.defineProperty(duplicateFile, 'text', {
      value: async () => duplicateCsv,
    })
    render(<ComparisonPage />)
    fireEvent.change(screen.getByLabelText('Select results/*.csv'), {
      target: { files: [duplicateFile] },
    })
    expect(await screen.findByRole('alert')).toBeTruthy()
    expect(screen.getByRole('alert').textContent).toContain('Duplicate')
  })
})
