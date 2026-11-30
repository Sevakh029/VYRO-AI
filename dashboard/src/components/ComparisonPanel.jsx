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

  return (
    <section className="card comparison-panel">
      <div className="panel-heading">
        <h2>Fixed vs VYRO comparison</h2>
        <p>Data source: /mvp-results.csv</p>
      </div>
      {error && <p className="comparison-empty">{error}</p>}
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
