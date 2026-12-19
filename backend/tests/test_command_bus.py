from datetime import UTC, datetime
from threading import Event

import pytest
from pydantic import ValidationError
from vyro_backend.command_bus import (
    ACK_TOPIC,
    COMMAND_TOPIC,
    AcknowledgementHandler,
    CommandBus,
    MQTTCommandPublisher,
)
from vyro_backend.schemas import ControllerAck, SignalCommand


def _timeout_bus(publisher, timeout_s, statuses=None):
    # Observe the real timer callback, not an assumed thread scheduling delay.
    elapsed = Event()

    def observe(event):
        if statuses is not None:
            statuses.append(event)
        if event["status"] == "timeout":
            elapsed.set()

    return CommandBus(publisher, timeout_s=timeout_s, status_callback=observe), elapsed


def _applied(command):
    return ControllerAck(
        command_id=command.command_id, signal_id=command.signal_id,
        phase=command.phase, hold_s=command.hold_s, applied=True,
        reason="applied", ts_utc=datetime.now(UTC),
    )


def test_fast_ack_cannot_publish_terminal_status_twice():
    events = []

    def immediate(command):
        assert bus.acknowledge(_applied(command))

    bus = CommandBus(immediate, status_callback=lambda event: events.append(event["status"]))
    bus.publish("s", 0, 15, "pressure")
    assert events == ["pending", "applied"]


def test_reset_keeps_pending_until_ack_or_timeout(monkeypatch):
    import asyncio

    from vyro_backend import app

    bus = CommandBus(lambda command: None, timeout_s=5)
    monkeypatch.setattr(app, "acknowledgement_bus", bus)
    command = bus.publish("s", 0, 15, "pressure")
    try:
        asyncio.run(app.scenario(app.ScenarioRequest(action="reset")))
        assert bus.acknowledge(_applied(command))
        assert bus.statuses[command.command_id]["status"] == "applied"
    finally:
        bus.close()


def test_terminal_history_is_bounded_without_evicting_pending():
    bus = CommandBus(lambda command: None, timeout_s=5, history_limit=2)
    try:
        pending = bus.publish("s", 0, 15, "pressure")
        for _ in range(4):
            command = bus.publish("s", 0, 15, "pressure")
            assert bus.acknowledge(_applied(command))
        assert len(bus.acks) == len(bus._seen_ack_ids) == 2
        assert len(bus.statuses) == 3 and pending.command_id in bus.pending
        assert bus.acknowledge(_applied(pending))
        assert len(bus.statuses) == 2
    finally:
        bus.close()


def test_command_bus_publishes_batch_with_v11_ids_and_ack_cancels_fallback() -> None:
    published = []
    bus, elapsed = _timeout_bus(published.append, timeout_s=0.1)

    commands = bus.publish_batch(
        [
            {"signal_id": "signal-1", "phase": 2, "hold_s": 15.0, "reason": "pressure"},
            {"signal_id": "signal-2", "phase": 1, "hold_s": 15.0, "reason": "pressure"},
        ]
    )

    assert [command.signal_id for command in commands] == [
        "signal-1",
        "signal-2",
    ]
    assert all(command.command_id for command in commands)
    ack = ControllerAck(
        command_id=commands[0].command_id,
        signal_id="signal-1",
        phase=2,
        hold_s=15.0,
        applied=True,
        reason="applied",
        ts_utc=datetime.now(UTC),
    )
    assert bus.acknowledge(ack)
    assert elapsed.wait(1), "Missing timeout callback"
    assert bus.fallback_count == 1
    bus.close()


def test_command_bus_fallback_is_counted_when_ack_never_arrives() -> None:
    bus, elapsed = _timeout_bus(lambda command: None, timeout_s=0.01)

    bus.publish("signal-1", 2, 15.0, "pressure")
    assert elapsed.wait(1), "Missing timeout callback"

    assert bus.fallback_count == 1
    assert bus.status_snapshot() == {"pending_count": 0, "fallback_count": 1}
    bus.close()


