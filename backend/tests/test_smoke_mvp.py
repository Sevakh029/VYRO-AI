import json
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

import smoke_mvp  # noqa: E402

NOW = datetime.now(UTC)
SIGNALS = {"signal-a", "signal-b"}


def timestamp(offset_s: float = 0) -> str:
    return (NOW - timedelta(seconds=offset_s)).isoformat().replace("+00:00", "Z")


def intersection(signal_id: str) -> dict[str, object]:
    return {
        "signal_id": signal_id,
        "phase": 0,
        "time_in_phase_s": 1.0,
        "ts_utc": timestamp(),
        "schema_version": "0.2",
    }


def command(signal_id: str) -> dict[str, object]:
    return {
        "command_id": f"cmd-{signal_id}",
        "signal_id": signal_id,
        "phase": 0,
        "hold_s": 5.0,
        "reason": "acceptance",
        "ts_utc": timestamp(),
        "schema_version": "0.2",
    }


def ack(command_payload: dict[str, object], **updates: object) -> dict[str, object]:
    return {
        **command_payload,
        "applied": True,
        "reason": "applied",
        "ts_utc": timestamp(),
        **updates,
    }


def decision(signal_id: str) -> dict[str, object]:
    return {
        "topic": smoke_mvp.DECISION_TOPIC,
        "signal_id": signal_id,
        "timestamp": timestamp(),
        "ts_utc": timestamp(),
        "decisions": [{"action": {"phase": 0}}],
    }


def complete_evidence() -> dict[str, object]:
    evidence: dict[str, object] = {}
    topics = (
        smoke_mvp.VEHICLE_TOPIC,
        smoke_mvp.INTERSECTION_TOPIC,
        smoke_mvp.COMMAND_TOPIC,
        smoke_mvp.ACK_TOPIC,
    )
    vehicle = {
        "vehicle_id": "vehicle-1",
        "latitude": 40.1,
        "longitude": 44.4,
        "speed_mps": 5.0,
        "heading_deg": 0.0,
        "timestamp": timestamp(),
        "schema_version": "0.2",
    }
    for source in ("mqtt", "websocket"):
        smoke_mvp.record_event(evidence, source, smoke_mvp.VEHICLE_TOPIC, vehicle, now=NOW)
        for signal_id in SIGNALS:
            smoke_mvp.record_event(
                evidence,
                source,
                smoke_mvp.INTERSECTION_TOPIC,
                intersection(signal_id),
                now=NOW,
            )
            signal_command = command(signal_id)
            smoke_mvp.record_event(
                evidence, source, smoke_mvp.COMMAND_TOPIC, signal_command, now=NOW
            )
            smoke_mvp.record_event(
                evidence, source, smoke_mvp.ACK_TOPIC, ack(signal_command), now=NOW
            )
        for topic in topics:
            evidence.setdefault(f"{source}_topics", set()).add(topic)
    for signal_id in SIGNALS:
        smoke_mvp.record_event(
            evidence, "websocket", smoke_mvp.DECISION_TOPIC, decision(signal_id), now=NOW
        )
    evidence["websocket_topics"].add(smoke_mvp.DECISION_TOPIC)
    return evidence


def test_load_expected_signals_requires_known_ids(tmp_path: Path) -> None:
    path = tmp_path / "signals.json"
    path.write_text(json.dumps({"signals": [{"signal_id": "a"}, {"signal_id": "b"}]}))

    assert smoke_mvp.load_expected_signals(path) == {"a", "b"}


def test_full_coverage_requires_each_signal_on_both_transports() -> None:
    result = smoke_mvp.evaluate_live_evidence(complete_evidence(), SIGNALS)

    assert result["complete"] is True
    assert set(result["mqtt_applied_command_ids_by_signal"]) == SIGNALS
    assert set(result["websocket_applied_command_ids_by_signal"]) == SIGNALS
    assert set(result["cross_transport_applied_command_ids_by_signal"]) == SIGNALS
    assert (
        result["mqtt_applied_command_ids_by_signal"]
        == result["websocket_applied_command_ids_by_signal"]
        == result["cross_transport_applied_command_ids_by_signal"]
    )
    assert set(result["decision_signal_ids"]) == SIGNALS


def test_cross_transport_requires_same_command_and_applied_ack_ids() -> None:
    evidence = complete_evidence()
    websocket_command = command("signal-b")
    websocket_command["command_id"] = "websocket-only-command"
    evidence["websocket_commands"].pop("cmd-signal-b")
    evidence["websocket_acks"].pop("cmd-signal-b")
    evidence["websocket_commands"]["websocket-only-command"] = websocket_command
    evidence["websocket_acks"]["websocket-only-command"] = ack(websocket_command)

    result = smoke_mvp.evaluate_live_evidence(evidence, SIGNALS)

    assert result["complete"] is False
    assert result["missing"]["cross_transport_applied_command_ack"] == ["signal-b"]
    assert result["cross_transport_applied_command_ids_by_signal"] == {
        "signal-a": "cmd-signal-a"
    }


