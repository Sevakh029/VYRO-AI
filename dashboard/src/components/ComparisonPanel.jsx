import { useEffect, useState } from 'react'

const REQUIRED_COLUMNS = ['policy', 'scenario', 'seed', 'waiting', 'timeLoss', 'duration', 'arrived']
const NUMERIC_COLUMNS = ['waiting', 'timeLoss', 'duration']
const POLICIES = new Set(['fixed', 'vyro'])
const SCENARIOS = new Set(['normal'])

function parseCsv(text) {
  const lines = text.trim().split(/\r?\n/)
  if (lines.length < 2) throw new Error('No validated comparison rows available')
  const headers = lines[0].split(',').map((value) => value.trim())
  if (new Set(headers).size !== headers.length) throw new Error('Duplicate CSV column')
  const missingColumns = REQUIRED_COLUMNS.filter((column) => !headers.includes(column))
  if (missingColumns.length > 0) {
    throw new Error(`Invalid comparison CSV: missing columns ${missingColumns.join(', ')}`)
  }

  const rows = lines.slice(1).filter(Boolean).map((line) => {
    const values = line.split(',').map((value) => value.trim())
    if (values.length !== headers.length) throw new Error('CSV row length mismatch')
    return Object.fromEntries(headers.map((header, index) => [header, values[index] ?? '']))
  })
  const seenRuns = new Set()
  rows.forEach((row, index) => {
    const rowNumber = index + 2
    if (!POLICIES.has(row.policy)) {
      throw new Error(`Invalid comparison CSV row ${rowNumber}: policy must be fixed or vyro`)
    }
    if (!SCENARIOS.has(row.scenario)) {
      throw new Error(`Invalid comparison CSV row ${rowNumber}: MVP scenario must be normal`)
    }

    const seed = Number(row.seed)
    if (row.seed === '' || !Number.isInteger(seed) || seed < 100 || seed > 109) {
      throw new Error(`Invalid comparison CSV row ${rowNumber}: seed must be a tuning seed (100-109)`)
    }
    for (const column of NUMERIC_COLUMNS) {
      const value = Number(row[column])
      if (row[column] === '' || !Number.isFinite(value) || value < 0) {
        throw new Error(`Invalid comparison CSV row ${rowNumber}: ${column} must be a non-negative number`)
      }
    }

    const arrived = Number(row.arrived)
    if (row.arrived === '' || !Number.isInteger(arrived) || arrived <= 0) {
      throw new Error(`Invalid comparison CSV row ${rowNumber}: arrived must be a positive integer`)
    }

    const runKey = `${row.policy}:${row.scenario}:${seed}`
    if (seenRuns.has(runKey)) {
      throw new Error(`Invalid comparison CSV row ${rowNumber}: duplicate policy, scenario, and seed`)
    }
    seenRuns.add(runKey)
  })
  const seeds = new Set(rows.map((row) => Number(row.seed)))
  for (const seed of seeds) {
    const pair = rows.filter((row) => Number(row.seed) === seed)
    if (pair.length !== 2 || Number(pair[0].arrived) !== Number(pair[1].arrived)) {
      throw new Error('Both policies must have matching arrival counts for seed ' + seed)
    }
  }
  return rows
}

function groupBars(rows) {
  const entries = []
  for (const policy of POLICIES) {
    const group = rows.filter((row) => row.policy === policy)
    if (!group.length) continue
    const metrics = {}
    for (const name of NUMERIC_COLUMNS) {
      const values = group.map((row) => Number(row[name]))
      const mean = values.reduce((sum, v) => sum + v, 0) / values.length
      metrics[name] = mean
      metrics[name + 'Std'] = Math.sqrt(
        values.reduce((sum, v) => sum + (v - mean) ** 2, 0) / values.length,
      )
    }
    entries.push([policy, metrics])
  }
  return Object.fromEntries(entries)
}

