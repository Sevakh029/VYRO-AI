import { useState } from 'react'
import {
  findDuplicateSeedSamples,
  parseComparisonCsv,
  summarizeByScenarioAndPolicy,
} from '../comparisonCsv'
import ScenarioSeedLabel from './ScenarioSeedLabel'

function MetricBars({ title, metric, summaries }) {
  const metricName = metric.replace(/_s$/, '')
  const meanKey = `${metricName}_mean_s`
  const stdKey = `${metricName}_std_s`
  const maximum = Math.max(...summaries.map((item) => item[meanKey]), 0)
  return (
    <section className="card comparison-chart" aria-label={`${title} by scenario and policy`}>
      <div className="panel-heading">
        <h2>{title}</h2>
        <p>Mean ± sample standard deviation across seeds · seconds</p>
      </div>
      {summaries.length === 0 ? (
        <p className="panel-state">No valid result rows for this metric.</p>
      ) : (
        <ul className="comparison-bars">
          {summaries.map((summary) => {
            const value = summary[meanKey]
            const standardDeviation = summary[stdKey]
            const width = maximum > 0 ? (value / maximum) * 100 : 0
            return (
              <li
                className="comparison-row"
                key={`${summary.scenario}-${summary.policy}`}
              >
                <span className="comparison-policy">
                  {summary.policy} · {summary.scenario}
                </span>
                <span className="comparison-bar-track">
                  <span
                    className="comparison-bar-fill"
                    style={{ width: `${width}%` }}
                    aria-hidden="true"
                  />
                </span>
                <strong>
                  {value.toFixed(1)} ±{' '}
                  {standardDeviation === null
                    ? '—'
                    : standardDeviation.toFixed(1)} s
                </strong>
              </li>
            )
          })}
        </ul>
      )}
    </section>
  )
}

function ComparisonPage() {
  const [rows, setRows] = useState([])
  const [errors, setErrors] = useState([])
  const [loading, setLoading] = useState(false)
  const [loadedAt, setLoadedAt] = useState(null)

  const loadFiles = async (event) => {
    const files = Array.from(event.target.files ?? [])
    if (files.length === 0) return

    setLoading(true)
    const importedRows = []
    const importErrors = []
    for (const file of files) {
      try {
        importedRows.push(...parseComparisonCsv(await file.text(), file.name))
      } catch (error) {
        importErrors.push(
          `${file.name}: ${error instanceof Error ? error.message : String(error)}`,
        )
      }
    }
    const duplicates = findDuplicateSeedSamples(importedRows)
    if (duplicates.length > 0) {
      importErrors.push(`Duplicate policy/scenario/seed rows: ${duplicates.join('; ')}.`)
    }
    setRows(duplicates.length > 0 ? [] : importedRows)
    setErrors(importErrors)
    setLoadedAt(new Date().toLocaleString())
    setLoading(false)
    event.target.value = ''
  }

  const summaries = summarizeByScenarioAndPolicy(rows)
  const unseededCount = rows.filter((row) => row.seed === null).length
  const sources = [...new Set(rows.map((row) => row.source))]
  const scenarioContext =
    [...new Set(rows.map((row) => row.scenario))].join(', ') || 'Not selected'
  const seedContext = [...new Set(
    rows.flatMap((row) => row.seed === null ? [] : [row.seed]),
  )]
    .sort((left, right) => left - right)
    .join(', ') || (rows.length > 0 ? 'Not provided in CSV' : 'Not selected')

  return (
    <main className="comparison-page">
      <header className="comparison-header">
        <div>
          <h1>Policy comparison</h1>
          <p>Import experiment CSVs from the results directory.</p>
        </div>
        <a className="back-link" href="#/dashboard">Back to live dashboard</a>
      </header>
      <ScenarioSeedLabel scenario={scenarioContext} seed={seedContext} />
      <section className="card comparison-import">
        <label htmlFor="comparison-files">Select results/*.csv</label>
        <input
          id="comparison-files"
          type="file"
          accept=".csv,text/csv"
          multiple
          disabled={loading}
          onChange={loadFiles}
        />
        <p>
          Required columns: <code>policy,waiting_time_s,time_loss_s</code>.
          Optional columns: <code>scenario,seed</code>; seed IDs are required
          for cross-seed mean ± standard deviation.
        </p>
        {loading && <p role="status">Reading result CSV files…</p>}
        {!loading && rows.length === 0 && errors.length === 0 && (
          <p className="panel-state">
            No result CSVs loaded. Select one or more source files. TODO(D04.01)
          </p>
        )}
        {errors.length > 0 && (
          <ul className="comparison-errors" role="alert">
            {errors.map((error) => <li key={error}>{error}</li>)}
          </ul>
        )}
        {rows.length > 0 && (
          <div className="comparison-provenance">
            <p>
              {rows.length} rows from {sources.length} source file(s)
              {loadedAt ? ` · imported ${loadedAt}` : ''}
            </p>
            <ul>
              {sources.map((source) => <li key={source}>{source}</li>)}
            </ul>
            <p className="static-data-note">
              Static CSV results · freshness is not applicable.
            </p>
            {unseededCount > 0 && (
              <p className="comparison-warning" role="status">
                {unseededCount} row(s) without a seed are excluded from mean ±
                standard deviation. TODO(D07.01)
              </p>
            )}
          </div>
        )}
      </section>
      <section className="comparison-grid" aria-label="Comparison charts">
        <MetricBars
          title="Mean waiting time"
          metric="waiting_time_s"
          summaries={summaries}
        />
        <MetricBars
          title="Mean time loss"
          metric="time_loss_s"
          summaries={summaries}
        />
      </section>
      {summaries.length > 0 && (
        <section className="card comparison-summary">
          <h2>Policy and scenario summary</h2>
          <table>
            <thead>
              <tr>
                <th scope="col">Scenario</th>
                <th scope="col">Policy</th>
                <th scope="col">Seed IDs</th>
                <th scope="col">Waiting time (s), mean ± std</th>
                <th scope="col">Time loss (s), mean ± std</th>
              </tr>
            </thead>
            <tbody>
              {summaries.map((summary) => (
                <tr key={`${summary.scenario}-${summary.policy}`}>
                  <td>{summary.scenario}</td>
                  <th scope="row">{summary.policy}</th>
                  <td>{summary.seed_ids.join(', ')}</td>
                  <td>
                    {summary.waiting_time_mean_s.toFixed(1)} ±{' '}
                    {summary.waiting_time_std_s?.toFixed(1) ?? '—'}
                  </td>
                  <td>
                    {summary.time_loss_mean_s.toFixed(1)} ±{' '}
                    {summary.time_loss_std_s?.toFixed(1) ?? '—'}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}
      {!loading && rows.length > 0 && summaries.length === 0 && (
        <p className="panel-state">
          No seeded CSV rows are available for multi-seed comparison. TODO(D07.01)
        </p>
      )}
    </main>
  )
}

export default ComparisonPage
