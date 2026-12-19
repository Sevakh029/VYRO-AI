import { useEffect, useRef, useState } from 'react'
import { readScenario } from '../scenarioApi'

export default function DemoControls({ metrics }) {
  const [policy, setPolicy] = useState(null)
  const [current, setCurrent] = useState(null)
  const [pending, setPending] = useState(false)
  const [error, setError] = useState('')
  const sequence = useRef(0)

  useEffect(() => {
    if (pending) return
    let active = true
    const refresh = async () => {
      const id = ++sequence.current
      try {
        const response = await fetch('/api/state')
        if (!response.ok) throw new Error('Controller status unavailable')
        const next = readScenario(await response.json())
        if (active && id === sequence.current) setCurrent(next)
      } catch {
        if (active && id === sequence.current) setCurrent(null)
      }
    }
    refresh()
    const timer = window.setInterval(refresh, 3000)
    return () => { active = false; window.clearInterval(timer) }
  }, [pending])

  async function change(action) {
    sequence.current++
    setPending(true)
    setError('')
    try {
      const response = await fetch('/api/scenario', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          name: 'normal', action, policy: policy ?? current?.policy ?? 'fixed',
        }),
      })
      if (!response.ok) throw new Error('Controller request failed (' + response.status + ')')
      setCurrent(readScenario({ scenario: await response.json() }))
      setPolicy(null)
    } catch (cause) {
      setError(cause.message)
    } finally {
      setPending(false)
    }
  }

  return (
    <section className="card demo-controls" aria-label="Demo controls">
      <label>
        Policy
        <select disabled={pending} value={policy ?? current?.policy ?? 'fixed'}
          onChange={(event) => setPolicy(event.target.value)}>
          <option value="fixed">Fixed time</option>
          <option value="vyro">VYRO</option>
        </select>
      </label>
      <label>
        Demand scenario
        <select value="normal" disabled title="Only normal demand is approved for this demo">
          <option value="normal">Normal</option>
        </select>
      </label>
      <span>Scenario {metrics?.scenario_label ?? '-'} · Seed {metrics?.seed ?? '-'}</span>
      <button disabled={pending || metrics?.scenario_label !== 'normal' || !current}
        type="button" onClick={() => change('start')}>Start controller</button>
      <button disabled={pending} type="button" onClick={() => change('stop')}>Stop controller</button>
      <button disabled={pending} type="button" onClick={() => change('reset')}>Reset backend</button>
      <span role="status">{current ? [current.policy, current.status].join(' · ') : 'Status unavailable'}</span>
      <a href="#comparison">Policy comparison</a>
      <small>Controls affect backend decisions. SUMO keeps running until the bridge stops.</small>
      {error && <span role="alert">{error}</span>}
    </section>
  )
}
