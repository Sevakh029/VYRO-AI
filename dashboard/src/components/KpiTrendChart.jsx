import { memo, useState } from 'react'
import { STALE_THRESHOLD_MS } from '../types'

function Plot({ samples, values, label, color, speed = false }) {
  const [cursor, setCursor] = useState(null)
  const times = samples.map(s => s.lastUpdated)
  const low = speed ? Math.max(0, Math.min(20, Math.floor(Math.min(...values) / 5) * 5)) : 0
  const step = Math.max(speed ? 5 : 2, Math.ceil((Math.max(...values) - low) / 6))
  const span = times.at(-1) - times[0]
  const x = i => 34 + 308 * (times[i] - times[0]) / Math.max(1, span)
  const y = value => 157 - 25 * (value - low) / step
  const stamp = t => new Date(t).toTimeString().slice(0, 8)
  const index = cursor === null ? null : Math.min(cursor, values.length - 1)
  const ticks = Math.min(4, Math.floor(span / 1000), times.length - 1)
  const paths = []
  values.forEach((v, i) => {
    if (!i || times[i] - times[i - 1] > STALE_THRESHOLD_MS ||
        samples[i].stale !== samples[i - 1].stale) paths.push([])
    paths.at(-1).push(x(i) + ',' + y(v))
  })
  return (
    <div className="plot">
      <h3>{index === null ? label : speed ? "km/h" : "Stopped"}{index !== null && <small>{stamp(times[index])} · {+values[index].toFixed(1)}</small>}</h3>
      <svg viewBox="0 0 376 187" tabIndex={0} role="slider"
        aria-label={label + ' by local time'} aria-valuemin={0} aria-valuemax={values.length - 1}
        aria-valuenow={index ?? values.length - 1}
        aria-valuetext={stamp(times[index ?? values.length - 1]) + ' · ' + values[index ?? values.length - 1].toFixed(speed ? 1 : 0)}
        onBlur={() => setCursor(null)} onPointerLeave={() => setCursor(null)}
        onKeyDown={e => {
          const i = index ?? values.length - 1
          const next = { Home: 0, End: values.length - 1, ArrowLeft: i - 1, ArrowRight: i + 1 }[e.key]
          if (next === undefined) return
          e.preventDefault()
          setCursor(Math.max(0, Math.min(next, values.length - 1)))
        }}
        onPointerMove={e => {
          const matrix = e.currentTarget.getScreenCTM()
          if (!matrix) return
          const px = new DOMPoint(e.clientX, e.clientY).matrixTransform(matrix.inverse()).x
          setCursor(values.reduce((best, _, i) => Math.abs(x(i) - px) < Math.abs(x(best) - px) ? i : best, 0))
        }}>
        {Array.from({ length: 7 }, (_, i) => (
          <g key={i}>
            <path d={'M34 ' + (157 - i * 25) + 'h308'} stroke="#485364"/>
            <text x="28" y={162 - i * 25} textAnchor="end">{low + step * i}</text>
          </g>
        ))}
        {Array.from({ length: ticks + 1 }, (_, i) => {
          const ratio = i / (ticks || 1)
          const left = 34 + ratio * 308
          return (
            <g key={i}>
              <path d={'M' + left + ' 7v150'} stroke="#485364"/>
              <text x={left} y="181" textAnchor="middle">{stamp(times[0] + ratio * span)}</text>
            </g>
          )
        })}
        <path d="M34 7V157H342" stroke="#c9d2df" fill="none"/>
        {paths.map((path, i) => <polyline key={i} points={path.join(' ')} stroke={color}/>)}
        {values.map((v, i) => <circle key={i} cx={x(i)} cy={y(v)} r={index === i ? 5 : 1.8} fill={color}/>)}
      </svg>
    </div>
  )
}

function KpiTrendChart({ samples }) {
  const recent = samples.slice(-60).filter(({ value, lastUpdated }) =>
    Number.isFinite(lastUpdated) && Number.isFinite(value.stopped_vehicle_count) && Number.isFinite(value.mean_speed_mps))
  return (
    <section className="kpi-trend" aria-label="Live KPI trends">
      {!recent.length ? <p>No live KPI samples yet.</p> : (
        <div>
          <Plot values={recent.map(s => s.value.mean_speed_mps * 3.6)} samples={recent}
            label="Speed (km/h)" speed color="#74f4ba"/>
          <Plot values={recent.map(s => s.value.stopped_vehicle_count)} samples={recent}
            label="Stopped vehicles" color="#ffd26a"/>
          <span className="sr" role="img" aria-label="Stopped-vehicle queue proxy and mean-speed trend">Stopped vehicles (queue proxy)</span>
        </div>
      )}
    </section>
  )
}

export default memo(KpiTrendChart)
