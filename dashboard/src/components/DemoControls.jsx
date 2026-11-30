import { useState } from 'react'

export default function DemoControls() {
  const [policy, setPolicy] = useState('fixed')
  const [scenario, setScenario] = useState('normal')
  const [seed, setSeed] = useState('100')
  const [status, setStatus] = useState('stopped')
  const [error, setError] = useState('')

  async function change(action) {
    setError('')
    try {
      const response = await fetch('/api/scenario', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          name: `${scenario}_seed${seed}`,
          action,
          policy,
        }),
      })
      if (!response.ok) throw new Error(`HTTP ${response.status}`)
      const data = await response.json()
      setStatus(data.status ?? 'stopped')
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Scenario request failed')
    }
  }

  return (
    <section className="card demo-controls" aria-label="Demo controls">
      <label>
        Policy
        <select value={policy} onChange={(event) => setPolicy(event.target.value)}>
          <option value="fixed">Fixed time</option>
          <option value="vyro">VYRO</option>
        </select>
      </label>
      <label>
        Scenario
        <select value={scenario} onChange={(event) => setScenario(event.target.value)}>
          <option value="normal">Normal</option>
          <option value="heavy">Heavy</option>
        </select>
      </label>
      <label>
        Seed
        <input
          value={seed}
          inputMode="numeric"
          onChange={(event) => setSeed(event.target.value)}
        />
      </label>
      <button type="button" onClick={() => change('start')}>Start</button>
      <button type="button" onClick={() => change('stop')}>Stop</button>
      <button type="button" onClick={() => change('reset')}>Reset</button>
      <span className="demo-status">{status}</span>
      {error && <span className="demo-error">{error}</span>}
    </section>
  )
}