@pytest.mark.parametrize(
    ("field", "mqtt_value", "websocket_value"),
    [
        ("phase", 0, 1),
        ("hold_s", 5.0, 6.0),
    ],
)
def test_cross_transport_requires_identical_command_fields(
    field, mqtt_value, websocket_value
) -> None:
    evidence = complete_evidence()
    websocket_command = evidence["websocket_commands"]["cmd-signal-b"]
    websocket_command[field] = websocket_value
    evidence["websocket_acks"]["cmd-signal-b"][field] = websocket_value
    evidence["mqtt_commands"]["cmd-signal-b"][field] = mqtt_value
    evidence["mqtt_acks"]["cmd-signal-b"][field] = mqtt_value

    result = smoke_mvp.evaluate_live_evidence(evidence, SIGNALS)

    assert result["complete"] is False
    assert result["missing"]["cross_transport_applied_command_ack"] == ["signal-b"]


def test_partial_signal_acknowledgements_cannot_pass_full_coverage() -> None:
    evidence = complete_evidence()
    evidence["mqtt_commands"].pop("cmd-signal-b")
    evidence["mqtt_acks"].pop("cmd-signal-b")
    evidence["websocket_commands"].pop("cmd-signal-b")
    evidence["websocket_acks"].pop("cmd-signal-b")

    result = smoke_mvp.evaluate_live_evidence(evidence, SIGNALS)

    assert result["complete"] is False
    assert result["missing"]["mqtt_applied_command_ack"] == ["signal-b"]
    assert result["missing"]["websocket_applied_command_ack"] == ["signal-b"]


@pytest.mark.parametrize(
    "changes",
    [
        {"applied": False},
        {"signal_id": "other-signal"},
        {"phase": 1},
        {"hold_s": 99.0},
        {"command_id": "other-command"},
    ],
)
def test_rejected_or_unmatched_ack_does_not_cover_signal(changes) -> None:
    evidence = complete_evidence()
    command_payload = evidence["mqtt_commands"]["cmd-signal-a"]
    evidence["mqtt_acks"]["cmd-signal-a"] = ack(command_payload, **changes)

    result = smoke_mvp.evaluate_live_evidence(evidence, SIGNALS)

    assert result["complete"] is False
    assert result["missing"]["mqtt_applied_command_ack"] == ["signal-a"]


def test_stale_retained_and_malformed_messages_are_not_recorded() -> None:
    evidence: dict[str, object] = {}
    old_state = intersection("signal-a")
    old_state["ts_utc"] = timestamp(60)
    valid_command = command("signal-a")

    assert not smoke_mvp.record_event(
        evidence, "mqtt", smoke_mvp.INTERSECTION_TOPIC, old_state, now=NOW
    )
    assert not smoke_mvp.record_event(
        evidence,
        "mqtt",
        smoke_mvp.COMMAND_TOPIC,
        valid_command,
        now=NOW,
        retained=True,
    )
    assert not smoke_mvp.record_event(
        evidence,
        "websocket",
        smoke_mvp.ACK_TOPIC,
        {"command_id": "bad"},
        now=NOW,
    )
    assert evidence == {}


def test_retained_websocket_messages_cannot_satisfy_live_coverage() -> None:
    evidence: dict[str, object] = {}
    retained_state = intersection("signal-a")
    retained_state["retained"] = True

    assert not smoke_mvp.record_event(
        evidence,
        "websocket",
        smoke_mvp.INTERSECTION_TOPIC,
        retained_state,
        now=NOW,
    )
    assert evidence == {}


def test_non_object_payloads_cannot_satisfy_live_coverage() -> None:
    evidence: dict[str, object] = {}

    assert not smoke_mvp.record_event(
        evidence,
        "websocket",
        smoke_mvp.ACK_TOPIC,
        [],
        now=NOW,
    )
    assert evidence == {}


def test_fresh_but_pre_window_messages_cannot_satisfy_live_coverage() -> None:
    evidence: dict[str, object] = {}
    old_state = intersection("signal-a")
    old_state["ts_utc"] = timestamp(1)

    assert not smoke_mvp.record_event(
        evidence,
        "mqtt",
        smoke_mvp.INTERSECTION_TOPIC,
        old_state,
        now=NOW,
        not_before=NOW,
    )
    assert evidence == {}


def test_missing_decision_and_websocket_coverage_fail_independently() -> None:
    evidence = complete_evidence()
    evidence["websocket_decisions"].pop("signal-b")
    evidence["websocket_topics"].remove(smoke_mvp.INTERSECTION_TOPIC)

    result = smoke_mvp.evaluate_live_evidence(evidence, SIGNALS)

    assert result["complete"] is False
    assert result["missing"]["websocket_decisions"] == ["signal-b"]
    assert smoke_mvp.INTERSECTION_TOPIC in result["missing"]["websocket_topics"]


@pytest.mark.parametrize(
    "result",
    [
        {"complete": False, "missing": {"mqtt_applied_command_ack": ["signal-a"]}},
    ],
)
def test_live_result_requires_explicit_complete_marker(result) -> None:
    with pytest.raises(RuntimeError, match="incomplete"):
        smoke_mvp.validate_live_result(result)


def test_validate_live_result_requires_all_signals_in_both_sources() -> None:
    result = smoke_mvp.evaluate_live_evidence(complete_evidence(), SIGNALS)
    result["websocket_applied_command_ids_by_signal"] = {"signal-a": "cmd-signal-a"}

    with pytest.raises(RuntimeError, match="websocket_applied_command_ids_by_signal"):
        smoke_mvp.validate_live_result(result)
