import { CircleMarker, Popup, Tooltip } from 'react-leaflet'
import { isStale } from '../store'
import { getSignalId } from './signalId'

const PHASE_COLORS = ['#3ecfb8', '#f0b429', '#e5534b']

export function SignalMarker({
  feature,
  index = 0,
  intersectionsById = {},
  now,
  Lamp,
}) {
  const coordinates = feature?.geometry?.coordinates
  if (
    !Array.isArray(coordinates) ||
    !Number.isFinite(coordinates[0]) ||
    !Number.isFinite(coordinates[1])
  ) {
    return null
  }

  const [longitude, latitude] = coordinates
  const signalId = getSignalId(feature, index)
  const tracked =
    intersectionsById[signalId] ??
    Object.values(intersectionsById).find(
      (item) =>
        item?.value?.signal_id === signalId ||
        item?.value?.intersection_id === signalId,
    )
  const state = tracked?.value
  const phase = state?.phase ?? state?.phase_id
  const hasPhase =
    (typeof phase === 'number' && Number.isFinite(phase)) ||
    (typeof phase === 'string' && phase.trim().length > 0)
  const lastUpdatedMs = Number.isFinite(tracked?.lastUpdated)
    ? tracked.lastUpdated
    : null
  const currentTime = Number.isFinite(now) ? now : lastUpdatedMs ?? 0
  const stale =
    !tracked ||
    lastUpdatedMs === null ||
    isStale(tracked, currentTime) ||
    !hasPhase
  const secondsInPhase =
    typeof state?.time_in_phase_s === 'number' &&
    Number.isFinite(state.time_in_phase_s) &&
    state.time_in_phase_s >= 0
      // Wall time can diverge from SUMO time during pauses and accelerated runs.
      ? state.time_in_phase_s
      : null
  const phaseText = hasPhase ? String(phase) : 'No data'
  const timeText =
    secondsInPhase === null ? '—' : `${Math.floor(secondsInPhase)} s`
  const numericPhase =
    typeof phase === 'number' ? phase : /^[0-9]+$/.test(phaseText) ? Number(phaseText) : -1
  const phaseColorIndex = Number.isInteger(numericPhase) && numericPhase >= 0 && numericPhase < 3 ? numericPhase : -1
  const color =
    stale || !hasPhase ? '#9299a3' : PHASE_COLORS[phaseColorIndex] ?? '#9299a3'
  const lastUpdated =
    lastUpdatedMs !== null
      ? new Date(lastUpdatedMs).toLocaleString()
      : '—'
  const tooltip = stale ? 'No data' : `Phase ${phaseText} · ${timeText}`

  const details = (
    <>
      <Tooltip direction="top" offset={[0, -8]}>
        {tooltip}
      </Tooltip>
      <Popup>
        <strong>{signalId}</strong>
        <br />
        {stale || phaseColorIndex < 0 ? 'Unknown signal state' : ['Green', 'Yellow', 'Red'][phaseColorIndex]}
        {tracked?.source === 'mock' && ' (mock)'}
        <br />
        Phase: {stale ? 'No data' : phaseText}
        <br />
        Time in phase: {stale ? 'No data' : timeText}
        <br />
        Last update: {lastUpdated}
        {tracked && <a className="signal-link" href={'#signal-' + signalId}>View signal details</a>}
      </Popup>
    </>
  )
  if (Lamp) {
    return (
      <Lamp position={[latitude, longitude]} phase={stale ? -1 : phaseColorIndex} label={signalId}>
        {details}
      </Lamp>
    )
  }
  return (
    <CircleMarker
      key={signalId}
      center={[latitude, longitude]}
      radius={8}
      pathOptions={{
        className: 'signal-position',
        color, fillColor: color, fillOpacity: 1, weight: 2,
      }}
    >
      {details}
    </CircleMarker>
  )
}