export default function ComparisonPanel() {
  const [rows, setRows] = useState([])
  const [error, setError] = useState('')

  useEffect(() => {
    fetch('/mvp-verified.csv', { cache: 'no-store' })
      .then((response) => {
        if (!response.ok) throw new Error('Comparison result CSV is unavailable')
        return response.text()
      })
      .then((text) => setRows(parseCsv(text)))
      .catch((cause) => setError(cause instanceof Error ? cause.message : 'Result load failed'))
  }, [])

  const bars = groupBars(rows)
  const scenarios = [...new Set(rows.map((row) => row.scenario))].sort()
  const seeds = [...new Set(rows.map((row) => Number(row.seed)))].sort((a, b) => a - b)
  const differences = seeds.map((seed) => {
    const pair = rows.filter((row) => Number(row.seed) === seed)
    const vyro = pair.find((row) => row.policy === 'vyro')
    const fixed = pair.find((row) => row.policy === 'fixed')
    return { seed, timeLoss: Number(vyro.timeLoss) - Number(fixed.timeLoss),
      waiting: Number(vyro.waiting) - Number(fixed.waiting) }
  })
  const losses = (metric) => differences.filter((row) => row[metric] > 0)
    .map((row) => row.seed).join(', ') || 'none'
  const delta = (value) => (value > 0 ? '+' : '') + value.toFixed(3)
  const maxWaiting = Math.max(...Object.values(bars).map(({ waiting }) => waiting), 1)
  const maxTimeLoss = Math.max(...Object.values(bars).map(({ timeLoss }) => timeLoss), 1)

  return (
    <section id="comparison" className="card comparison-panel">
      <div className="panel-heading">
        <h2>Fixed vs VYRO comparison</h2>
        <p>Data source: /mvp-verified.csv</p>
        <p>
          Scenario{scenarios.length === 1 ? '' : 's'}: {scenarios.join(', ') || 'none'} | Seeds: {seeds.join(', ') || 'none'}
        </p>
        <p>Normal tuning runs. Mean and population standard deviation in seconds.</p>
        <p>Frozen 37 s fixed plan. Measured-flow calibration awaits review. These are simulation results.</p>
        {rows.length === 20 && rows.every((row) => Number(row.arrived) === 450)
          ? <p>Ten paired seeds. Full runs include the drain period.</p>
          : <p>Scope reflects CSV rows; final result completeness is not verified.</p>}
      </div>
      {error && <p role="alert" className="comparison-empty">{error}</p>}
      {!error && !rows.length && <p>Loading comparison data…</p>}
      {rows.length > 0 && (
        <p className="comparison-limits">
          VYRO had higher waiting on seeds {losses('waiting')} and higher time loss on seeds {losses('timeLoss')}.
          {' '}Each pilot signal has one joint green. These runs compare timing only.
          {' '}They do not establish an adaptive benefit. The experimental junction is excluded.
        </p>
      )}
      {differences.length > 0 && (
        <details>
          <summary>Paired differences by seed</summary>
          <p>VYRO minus fixed in seconds per vehicle. Negative values mean less delay.</p>
          <ul>
            {differences.map((row) => (
              <li key={row.seed}>
                Seed {row.seed} · waiting {delta(row.waiting)} s · time loss {delta(row.timeLoss)} s
              </li>
            ))}
          </ul>
        </details>
      )}
      {rows.length > 0 && (
        <div className="comparison-bars">
          {Object.entries(bars).map(([policy, metrics]) => (
            <div className="comparison-bar-row" key={`waiting-${policy}`}>
              <span>{policy} waiting</span>
              <div className="comparison-bar-track">
                <div className="comparison-bar waiting" style={{ width: `${metrics.waiting / maxWaiting * 100}%` }} />
              </div>
              <div><strong>{metrics.waiting.toFixed(2)} s</strong><br />
                <small>± {metrics.waitingStd.toFixed(2)} s</small></div>
            </div>
          ))}
          {Object.entries(bars).map(([policy, metrics]) => (
            <div className="comparison-bar-row" key={`loss-${policy}`}>
              <span>{policy} time loss</span>
              <div className="comparison-bar-track">
                <div className="comparison-bar time-loss" style={{ width: `${metrics.timeLoss / maxTimeLoss * 100}%` }} />
              </div>
              <div><strong>{metrics.timeLoss.toFixed(2)} s</strong><br />
                <small>± {metrics.timeLossStd.toFixed(2)} s</small></div>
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
