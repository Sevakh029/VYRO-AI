import { useEffect, useRef, useState } from 'react'
import { readScenario } from '../scenarioApi'
import ScenarioSeedLabel from './ScenarioSeedLabel'

const SCENARIOS = ['normal', 'heavy']
const POLICIES = ['fixed', 'vyro']

function ScenarioPage({ apiBaseUrl }) {
  const [state, setState] = useState({
    scenario: null,
    loading: true,
    pending: false,
    error: null,
    stale: false,
  })
  const [selectedScenario, setSelectedScenario] = useState('')
  const [selectedPolicy, setSelectedPolicy] = useState('')
  const selectionTouched = useRef(false)
  const policyTouched = useRef(false)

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
          if (!policyTouched.current && POLICIES.includes(scenario.policy)) {
            setSelectedPolicy(scenario.policy)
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

  const choosePolicy = (event) => {
    policyTouched.current = true
    setSelectedPolicy(event.target.value)
  }

  const updateScenario = async (action) => {
    if (!selectedScenario || !selectedPolicy || state.pending) return

    setState((current) => ({ ...current, pending: action, error: null }))
    try {
      const response = await fetch(`${apiBaseUrl}/scenario`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          name: selectedScenario,
          action,
          policy: selectedPolicy,
        }),
      })
      if (!response.ok) {
        throw new Error(`Scenario ${action} failed (${response.status}).`)
      }
      const scenario = readScenario({ scenario: await response.json() })
      setState((current) => ({
        ...current,
        scenario,
        error: null,
        stale: false,
      }))
      setSelectedScenario(scenario.name)
      if (POLICIES.includes(scenario.policy)) {
        setSelectedPolicy(scenario.policy)
      }
      selectionTouched.current = true
      policyTouched.current = true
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
          <h1>Demo menu</h1>
          <p>Choose a policy and scenario, then start or stop the run.</p>
        </div>
        <div className="scenario-links">
          <a className="back-link" href="#/dashboard">Back to live dashboard</a>
          <a className="back-link" href="#/comparison">Policy comparison</a>
        </div>
      </header>
      <section className="card scenario-controls">
        <div className="scenario-selectors">
          <div className="scenario-field">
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
          </div>
          <div className="scenario-field">
            <label htmlFor="policy-select">Policy</label>
            <select
              id="policy-select"
              value={selectedPolicy}
              onChange={choosePolicy}
              disabled={state.pending}
            >
              <option value="">Select a policy</option>
              <option value="fixed">Webster (fixed-time)</option>
              <option value="vyro">VYRO</option>
            </select>
          </div>
        </div>
        <div className="scenario-actions">
          <button
            type="button"
            className="reset-button"
            onClick={() => updateScenario('start')}
            disabled={!selectedScenario || !selectedPolicy || state.pending}
          >
            {state.pending === 'start' ? 'Starting…' : 'Start run'}
          </button>
          <button
            type="button"
            className="reset-button"
            onClick={() => updateScenario('stop')}
            disabled={!selectedScenario || !selectedPolicy || state.pending}
          >
            {state.pending === 'stop' ? 'Stopping…' : 'Stop run'}
          </button>
        </div>
        <ScenarioSeedLabel
          scenario={state.scenario?.name}
          seed={state.scenario?.seed}
        />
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
