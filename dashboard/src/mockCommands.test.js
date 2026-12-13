import { describe, expect, it } from 'vitest'
import { createMockAck, createMockCommand } from './mockCommands'
import { parseTopicMessage } from './types'

describe('mock command round trip', () => {
  it('emits schema-shaped, correlated command and acknowledgement messages', () => {
    const now = Date.parse('2026-12-03T10:00:00Z')
    const command = createMockCommand('signal-a', 0, now)
    const ack = createMockAck(command, now + 300)

    expect(parseTopicMessage(command)?.topic).toBe('vyro/v1/controller/command')
    expect(parseTopicMessage(ack)?.topic).toBe('vyro/v1/controller/ack')
    expect(ack.command_id).toBe(command.command_id)
    expect(ack.signal_id).toBe(command.signal_id)
    expect(ack.applied).toBe(true)
  })
})
