import KpiCard from './KpiCard'

function getSnapshotValue(snapshot, metric) {
  const value = snapshot.value[metric.key]
  if (typeof value !== 'number') return '—'
  if (metric.key === 'mean_speed_mps') return `${(value * 3.6).toFixed(1)} km/h`
  if (metric.key === 'mean_waiting_time_s') return `${value.toFixed(1)} s`
  return String(value)
}

function MetricTrend({ history, metric }) {
  const values = history
    .map((item) => item.value[metric.key])
    .filter((value) => typeof value === 'number' && Number.isFinite(value))
  const min = Math.min(...values)
  const max = Math.max(...values)
  const points = values.map((value, index) => {
    const x = values.length < 2 ? 50 : (index / (values.length - 1)) * 100
    const y = max === min ? 50 : 100 - ((value - min) / (max - min)) * 100
    return `${x},${y}`
  }).join(' ')

  return (
    <figure className="metric-trend">
      <figcaption>{metric.label} trend</figcaption>
      {values.length === 0 ? (
        <p className="trend-empty">Waiting for this metric.</p>
      ) : (
        <svg
          viewBox="0 0 100 100"
          role="img"
          aria-label={`${metric.label} trend across ${values.length} snapshots`}
        >
          <polyline points={points} />
        </svg>
      )}
    </figure>
  )
}

function KpiPanel({ snapshot, history = [], status }) {
  const stale = snapshot && (
    snapshot.stale ||
    status !== 'open'
  )
  const metrics = [
    { key: 'vehicle_count', id: 'vehicles', label: 'Vehicles' },
    { key: 'mean_speed_mps', id: 'speed', label: 'Mean speed' },
    { key: 'stopped_vehicle_count', id: 'stopped', label: 'Stopped vehicles' },
    { key: 'mean_waiting_time_s', id: 'waiting', label: 'Mean waiting time' },
  ]

  return (
    <>
      {!snapshot && (
        <p className="kpi-state" role={status === 'closed' ? 'alert' : 'status'}>
          {status === 'connecting'
            ? 'Loading metrics…'
            : status === 'open'
              ? 'No metrics snapshot received yet.'
              : 'Metrics unavailable while the WebSocket is disconnected.'}
        </p>
      )}
      {snapshot && stale && (
        <p className="stale-badge kpi-stale" role="status">Metrics are stale</p>
      )}
      {snapshot && (
        <section className="kpi-panel" aria-label="Fleet metrics">
          {metrics.map((metric) => (
            <KpiCard
              key={metric.id}
              label={metric.label}
              value={getSnapshotValue(snapshot, metric)}
              detail={
                metric.key === 'mean_waiting_time_s' && snapshot.value[metric.key] === undefined
                  ? 'Not included in MetricsSnapshot. TODO(D01.11)'
                  : snapshot.source === 'mock'
                    ? 'Demo MetricsSnapshot'
                    : 'Latest MetricsSnapshot'
              }
            />
          ))}
        </section>
      )}
      {snapshot && (
        <section className="card trends-card" aria-label="Metric history">
          <div className="panel-heading">
            <h2>Live KPI trends</h2>
            <p>Latest 60 MetricsSnapshot messages</p>
          </div>
          {snapshot.source === 'mock' && (
            <p className="data-source trend-source">DEMO DATA · TODO(D02.01)</p>
          )}
          <div className="metric-trends">
            {metrics.map((metric) => (
              <MetricTrend key={metric.id} history={history} metric={metric} />
            ))}
          </div>
        </section>
      )}
    </>
  )
}

export default KpiPanel