def test_command_status_snapshot_tracks_pending_then_acknowledged_command() -> None:
    bus = CommandBus(lambda command: None, timeout_s=0.1)
    command = bus.publish("signal-1", 2, 15.0, "pressure")

    assert bus.status_snapshot() == {"pending_count": 1, "fallback_count": 0}
    ack = ControllerAck(
        command_id=command.command_id,
        signal_id=command.signal_id,
        phase=command.phase,
        hold_s=command.hold_s,
        applied=True,
        reason="applied",
        ts_utc=datetime.now(UTC),
    )
    assert bus.acknowledge(ack)
    assert bus.status_snapshot() == {"pending_count": 0, "fallback_count": 0}
    bus.close()


def test_successful_and_rejected_acknowledgements_are_recorded() -> None:
    published = []
    bus = CommandBus(published.append, timeout_s=0.1)
    applied = bus.publish("signal-1", 2, 15.0, "pressure")
    accepted = ControllerAck(
        command_id=applied.command_id,
        signal_id="signal-1",
        phase=2,
        hold_s=15.0,
        applied=True,
        reason="phase applied",
        ts_utc=datetime.now(UTC),
    )
    assert bus.acknowledge(accepted)
    assert bus.statuses[applied.command_id]["status"] == "applied"

    rejected_command = bus.publish("signal-2", 1, 10.0, "pressure")
    rejected = ControllerAck(
        command_id=rejected_command.command_id,
        signal_id="signal-2",
        phase=1,
        hold_s=10.0,
        applied=False,
        reason="invalid phase",
        ts_utc=datetime.now(UTC),
    )
    assert not bus.acknowledge(rejected)
    assert bus.statuses[rejected_command.command_id]["status"] == "rejected"
    bus.close()


def test_latency_observer_records_only_matching_applied_acknowledgements() -> None:
    latencies: list[float] = []
    bus = CommandBus(
        lambda command: None,
        latency_observer=latencies.append,
    )
    rejected_command = bus.publish("signal-1", 2, 15.0, "pressure")
    rejected = ControllerAck(
        command_id=rejected_command.command_id,
        signal_id=rejected_command.signal_id,
        phase=rejected_command.phase,
        hold_s=rejected_command.hold_s,
        applied=False,
        reason="rejected",
        ts_utc=datetime.now(UTC),
    )
    assert not bus.acknowledge(rejected)

    mismatched_command = bus.publish("signal-2", 1, 10.0, "pressure")
    mismatched = ControllerAck(
        command_id=mismatched_command.command_id,
        signal_id="other-signal",
        phase=mismatched_command.phase,
        hold_s=mismatched_command.hold_s,
        applied=True,
        reason="mismatch",
        ts_utc=datetime.now(UTC),
    )
    assert not bus.acknowledge(mismatched)
    assert latencies == []

    applied_command = bus.publish("signal-3", 0, 5.0, "pressure")
    applied = ControllerAck(
        command_id=applied_command.command_id,
        signal_id=applied_command.signal_id,
        phase=applied_command.phase,
        hold_s=applied_command.hold_s,
        applied=True,
        reason="applied",
        ts_utc=datetime.now(UTC),
    )
    assert bus.acknowledge(applied)
    assert len(latencies) == 1
    assert latencies[0] >= 0
    assert list(bus.latency_samples_s) == latencies
    bus.close()


def test_command_lifecycle_publishes_pending_and_terminal_status_events() -> None:
    statuses = []
    bus = CommandBus(lambda command: None, status_callback=statuses.append)

    command = bus.publish("signal-1", 2, 15.0, "pressure")
    ack = ControllerAck(
        command_id=command.command_id,
        signal_id=command.signal_id,
        phase=command.phase,
        hold_s=command.hold_s,
        applied=True,
        reason="phase applied",
        ts_utc=datetime.now(UTC),
    )
    assert bus.acknowledge(ack)

    assert [status["status"] for status in statuses] == ["pending", "applied"]
    assert all(status["command_id"] == command.command_id for status in statuses)
    assert all(status["signal_id"] == command.signal_id for status in statuses)
    assert all(status["schema_version"] == "0.2" for status in statuses)
    assert all(str(status["ts_utc"]).endswith("+00:00") for status in statuses)
    bus.close()


