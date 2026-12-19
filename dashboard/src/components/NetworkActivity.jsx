function NetworkActivity({ online, offline, alertCount, intersections }) {
  const rows = [
    { id: 'online', label: 'Recent vehicles', value: online },
    { id: 'offline', label: 'Stale vehicles', value: offline },
    { id: 'alerts', label: 'Congested approaches', value: alertCount },
  ]

  return (
    <section className="card activity-card" aria-labelledby="activity-heading">
      <div className="panel-heading">
        <h2 id="activity-heading">Network activity</h2>
        <p>Live fleet status and observed signal intersections.</p>
      </div>
      <ul className="activity-list">
        {rows.map((row) => (
          <li key={row.id} className={`activity-row activity-${row.id}`}>
            <span>{row.label}</span>
            <strong>{row.value}</strong>
          </li>
        ))}
      </ul>
      {intersections.length > 0 && (
        <ul className="activity-list">
          {intersections.map((intersection) => (
            <li key={(intersection.signal_id ?? intersection.intersection_id)} className="activity-row">
              <span>{(intersection.signal_id ?? intersection.intersection_id)}</span>
              <strong>{intersection.stale ? 'Stale' : 'Phase ' + (intersection.phase ?? intersection.phase_id)}</strong>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}

export default NetworkActivity
