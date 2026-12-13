import { useState } from 'react'
import { parseComparisonCsv, summarizeByPolicy } from '../comparisonCsv'

function MetricBars({ title, metric, summaries }) {
  const maximum = Math.max(...summaries.map((item) => item[metric]), 0)
  return (
    <section className="card comparison-chart" aria-label={`${title} by policy`}>
      <div className="panel-heading">
        <h2>{title}</h2>
        <p>Mean across selected CSV rows · seconds</p>
      </div>
      {summaries.length === 0 ? (
        <p className="panel-state">No valid result rows for this metric.</p>
      ) : (
        <ul className="comparison-bars">
          {summaries.map((summary) => {
            const value = summary[metric]
            const width = maximum > 0 ? (value / maximum) * 100 : 0
            return (
              <li className="comparison-row" key={summary.policy}>
                <span className="comparison-policy">{summary.policy}</span>
                <span className="comparison-bar-track">
                  <span
                    className="comparison-bar-fill"
                    style={{ width: `${width}%` }}
                    aria-hidden="true"
                  />
                </span>
                <strong>{value.toFixed(1)} s</strong>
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
    setRows(importedRows)
    setErrors(importErrors)
    setLoadedAt(new Date().toLocaleString())
    setLoading(false)
    event.target.value = ''
  }

  const summaries = summarizeByPolicy(rows)
  const sources = [...new Set(rows.map((row) => row.source))]

  return (
    <main className="comparison-page">
      <header className="comparison-header">
        <div>
          <h1>Policy comparison</h1>
          <p>Import experiment CSVs from the results directory.</p>
        </div>
        <a className="back-link" href="#/dashboard">Back to live dashboard</a>
      </header>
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
          Optional columns: <code>scenario,seed</code>.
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
          <h2>Policy summary</h2>
          <table>
            <thead>
              <tr>
                <th scope="col">Policy</th>
                <th scope="col">Samples</th>
                <th scope="col">Waiting time (s)</th>
                <th scope="col">Time loss (s)</th>
              </tr>
            </thead>
            <tbody>
              {summaries.map((summary) => (
                <tr key={summary.policy}>
                  <th scope="row">{summary.policy}</th>
                  <td>{summary.sample_count}</td>
                  <td>{summary.waiting_time_s.toFixed(1)}</td>
                  <td>{summary.time_loss_s.toFixed(1)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}
    </main>
  )
}

export default ComparisonPage