def test_unknown_acknowledgement_is_not_applied() -> None:
    bus = CommandBus(lambda command: None)
    ack = ControllerAck(
        command_id="unknown-command",
        signal_id="signal-1",
        phase=1,
        hold_s=15.0,
        applied=True,
        reason="applied",
        ts_utc=datetime.now(UTC),
    )

    assert bus.acknowledge(ack) is False
    assert bus.statuses["unknown-command"]["status"] == "unknown"
    bus.close()


def test_acknowledgement_handler_rejects_malformed_and_unknown_payloads() -> None:
    bus = CommandBus(lambda command: None)
    handler = AcknowledgementHandler(bus)

    assert handler.receive(ACK_TOPIC, b"{malformed") is False
    assert handler.receive(ACK_TOPIC, b'{"anything":"unused"}') is False
    assert handler.receive("vyro/v1/other", b"ignored") is True
    bus.close()


def test_mqtt_command_publisher_uses_agreed_topic_and_qos() -> None:
    class FakeBridge:
        def __init__(self) -> None:
            self.calls = []

        def publish(self, topic: str, payload: str, qos: int) -> object:
            self.calls.append((topic, payload, qos))
            return None

    bridge = FakeBridge()
    publisher = MQTTCommandPublisher(bridge)
    command = SignalCommand(
        command_id="command-1",
        signal_id="signal-1",
        phase=1,
        hold_s=15.0,
        reason="pressure",
        ts_utc=datetime.now(UTC),
    )

    publisher(command)

    assert bridge.calls[0][0] == COMMAND_TOPIC
    assert bridge.calls[0][2] == 1
    assert '"signal_id":"signal-1"' in bridge.calls[0][1]


def test_publication_failure_is_recorded_and_raised() -> None:
    def failing_publisher(command: SignalCommand) -> object:
        del command
        raise OSError("broker unavailable")

    bus = CommandBus(failing_publisher)
    with pytest.raises(OSError, match="broker unavailable"):
        bus.publish("signal-1", 1, 15.0, "pressure")

    status = next(iter(bus.statuses.values()))
    assert status["status"] == "publish_failed"
    bus.close()


def test_invalid_ack_model_payload_is_rejected() -> None:
    with pytest.raises(ValidationError):
        ControllerAck.model_validate(
            {
                "command_id": "command-1",
                "signal_id": "",
                "phase": -1,
                "hold_s": 0,
                "applied": True,
                "reason": "",
                "ts_utc": "2026-11-24T10:00:00",
            }
        )


def test_duplicate_acknowledgement_is_safe() -> None:
    bus = CommandBus(lambda command: None)
    command = bus.publish("signal-1", 1, 15, "pressure")
    ack = ControllerAck(
        command_id=command.command_id,
        signal_id="signal-1",
        phase=1,
        hold_s=15,
        applied=True,
        reason="applied",
        ts_utc=datetime.now(UTC),
    )
    assert bus.acknowledge(ack)
    assert bus.acknowledge(ack) is False
    assert bus.statuses[command.command_id]["status"] == "duplicate"
    bus.close()


def test_delayed_acknowledgement_after_timeout_is_recorded() -> None:
    bus, elapsed = _timeout_bus(lambda command: None, timeout_s=0.01)
    command = bus.publish("signal-1", 1, 15, "pressure")
    assert elapsed.wait(1), "Missing timeout callback"
    ack = ControllerAck(
        command_id=command.command_id,
        signal_id="signal-1",
        phase=1,
        hold_s=15,
        applied=True,
        reason="applied late",
        ts_utc=datetime.now(UTC),
    )
    assert bus.acknowledge(ack)
    assert bus.statuses[command.command_id]["status"] == "delayed_applied"
    bus.close()


