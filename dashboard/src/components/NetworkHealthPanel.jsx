import { useEffect, useMemo, useState } from 'react'
import { mockNetworkHealth } from '../mockNetworkHealth'

function commandAcknowledgementRate(history) {
  const liveMessages = history.filter((item) => item.source !== 'mock')
  const commands = new Set(
    liveMessages
      .filter((item) => item.value.topic === 'vyro/v1/controller/command')
      .map((item) => item.value.command_id)
      .filter((commandId) => typeof commandId === 'string' && commandId.length > 0),
  )
  if (commands.size === 0) return null
  const acknowledgements = new Set(
    liveMessages
      .filter(
        (item) =>
          item.value.topic === 'vyro/v1/controller/ack' &&
          commands.has(item.value.command_id) &&
          (typeof item.value.applied === 'boolean' ||
            ['applied', 'rejected', 'delayed_applied', 'delayed_rejected'].includes(item.value.status)),
      )
      .map((item) => item.value.command_id),
  )
  return {
    percent: (acknowledgements.size / commands.size) * 100,
    count: commands.size,
    received: acknowledgements.size,
    source: 'live',
  }
}

function NetworkHealthPanel({
  apiBaseUrl,
  commandHistory = [],
  status,
  useMockHealth = false,
  bridgeFallbackCount = null,
}) {
  const [latencyState, setLatencyState] = useState({
    value: null,
    loading: true,
    error: null,
    stale: false,
  })

  useEffect(() => {
    let active = true
    let requestPending = false
    const loadLatency = async () => {
      if (requestPending) return
      requestPending = true
      try {
        const response = await fetch(`${apiBaseUrl}/metrics/command-latency`)
        if (!response.ok) {
          throw new Error(`Command latency request failed (${response.status}).`)
        }
        const payload = await response.json()
        if (
          !Number.isInteger(payload?.count) ||
          payload.count < 0 ||
          typeof payload.mean_ms !== 'number' ||
          !Number.isFinite(payload.mean_ms) ||
          payload.mean_ms < 0
        ) {
          throw new Error('Backend returned invalid command latency metrics.')
        }
        if (active) {
          setLatencyState({
            value: { count: payload.count, meanMs: payload.mean_ms },
            loading: false,
            error: null,
            stale: false,
          })
        }
      } catch (error) {
        if (active) {
          setLatencyState((current) => ({
            ...current,
            loading: false,
            error: error instanceof Error ? error.message : String(error),
            stale: Boolean(current.value),
          }))
        }
      } finally {
        requestPending = false
      }
    }

    loadLatency()
    const timer = window.setInterval(loadLatency, 3000)
    return () => {
      active = false
      window.clearInterval(timer)
    }
  }, [apiBaseUrl])

  const ackRate = useMemo(
    () => commandAcknowledgementRate(commandHistory),
    [commandHistory],
  )
  const liveLatency =
    latencyState.value?.count > 0 ? latencyState.value : null
  const latency = liveLatency ??
    (useMockHealth
      ? {
          count: mockNetworkHealth.latencyCount,
          meanMs: mockNetworkHealth.meanLatencyMs,
          source: 'mock',
        }
      : null)
  const visibleAckRate = ackRate ??
    (useMockHealth
      ? { percent: mockNetworkHealth.ackRatePercent, count: 0, source: 'mock' }
      : null)
  const fallbackCount = bridgeFallbackCount ?? (useMockHealth ? mockNetworkHealth.fallbackCount : null)
  const hasLiveHealthData =
    (latency !== null && latency.source !== 'mock') ||
    visibleAckRate?.source === 'live'
  const stale =
    latencyState.stale ||
    (status !== 'open' && hasLiveHealthData)

  return (
    <section className="card network-health-card" aria-labelledby="network-health-heading">
      <div className="panel-heading">
        <h2 id="network-health-heading">Network health</h2>
        <p>Command and acknowledgement observability</p>
      </div>
      {latencyState.error && (
        <p className="panel-error panel-state" role="alert">{latencyState.error}</p>
      )}
      {stale && <p className="stale-badge health-stale">Health data may be stale</p>}
      {useMockHealth && (
        <p className="data-source health-demo">
          DEMO DATA · TODO(D07.07)
        </p>
      )}
      <dl className="health-metrics">
        <div>
          <dt>Mean command latency</dt>
          <dd>
            {latency
              ? `${latency.meanMs.toFixed(1)} ms`
              : latencyState.loading
                ? 'Loading…'
                : 'No samples'}
          </dd>
          <small>
            {latency?.source === 'mock'
              ? 'Demo fixture'
              : latency
                ? `${latency.count} backend samples`
                : 'Backend endpoint returned no samples'}
          </small>
        </div>
        <div>
          <dt>Acknowledgement rate</dt>
          <dd>
            {visibleAckRate ? `${visibleAckRate.percent.toFixed(1)}%` : '—'}
          </dd>
          <small>
            {visibleAckRate?.source === 'mock'
              ? 'Demo fixture'
              : ackRate
                ? `${ackRate.received} acknowledged of ${ackRate.count} observed commands, including pending`
                : 'Awaiting command/ack messages'}
          </small>
        </div>
        <div>
          <dt>Fallback count</dt>
          <dd>{fallbackCount === null ? '—' : fallbackCount}</dd>
          <small>
            {fallbackCount === null
              ? 'Awaiting bridge fallback counter'
              : bridgeFallbackCount === null ? 'Demo fixture' : 'Signal reversions reported by bridge'}
          </small>
        </div>
      </dl>
    </section>
  )
}

export default NetworkHealthPanel
