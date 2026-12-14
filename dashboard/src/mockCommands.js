export function createMockCommand(signalId, tick, now = Date.now()) {
  return {
    topic: 'vyro/v1/controller/command',
    schema_version: '0.2',
    command_id: `demo-command-${signalId}-${tick}`,
    signal_id: signalId,
    phase: (tick % 3) + 1,
    hold_s: 15,
    reason: 'demo_queue_pressure',
    ts_utc: new Date(now).toISOString(),
  }
}

export function createMockAck(command, now = Date.now()) {
  return {
    topic: 'vyro/v1/controller/ack',
    schema_version: '0.2',
    command_id: command.command_id,
    signal_id: command.signal_id,
    phase: command.phase,
    hold_s: command.hold_s,
    applied: true,
    reason: 'demo_applied',
    ts_utc: new Date(now).toISOString(),
  }
}
