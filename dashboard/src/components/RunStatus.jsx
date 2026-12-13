import { useEffect, useState } from 'react'

const POLL_INTERVAL_MS = 2000

function readScenario(payload) {
  const scenario = payload?.scenario
  if (
    !scenario ||
    typeof scenario.name !== 'string' ||
    typeof scenario.status !== 'string'
  ) {
    throw new Error('Backend response does not include a valid scenario status.')
  }
  return scenario
}

function RunStatus({ apiBaseUrl }) {
  const [state, setState] = useState({
    scenario: null,
    error: null,
    stale: false,
    pending: false,
  })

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
            error: null,
            stale: false,
          }))
        }
      } catch (error) {
        if (active) {
          setState((current) => ({
            ...current,
            error: error instanceof Error ? error.message : String(error),
            stale: Boolean(current.scenario),
          }))
        }
      } finally {
        requestPending = false
      }
    }

    loadStatus()
    const timer = window.setInterval(loadStatus, POLL_INTERVAL_MS)
    return () => {
      active = false
      window.clearInterval(timer)
    }
  }, [apiBaseUrl])

  const reset = async () => {
    setState((current) => ({ ...current, pending: true, error: null }))
    try {
      const response = await fetch(`${apiBaseUrl}/scenario`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          name: state.scenario?.name ?? 'normal',
          action: 'reset',
        }),
      })
      if (!response.ok) {
        throw new Error(`Scenario reset failed (${response.status}).`)
      }
      const scenario = readScenario({ scenario: await response.json() })
      setState((current) => ({
        ...current,
        scenario,
        error: null,
        stale: false,
      }))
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
    <section className="card run-status-card" aria-labelledby="run-status-heading">
      <div className="panel-heading">
        <h2 id="run-status-heading">Run status</h2>
        <p>Backend scenario state</p>
      </div>
      <div className="run-status-content">
        {!state.scenario && !state.error && (
          <p role="status">Loading run status…</p>
        )}
        {!state.scenario && state.error && (
          <p className="panel-error" role="alert">{state.error}</p>
        )}
        {state.scenario && (
          <>
            <p className={`run-state run-state-${state.scenario.status}`}>
              {state.scenario.name} · {state.scenario.status}
            </p>
            {state.scenario.policy && <p>Policy: {state.scenario.policy}</p>}
            {state.stale && <span className="stale-badge">Status is stale</span>}
            {state.error && <p className="panel-error" role="alert">{state.error}</p>}
          </>
        )}
        <button
          type="button"
          className="reset-button"
          onClick={reset}
          disabled={!state.scenario || state.pending}
        >
          {state.pending ? 'Resetting…' : 'Reset run'}
        </button>
      </div>
    </section>
  )
}

export default RunStatus
