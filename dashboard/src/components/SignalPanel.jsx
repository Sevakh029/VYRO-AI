import { useEffect } from 'react'
import { createMockAck, createMockCommand } from '../mockCommands'

function getSignalMessage(message, signalId) {
  return (message.signal_id ?? message.intersection_id) === signalId
}

function SignalPanel({
  signalIds = [],
  intersectionsById = {},
  commandHistory = [],
  status,
  networkStatus = 'loading',
  hasLiveCommandData = false,
  useMockCommands = false,
  onMockMessage,
}) {
  useEffect(() => {
    if (
      !useMockCommands ||
      hasLiveCommandData ||
      signalIds.length === 0 ||
      !onMockMessage
    ) {
      return undefined
    }

    let tick = 0
    const timeouts = new Set()
    const emit = () => {
      const signalId = signalIds[tick % signalIds.length]
      const command = createMockCommand(signalId, tick)
      tick += 1
      onMockMessage(command)
      const timeout = window.setTimeout(() => {
        timeouts.delete(timeout)
        onMockMessage(createMockAck(command))
      }, 300)
      timeouts.add(timeout)
    }

    emit()
    const interval = window.setInterval(emit, 4000)
    return () => {
      window.clearInterval(interval)
      timeouts.forEach(window.clearTimeout)
    }
  }, [
    hasLiveCommandData,
    onMockMessage,
    signalIds,
    useMockCommands,
  ])

  return (
    <section className="card signal-panel" aria-labelledby="signals-heading">
      <div className="panel-heading">
        <h2 id="signals-heading">Signal status</h2>
        <p>Current phase, latest command, and acknowledgement</p>
      </div>
      {networkStatus === 'loading' ? (
        <p className="panel-state" role="status">Loading signal inventory from the network map…</p>
      ) : networkStatus === 'error' ? (
        <p className="panel-state panel-error" role="alert">
          Signal inventory is unavailable because the network map failed to load.
        </p>
      ) : signalIds.length === 0 ? (
        <p className="panel-state">No configured signals were found in the network map.</p>
      ) : (
        <div className="signal-table-wrap">
          <table className="signal-table">
            <thead>
              <tr>
                <th scope="col">Signal</th>
                <th scope="col">Current phase</th>
                <th scope="col">Time in phase</th>
                <th scope="col">Last command</th>
                <th scope="col">Last ack</th>
              </tr>
            </thead>
            <tbody>
              {signalIds.map((signalId) => {
                const intersection =
                  intersectionsById[signalId] ??
                  Object.values(intersectionsById).find((item) =>
                    getSignalMessage(item.value, signalId),
                  )
                const state = intersection?.value
                const phase = state?.phase ?? state?.phase_id
                const stale = Boolean(
                  intersection && (intersection.stale || status !== 'open'),
                )
                const messages = commandHistory
                  .filter((item) => getSignalMessage(item.value, signalId))
                  .reverse()
                const command = messages.find(
                  (item) => item.value.topic === 'vyro/v1/controller/command',
                )
                const ack = messages.find(
                  (item) => item.value.topic === 'vyro/v1/controller/ack',
                )
                return (
                  <tr key={signalId}>
                    <th scope="row">{signalId}</th>
                    <td>
                      {phase === undefined ? 'No data' : `Phase ${phase}`}
                      {stale && <span className="stale-badge">Stale</span>}
                      {intersection?.source === 'mock' && (
                        <span className="data-source">DEMO · TODO(D03.07)</span>
                      )}
                    </td>
                    <td>
                      {typeof state?.time_in_phase_s === 'number'
                        ? `${state.time_in_phase_s.toFixed(0)} s`
                        : '—'}
                    </td>
                    <td>
                      {command
                        ? `Phase ${command.value.phase ?? command.value.phase_id} · ${command.value.reason}`
                        : 'None observed'}
                    </td>
                    <td>
                      {ack
                        ? `${ack.value.applied ? 'Applied' : 'Rejected'} · ${ack.value.reason}`
                        : 'None observed'}
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
          {useMockCommands && !hasLiveCommandData && (
            <p className="data-source signal-demo-label">
              DEMO COMMANDS AND ACKS · TODO(D03.07)
            </p>
          )}
        </div>
      )}
      {status !== 'open' && signalIds.length > 0 && (
        <p className="panel-state panel-stale" role="status">
          WebSocket is {status}; displayed signal data may be stale.
        </p>
      )}
    </section>
  )
}

export default SignalPanel
