function WhyPhasePanel({ decision, loading = false, error = null, stale = false }) {
  const pressures = decision?.pressures ?? []
  const maxPressure = Math.max(...pressures.map((item) => item.pressure), 0)

  return (
    <section className="card why-phase-card" aria-labelledby="why-phase-heading">
      <div className="panel-heading">
        <h2 id="why-phase-heading">Why this phase?</h2>
        <p>Controller decision log</p>
      </div>
      {error ? (
        <p className="panel-state panel-error" role="alert">
          Decision log unavailable: {error}
        </p>
      ) : loading ? (
        <p className="panel-state" role="status">Loading decision log…</p>
      ) : !decision ? (
        <p className="panel-state">
          Waiting for the decision-log feed. TODO(D02.07)
        </p>
      ) : (
        <div className="why-phase-content">
          <div className="why-phase-summary">
            <p>
              Chosen phase <strong>{decision.chosenPhase}</strong>
            </p>
            <p>{decision.reason}</p>
            {decision.source === 'mock' && (
              <span className="data-source">DEMO DATA · TODO(D02.07)</span>
            )}
            {stale && <span className="stale-badge">Stale decision</span>}
          </div>
          {pressures.length > 0 ? (
            <ul className="pressure-list" aria-label="Pressure per phase">
              {pressures.map(({ phase, pressure }) => {
                const width = maxPressure > 0
                  ? Math.max(0, Math.min(100, (pressure / maxPressure) * 100))
                  : 0
                return (
                  <li className="pressure-row" key={phase}>
                    <span>Phase {phase}</span>
                    <span className="pressure-track" aria-hidden="true">
                      <span className="pressure-fill" style={{ width: `${width}%` }} />
                    </span>
                    <strong>{pressure.toFixed(2)}</strong>
                  </li>
                )
              })}
            </ul>
          ) : (
            <p className="panel-state">No phase pressure values in this decision.</p>
          )}
        </div>
      )}
    </section>
  )
}

export default WhyPhasePanel
