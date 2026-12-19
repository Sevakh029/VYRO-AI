function CongestionAlerts({ alerts = [], status, useMockAlerts = false, available = true }) {
  const visibleAlerts = useMockAlerts
    ? alerts
    : alerts.filter((alert) => alert.source !== 'mock')
  const stale =
    visibleAlerts.some((alert) => alert.stale) ||
    (visibleAlerts.length > 0 && status !== 'open')
  const connectionError = status === 'closed'
  const reconnecting = status === 'reconnecting'
  const loading = status === 'connecting' && visibleAlerts.length === 0
  const alertCount = visibleAlerts.length
  const summary =
    alertCount === 1 ? '1 congestion alert' : `${alertCount} congestion alerts`

  return (
    <section className="card congestion-alerts" aria-labelledby="congestion-alerts-heading">
      <div className="panel-heading">
        <h2 id="congestion-alerts-heading">Congestion alerts</h2>
        <p>Approach speed relative to the network speed limit</p>
      </div>
      {useMockAlerts && (
        <p className="data-source congestion-demo">
          DEMO DATA · TODO(D08.08)
        </p>
      )}
      {stale && <p className="stale-badge congestion-stale">Alert data is stale</p>}
      {loading && <p className="panel-state" role="status">Loading alert feed…</p>}
      {connectionError && (
        <p className="panel-state panel-error" role="alert">
          Alert feed disconnected. {alertCount > 0 ? 'Showing last received alerts.' : ''}
        </p>
      )}
      {reconnecting && (
        <p className="panel-state" role="status">Alert feed reconnecting.</p>
      )}
      {!available && status === 'open' && <p className="panel-state">Waiting for fresh speed observations.</p>}
      {available && alertCount === 0 && !loading && !connectionError && !reconnecting && (
        <p className="panel-state">No active congestion alerts.</p>
      )}
      {alertCount > 0 && (
        <>
          <p className="congestion-alert-summary" role="status">{summary}</p>
          <ul className="congestion-alert-list">
            {visibleAlerts.map((alert, index) => (
              <li key={alert.id ?? `${alert.message}-${index}`} role="alert">
                {alert.message}
              </li>
            ))}
          </ul>
        </>
      )}
    </section>
  )
}

export default CongestionAlerts
