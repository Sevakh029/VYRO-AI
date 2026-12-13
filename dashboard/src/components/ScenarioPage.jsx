import { useEffect, useRef, useState } from 'react'
import { readScenario } from '../scenarioApi'

const SCENARIOS = ['normal', 'heavy']

function ScenarioPage({ apiBaseUrl }) {
  const [state, setState] = useState({
    scenario: null,
    loading: true,
    pending: false,
    error: null,
    stale: false,
  })
  const [selectedScenario, setSelectedScenario] = useState('')
  const selectionTouched = useRef(false)

  useEffect(() => {
    let active = true
    let requestPending = false
    const loadStatus = async () => {
      if (requestPending) return
      requestPending = true
      try {
        const response = await fetch(`${apiBaseUrl}/state`)
        if (!response.ok) {
          throw new Error(`Backend status request failed (${response.status}).`)
        }
        const scenario = readScenario(await response.json())
        if (active) {
          setState((current) => ({
            ...current,
            scenario,
            loading: false,
            error: null,
            stale: false,
          }))
          if (!selectionTouched.current && SCENARIOS.includes(scenario.name)) {
            setSelectedScenario(scenario.name)
          }
        }
      } catch (error) {
        if (active) {
          setState((current) => ({
            ...current,
            loading: false,
            error: error instanceof Error ? error.message : String(error),
            stale: Boolean(current.scenario),
          }))
        }
      } finally {
        requestPending = false
      }
    }

    loadStatus()
    const timer = window.setInterval(loadStatus, 2000)
    return () => {
      active = false
      window.clearInterval(timer)
    }
  }, [apiBaseUrl])

  const chooseScenario = (event) => {
    selectionTouched.current = true
    setSelectedScenario(event.target.value)
  }

  const startScenario = async (event) => {
    event.preventDefault()
    if (!selectedScenario || state.pending) return

    setState((current) => ({ ...current, pending: true, error: null }))
    try {
      const response = await fetch(`${apiBaseUrl}/scenario`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          name: selectedScenario,
          action: 'start',
          policy: state.scenario?.policy === 'vyro' ? 'vyro' : 'fixed',
        }),
      })
      if (!response.ok) {
        throw new Error(`Scenario start failed (${response.status}).`)
      }
      const scenario = readScenario({ scenario: await response.json() })
      setState((current) => ({
        ...current,
        scenario,
        error: null,
        stale: false,
      }))
      setSelectedScenario(scenario.name)
    } catch (error) {
      setState((current) => ({
        ...current,
        error: error instanceof Error ? error.message : String(error),
      }))
    } finally {
      setState((current) => ({ ...current, pending: false }))
    }
  }

  return (
    <main className="scenario-page">
      <header className="comparison-header">
        <div>
          <h1>Scenario</h1>
          <p>Choose and start a normal or heavy traffic scenario.</p>
        </div>
        <a className="back-link" href="#/dashboard">Back to live dashboard</a>
      </header>
      <section className="card scenario-controls">
        <form onSubmit={startScenario}>
          <label htmlFor="scenario-select">Traffic scenario</label>
          <select
            id="scenario-select"
            value={selectedScenario}
            onChange={chooseScenario}
            disabled={state.pending}
          >
            <option value="">Select a scenario</option>
            <option value="normal">Normal</option>
            <option value="heavy">Heavy</option>
          </select>
          <button
            type="submit"
            className="reset-button"
            disabled={!selectedScenario || state.pending}
          >
            {state.pending ? 'Starting…' : 'Start scenario'}
          </button>
        </form>
        {state.loading && <p role="status">Loading scenario status…</p>}
        {!state.loading && !state.scenario && !state.error && (
          <p className="panel-state">No scenario status is available.</p>
        )}
        {state.scenario && (
          <div className="scenario-current" aria-live="polite">
            <h2>Current run</h2>
            <p>{state.scenario.name} · {state.scenario.status}</p>
            {state.scenario.policy && <p>Policy: {state.scenario.policy}</p>}
            {state.stale && <span className="stale-badge">Status is stale</span>}
          </div>
        )}
        {state.error && <p className="panel-error" role="alert">{state.error}</p>}
      </section>
    </main>
  )
}

export default ScenarioPage
