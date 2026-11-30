import { useEffect, useState } from 'react'

function parseCsv(text) {
  const lines = text.trim().split(/\r?\n/)
  if (lines.length < 2) return []
  const headers = lines[0].split(',').map((value) => value.trim())
  return lines.slice(1).filter(Boolean).map((line) => {
    const values = line.split(',').map((value) => value.trim())
    return Object.fromEntries(headers.map((header, index) => [header, values[index] ?? '']))
  })
}

function groupBars(rows) {
  const grouped = {}
  for (const row of rows) {
    const policy = row.policy || 'fixed'
    grouped[policy] ??= { waiting: [], timeLoss: [] }
    const waiting = Number(row.waiting)
    const timeLoss = Number(row.timeLoss)
    if (Number.isFinite(waiting)) grouped[policy].waiting.push(waiting)
    if (Number.isFinite(timeLoss)) grouped[policy].timeLoss.push(timeLoss)
  }
  return Object.fromEntries(
    Object.entries(grouped).map(([policy, values]) => [
      policy,
      {
        waiting: values.waiting.length
          ? values.waiting.reduce((sum, value) => sum + value, 0) / values.waiting.length
          : 0,
        timeLoss: values.timeLoss.length
          ? values.timeLoss.reduce((sum, value) => sum + value, 0) / values.timeLoss.length
          : 0,
      },
    ]),
  )
}

export default function ComparisonPanel() {
  const [rows, setRows] = useState([])
  const [error, setError] = useState('')

  useEffect(() => {
    fetch('/mvp-results.csv')
      .then((response) => {
        if (!response.ok) throw new Error('No archived MVP result CSV')
        return response.text()
      })
      .then((text) => setRows(parseCsv(text)))
      .catch((cause) => setError(cause instanceof Error ? cause.message : 'Result load failed'))
  }, [])

  const bars = groupBars(rows)
  const maxWaiting = Math.max(...Object.values(bars).map(({ waiting }) => waiting), 1)
  const maxTimeLoss = Math.max(...Object.values(bars).map(({ timeLoss }) => timeLoss), 1)

  return (
    <section className="card comparison-panel">
      <div className="panel-heading">
        <h2>Fixed vs VYRO comparison</h2>
        <p>Data source: /mvp-results.csv</p>
        <p>Scenario: normal | Seeds: 100–102</p>
      </div>
      {error && <p className="comparison-empty">{error}</p>}
      {rows.length > 0 && (
        <div className="comparison-bars">
          {Object.entries(bars).map(([policy, metrics]) => (
            <div className="comparison-bar-row" key={`waiting-${policy}`}>
              <span>{policy} waiting</span>
              <div className="comparison-bar-track">
                <div className="comparison-bar waiting" style={{ width: `${metrics.waiting / maxWaiting * 100}%` }} />
              </div>
              <strong>{metrics.waiting.toFixed(2)} s</strong>
            </div>
          ))}
          {Object.entries(bars).map(([policy, metrics]) => (
            <div className="comparison-bar-row" key={`loss-${policy}`}>
              <span>{policy} time loss</span>
              <div className="comparison-bar-track">
                <div className="comparison-bar time-loss" style={{ width: `${metrics.timeLoss / maxTimeLoss * 100}%` }} />
              </div>
              <strong>{metrics.timeLoss.toFixed(2)} s</strong>
            </div>
          ))}
        </div>
      )}
      {rows.length > 0 && (
        <div className="command-ack-table-wrap">
          <table className="command-ack-table">
            <thead>
              <tr>{Object.keys(rows[0]).map((header) => <th key={header}>{header}</th>)}</tr>
            </thead>
            <tbody>
              {rows.map((row, index) => (
                <tr key={index}>
                  {Object.keys(row).map((header) => <td key={header}>{row[header]}</td>)}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  )
}
