function pointsFor(values) {
  if (values.length === 0) return ''
  const minimum = Math.min(...values)
  const range = Math.max(...values) - minimum || 1
  return values
    .map((value, index) => {
      const x = values.length === 1 ? 180 : 8 + (index / (values.length - 1)) * 344
      const y = 56 - ((value - minimum) / range) * 48
      return `${x},${y}`
    })
    .join(' ')
}

export default function KpiTrendChart({ samples }) {
  const recent = samples.slice(-60)
  const queues = recent.map(({ value }) => value.stopped_vehicle_count)
  const speeds = recent.map(({ value }) => value.mean_speed_mps * 3.6)

  return (
    <section className="kpi-trend" aria-label="Live KPI trends">
      <h3>Live trends</h3>
      {recent.length === 0 ? (
        <p>No live KPI samples yet.</p>
      ) : (
        <>
          <svg
            role="img"
            aria-label="Stopped-vehicle queue proxy and mean-speed trend"
            viewBox="0 0 360 64"
            preserveAspectRatio="none"
          >
            <polyline
              className="kpi-trend-queue"
              points={pointsFor(queues)}
            />
            <polyline
              className="kpi-trend-speed"
              points={pointsFor(speeds)}
            />
          </svg>
          <ul className="kpi-trend-legend">
            <li>Stopped vehicles (queue proxy)</li>
            <li>Mean speed (km/h)</li>
          </ul>
        </>
      )}
    </section>
  )
}
