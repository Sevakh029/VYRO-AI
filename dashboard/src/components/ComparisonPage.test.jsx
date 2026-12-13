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
    expect(screen.getByText('20.0 s')).toBeTruthy()
    expect(screen.getByText('12.0 s')).toBeTruthy()
    expect(screen.getByText(/freshness is not applicable/)).toBeTruthy()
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
})
