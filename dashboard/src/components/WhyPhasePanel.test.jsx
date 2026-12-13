import { cleanup, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it } from 'vitest'
import WhyPhasePanel from './WhyPhasePanel'

afterEach(cleanup)

const decision = {
  chosenPhase: 2,
  reason: 'Highest queue pressure',
  pressures: [
    { phase: 1, pressure: 4 },
    { phase: 2, pressure: 8 },
  ],
}

describe('WhyPhasePanel', () => {
  it('renders chosen phase, reason, and pressure values', () => {
    render(<WhyPhasePanel decision={decision} />)

    expect(screen.getByText('Chosen phase')).toBeTruthy()
    expect(screen.getByText('2')).toBeTruthy()
    expect(screen.getByText('Highest queue pressure')).toBeTruthy()
    expect(screen.getByLabelText('Pressure per phase').textContent).toContain('8.00')
  })

  it('shows loading, error, and missing-feed states', () => {
    const { rerender } = render(<WhyPhasePanel loading />)
    expect(screen.getByRole('status').textContent).toContain('Loading')

    rerender(<WhyPhasePanel error="connection failed" />)
    expect(screen.getByRole('alert').textContent).toContain('connection failed')

    rerender(<WhyPhasePanel />)
    expect(screen.getByText(/TODO\(D02\.07\)/)).toBeTruthy()
  })

  it('labels mock and stale decisions', () => {
    render(
      <WhyPhasePanel decision={{ ...decision, source: 'mock' }} stale />,
    )

    expect(screen.getByText(/DEMO DATA/)).toBeTruthy()
    expect(screen.getByText('Stale decision')).toBeTruthy()
  })

  it('handles zero pressure without invalid widths', () => {
    const { container } = render(
      <WhyPhasePanel
        decision={{ ...decision, pressures: [{ phase: 1, pressure: 0 }] }}
      />,
    )

    const fill = container.querySelector('.pressure-fill')
    expect(fill.style.width).toBe('0%')
  })
})