@pytest.mark.parametrize(
    "changes",
    [
        {"signal_id": "other-signal"},
        {"phase": 0},
        {"hold_s": 14.0},
    ],
)
def test_mismatched_delayed_acknowledgement_is_not_applied(changes) -> None:
    bus, elapsed = _timeout_bus(lambda command: None, timeout_s=0.01)
    command = bus.publish("signal-1", 1, 15, "pressure")
    assert elapsed.wait(1), "Missing timeout callback"
    ack_fields = {
        "command_id": command.command_id,
        "signal_id": command.signal_id,
        "phase": command.phase,
        "hold_s": command.hold_s,
        "applied": True,
        "reason": "applied late",
        "ts_utc": datetime.now(UTC),
        **changes,
    }
    ack = ControllerAck(**ack_fields)

    assert bus.acknowledge(ack) is False
    assert bus.statuses[command.command_id]["status"] == "rejected"
    assert bus.statuses[command.command_id]["status"] != "delayed_applied"
    bus.close()


def test_valid_delayed_acknowledgement_is_counted_once() -> None:
    bus, elapsed = _timeout_bus(lambda command: None, timeout_s=0.01)
    command = bus.publish("signal-1", 1, 15, "pressure")
    assert elapsed.wait(1), "Missing timeout callback"
    ack = ControllerAck(
        command_id=command.command_id,
        signal_id=command.signal_id,
        phase=command.phase,
        hold_s=command.hold_s,
        applied=True,
        reason="applied late",
        ts_utc=datetime.now(UTC),
    )

    assert bus.acknowledge(ack) is True
    assert bus.acknowledge(ack) is False
    assert bus.statuses[command.command_id]["status"] == "duplicate"
    bus.close()


def test_timeout_status_includes_command_id_for_persistence() -> None:
    statuses = []
    bus, elapsed = _timeout_bus(lambda command: None, timeout_s=0.01, statuses=statuses)
    command = bus.publish("signal-1", 1, 15, "pressure")
    assert elapsed.wait(1), "Missing timeout callback"

    assert bus.statuses[command.command_id]["status"] == "timeout"
    assert statuses[-1]["command_id"] == command.command_id
    bus.close()


def test_publication_failure_status_is_published_without_acknowledgement() -> None:
    statuses = []

    def failing_publisher(command: SignalCommand) -> object:
        del command
        raise OSError("broker unavailable")

    bus = CommandBus(
        failing_publisher,
        timeout_s=0.1,
        status_callback=statuses.append,
    )
    with pytest.raises(OSError, match="broker unavailable"):
        bus.publish("signal-1", 1, 15, "pressure")

    assert statuses[-1]["status"] == "publish_failed"
    assert "command_id" in statuses[-1]
    assert all("ack" not in status for status in statuses)
    bus.close()


@pytest.mark.parametrize("changes", [{"signal_id":"other"},{"phase":2},{"hold_s":1}])
def test_wrong_ack_cannot_consume_pending_command(changes):
    bus = CommandBus(lambda command: None)
    try:
        cmd = bus.publish("one", 0, 10, "hold")
        correct = _applied(cmd)
        assert not bus.acknowledge(correct.model_copy(update=changes))
        assert cmd.command_id in bus.pending and cmd.command_id not in bus.acks
        assert bus.acknowledge(correct)
        assert not bus.pending and bus.acks[cmd.command_id] == correct
    finally:
        bus.close()


def test_wrong_ack_does_not_cancel_timeout():
    bus, elapsed = _timeout_bus(lambda command: None, timeout_s=0.1)
    try:
        cmd = bus.publish("one", 0, 10, "hold")
        assert not bus.acknowledge(_applied(cmd).model_copy(update={"phase": 7}))
        assert elapsed.wait(1)
        assert bus.fallback_count == 1
    finally:
        bus.close()


@pytest.mark.parametrize("field,value", [("phase", False), ("hold_s", True), ("applied","false")])
def test_ack_values_are_not_coerced(field,value):
    fields = dict(signal_id="one", command_id="cmd", phase=0, hold_s=1, applied=True,
                  reason="ok", ts_utc=datetime.now(UTC))
    fields[field] = value
    with pytest.raises(ValidationError):
        ControllerAck(**fields)
