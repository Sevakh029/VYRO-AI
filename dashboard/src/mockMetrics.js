// TODO(D02.01): Replace this opt-in stream with backend-published MetricsSnapshot data.
export function createMockMetricsSnapshot(tick, now = Date.now()) {
  return {
    topic: 'vyro/v1/metrics/snapshot',
    schema_version: '0.2',
    vehicle_count: 24 + (tick % 5),
    mean_speed_mps: 6 + ((tick % 8) * 0.4),
    stopped_vehicle_count: 5 + (tick % 4),
    mean_waiting_time_s: 18 + (tick % 7),
    timestamp: new Date(now).toISOString(),
  }
}
