import json
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

import pytest
from vyro_backend.schemas import (
    ControllerAck,
    IntersectionState,
    MetricsSnapshot,
    SignalCommand,
    VehicleState,
)

from sim.sumo_mqtt_bridge import (
    ACK_TOPIC,
    COMMAND_TOPIC,
    INTERSECTION_STATE_TOPIC,
    METRICS_TOPIC,
    NetworkProjection,
    SumoMqttBridge,
    load_network,
    validate_sumo_tool_versions,
)


class FakePublishResult:
    def __init__(self, rc: int = 0) -> None:
        self.rc = rc


class FakeMQTTClient:
    def __init__(self) -> None:
        self.published: list[tuple[str, str, int]] = []
        self.subscriptions: list[tuple[str, int]] = []
        self.publish_rc = 0

    def subscribe(self, topic: str, qos: int) -> None:
        self.subscriptions.append((topic, qos))

    def publish(self, topic: str, payload: str, qos: int) -> FakePublishResult:
        self.published.append((topic, payload, qos))
        return FakePublishResult(self.publish_rc)


class FakeVehicleAPI:
    def getIDList(self) -> tuple[str, ...]:
        return ("real-vehicle-1",)

    def getPosition(self, vehicle_id: str) -> tuple[float, float]:
        del vehicle_id
        return (500.0, 250.0)

    def getSpeed(self, vehicle_id: str) -> float:
        del vehicle_id
        return 12.5

    def getAngle(self, vehicle_id: str) -> float:
        del vehicle_id
        return 90.0

    def getRoadID(self, vehicle_id: str) -> str:
        del vehicle_id
        return "edge-1"


class FakeTraCI:
    vehicle = FakeVehicleAPI()


class FakeMetricsVehicleAPI:
    speeds = {"moving": 12.0, "stopped": 0.0}
    waiting = {"moving": 0.0, "stopped": 8.0}

    def getIDList(self) -> tuple[str, str]:
        return ("moving", "stopped")

    def getSpeed(self, vehicle_id: str) -> float:
        return self.speeds[vehicle_id]

    def getWaitingTime(self, vehicle_id: str) -> float:
        return self.waiting[vehicle_id]


class FakeMetricsTraCI:
    vehicle = FakeMetricsVehicleAPI()


class FakeLaneAPI:
    counts = {
        "approach_north_0": 2,
        "approach_north_1": 3,
        "approach_south_0": 4,
    }

    def getLastStepHaltingNumber(self, lane_id: str) -> int:
        return self.counts[lane_id] - 1

    def getLastStepVehicleNumber(self, lane_id: str) -> int:
        return self.counts[lane_id]


class FakeTrafficLightAPI:
    def __init__(self) -> None:
        self.phase = 0
        self.calls: list[tuple[str, int]] = []
        self.duration_calls: list[tuple[str, float]] = []
        self.program = "fixed-time"
        self.program_calls: list[tuple[str, str]] = []

    def getPhase(self, signal_id: str) -> int:
        del signal_id
        return self.phase

    def getSpentDuration(self, signal_id: str) -> float:
        del signal_id
        return 90.0

    def setPhase(self, signal_id: str, phase_id: int) -> None:
        self.calls.append((signal_id, phase_id))
        self.phase = phase_id

    def setPhaseDuration(self, signal_id: str, duration: float) -> None:
        self.duration_calls.append((signal_id, duration))

    def getProgram(self, signal_id: str) -> str:
        del signal_id
        return self.program

    def setProgram(self, signal_id: str, program_id: str) -> None:
        self.program_calls.append((signal_id, program_id))
        self.program = program_id


class FakePhaseTraCI:
    def __init__(self) -> None:
        self.trafficlight = FakeTrafficLightAPI()


def test_bridge_publishes_edge_id_with_vehicle_state() -> None:
        client = FakeMQTTClient()
        bridge = SumoMqttBridge(
            NetworkProjection(lambda x, y: (44.492, 40.206)),
            client,  # type: ignore[arg-type]
        )
        bridge.connected = True

        bridge.publish_positions(FakeTraCI())

        state = VehicleState.model_validate_json(client.published[0][1])
        assert state.edge_id == "edge-1"


class FakeIntersectionTraCI:
    lane = FakeLaneAPI()

    class TrafficLightAPI:
        def getPhase(self, signal_id: str) -> int:
            del signal_id
            return 2

        def getSpentDuration(self, signal_id: str) -> float:
            del signal_id
            return 15.5

    trafficlight = TrafficLightAPI()


class FakeReasonCode:
    def __init__(self, is_failure: bool) -> None:
        self.is_failure = is_failure


def test_network_position_is_converted_to_geographic_coordinates() -> None:
    projection = NetworkProjection(
        lambda x, y: (44 + x / 1000, 40 + y / 1000),
    )

    assert projection.position_to_latlon(492, 206) == pytest.approx((40.206, 44.492))


def test_installed_network_projection_maps_candidate_to_yerevan() -> None:
    network_file = (
        Path(__file__).parents[1]
        / "net"
        / "yerevan_v0.net.xml"
    )
    network = load_network(network_file)
    x, y = network.getEdges()[0].getShape()[0]

    longitude, latitude = network.convertXY2LonLat(x, y)

    assert 44.48 <= longitude <= 44.51
    assert 40.19 <= latitude <= 40.22


def test_installed_network_projection_converts_sumo_local_position_with_offset() -> None:
    network_file = Path(__file__).parents[1] / "net" / "yerevan_v0.net.xml"
    network = load_network(network_file)
    projection = NetworkProjection(network.convertXY2LonLat)

    latitude, longitude = projection.position_to_latlon(1013.74, 1353.343)

    assert latitude == pytest.approx(40.2075297, abs=1e-6)
    assert longitude == pytest.approx(44.4945618, abs=1e-6)


def test_advisory_requires_observed_congestion_and_retries_failed_publish():
    from vyro_backend.advisories import ADVISORY_TOPIC
    from vyro_backend.schemas import VehicleAdvisory

    client = FakeMQTTClient()
    bridge = SumoMqttBridge(
        NetworkProjection(lambda x, y: (44.492, 40.206)), client,
        approach_speeds={"edge-1": 30.0},
    )
    bridge.connected = True
    for tick, rc, expected in [(0, 0, 0), (9, 0, 0), (10, 1, 1), (11, 0, 2), (12, 0, 2)]:
        client.publish_rc = rc
        bridge.set_simulation_time(tick)
        bridge.publish_positions(FakeTraCI())
        rows = [p for p in client.published if p[0] == ADVISORY_TOPIC]
        assert len(rows) == expected
    alert = VehicleAdvisory.model_validate_json(rows[-1][1])
    assert rows[-1][2] == 1 and alert.vehicle_id == "real-vehicle-1"
    assert alert.advisory_type == "congestion" and "edge-1" in alert.message


def test_bridge_publishes_valid_vehicle_state_when_connected() -> None:
    client = FakeMQTTClient()
    bridge = SumoMqttBridge(
        NetworkProjection(lambda x, y: (44.492, 40.206)),
        client,  # type: ignore[arg-type]
    )
    bridge.connected = True

    published = bridge.publish_positions(
        FakeTraCI(),
        timestamp=datetime(2026, 11, 24, 12, tzinfo=UTC),
    )

    assert published == 1
    topic, payload, qos = client.published[0]
    state = VehicleState.model_validate_json(payload)
    assert topic == "vyro/v1/vehicle/state"
    assert qos == 1
    assert state.vehicle_id == "real-vehicle-1"
    assert state.speed_mps == 12.5
    assert state.heading_deg == 90


def test_bridge_skips_publish_when_disconnected() -> None:
    client = FakeMQTTClient()
    bridge = SumoMqttBridge(
        NetworkProjection(lambda x, y: (44.492, 40.206)),
        client,  # type: ignore[arg-type]
    )

    assert bridge.publish_positions(FakeTraCI()) == 0
    assert client.published == []


def test_bridge_loads_default_signals_configuration() -> None:
    bridge = SumoMqttBridge(
        NetworkProjection(lambda x, y: (44.492, 40.206)),
        FakeMQTTClient(),  # type: ignore[arg-type]
    )

    assert bridge.signals["11144080253"] == (0, 1, 2)


def test_bridge_reports_missing_signals_configuration(tmp_path: Path) -> None:
    missing_signals_file = tmp_path / "missing-signals.json"

    with pytest.raises(FileNotFoundError, match="Signals configuration does not exist"):
        SumoMqttBridge(
            NetworkProjection(lambda x, y: (44.492, 40.206)),
            FakeMQTTClient(),  # type: ignore[arg-type]
            signals_file=missing_signals_file,
        )


def test_bridge_publishes_rolling_metrics_snapshot() -> None:
    client = FakeMQTTClient()
    bridge = SumoMqttBridge(
        NetworkProjection(lambda x, y: (44.492, 40.206)),
        client,  # type: ignore[arg-type]
    )
    bridge.connected = True
    timestamp = datetime(2026, 11, 24, 12, tzinfo=UTC)

    assert bridge.publish_metrics(FakeMetricsTraCI(), timestamp) == 1

    topic, payload, qos = client.published[0]
    snapshot = MetricsSnapshot.model_validate_json(payload)
    assert topic == METRICS_TOPIC
    assert qos == 1
    assert snapshot.vehicle_count == 2
    assert snapshot.mean_speed_mps == 6.0
    assert snapshot.stopped_vehicle_count == 1
    assert snapshot.mean_waiting_time_s == 4.0
    assert snapshot.timestamp == timestamp


def test_paho_v2_connect_callback_sets_connection_state() -> None:
    client = FakeMQTTClient()
    bridge = SumoMqttBridge(
        NetworkProjection(lambda x, y: (44.492, 40.206)),
        client,  # type: ignore[arg-type]
    )

    bridge.on_connect(client, None, None, FakeReasonCode(False), None)  # type: ignore[arg-type]

    assert bridge.connected is True
    assert bridge._active_callbacks == {}
    bridge.wait_until_connected(timeout=0)


def test_callback_tracking_clears_active_operation_after_exit() -> None:
    bridge = SumoMqttBridge(
        NetworkProjection(lambda x, y: (44.492, 40.206)),
        FakeMQTTClient(),  # type: ignore[arg-type]
    )

    with pytest.raises(RuntimeError, match="callback failed"):
        with bridge._track_callback("message"):
            assert [name for name, _ in bridge._active_callbacks.values()] == [
                "message"
            ]
            raise RuntimeError("callback failed")

    assert bridge._active_callbacks == {}


def test_paho_v2_failed_connect_callback_keeps_bridge_disconnected() -> None:
    bridge = SumoMqttBridge(
        NetworkProjection(lambda x, y: (44.492, 40.206)),
        FakeMQTTClient(),  # type: ignore[arg-type]
    )

    bridge.on_connect(None, None, None, FakeReasonCode(True), None)  # type: ignore[arg-type]

    assert bridge.connected is False
    with pytest.raises(ConnectionError, match="broker rejected"):
        bridge.wait_until_connected(timeout=0)


def test_bridge_times_out_when_mqtt_never_connects() -> None:
    bridge = SumoMqttBridge(
        NetworkProjection(lambda x, y: (44.492, 40.206)),
        FakeMQTTClient(),  # type: ignore[arg-type]
    )

    with pytest.raises(TimeoutError, match="Timed out"):
        bridge.wait_until_connected(timeout=0)


def test_paho_disconnect_callback_clears_connected_state() -> None:
    bridge = SumoMqttBridge(
        NetworkProjection(lambda x, y: (44.492, 40.206)),
        FakeMQTTClient(),  # type: ignore[arg-type]
    )
    bridge.on_connect(None, None, None, FakeReasonCode(False), None)  # type: ignore[arg-type]

    bridge.on_disconnect(None, None, None, None, None)  # type: ignore[arg-type]

    assert bridge.connected is False


def test_bridge_counts_only_successful_mqtt_publish_results() -> None:
    client = FakeMQTTClient()
    client.publish_rc = 4
    bridge = SumoMqttBridge(
        NetworkProjection(lambda x, y: (44.492, 40.206)),
        client,  # type: ignore[arg-type]
    )
    bridge.connected = True

    assert bridge.publish_positions(FakeTraCI()) == 0
    assert len(client.published) == 1


def test_bridge_publishes_intersection_state_with_per_approach_detector_counts(
    tmp_path: Path,
) -> None:
    signals_file = tmp_path / "signals.json"
    signals_file.write_text(
        '[{"signal_id":"signal-1","valid_phase_indices":[0,1,2],'
        '"approaches":["approach_north","approach_south"],'
        '"lanes":["approach_north_0","approach_north_1","approach_south_0"]}]',
        encoding="utf-8",
    )
    client = FakeMQTTClient()
    bridge = SumoMqttBridge(
        NetworkProjection(lambda x, y: (44.492, 40.206)),
        client,  # type: ignore[arg-type]
        signals_file=signals_file,
    )
    bridge.connected = True
    timestamp = datetime(2026, 11, 24, 12, tzinfo=UTC)

    assert bridge.publish_intersection_states(FakeIntersectionTraCI(), timestamp) == 1

    topic, payload, qos = client.published[0]
    state = IntersectionState.model_validate_json(payload)
    assert topic == INTERSECTION_STATE_TOPIC
    assert qos == 1
    assert state.intersection_id == "signal-1"
    assert state.phase_id == 2
    assert state.time_in_phase_s == 15.5
    assert state.detector_counts == {"approach_north": 5, "approach_south": 4}
    from vyro_backend.adapters import intersection_to_state
    from vyro_controller.estimator import estimate_state

    assert estimate_state(intersection_to_state(state)).detector_counts == {
        "approach_north_0": 1, "approach_north_1": 2, "approach_south_0": 3,
    }
    assert state.timestamp == timestamp


def test_bridge_skips_intersection_publish_when_disconnected(tmp_path: Path) -> None:
    signals_file = tmp_path / "signals.json"
    signals_file.write_text(
        '[{"signal_id":"signal-1","valid_phase_indices":[0],'
        '"lanes":["approach_north_0"]}]',
        encoding="utf-8",
    )
    client = FakeMQTTClient()
    bridge = SumoMqttBridge(
        NetworkProjection(lambda x, y: (44.492, 40.206)),
        client,  # type: ignore[arg-type]
        signals_file=signals_file,
    )

    assert bridge.publish_intersection_states(FakeIntersectionTraCI()) == 0
    assert client.published == []


def test_bridge_rejects_invalid_phase_without_changing_traci(tmp_path: Path) -> None:
    signals_file = tmp_path / "signals.json"
    signals_file.write_text(
        '[{"signal_id":"signal-1","valid_phase_indices":[0,1]}]',
        encoding="utf-8",
    )
    client = FakeMQTTClient()
    bridge = SumoMqttBridge(
        NetworkProjection(lambda x, y: (44.492, 40.206)),
        client,  # type: ignore[arg-type]
        signals_file=signals_file,
    )
    bridge.connected = True
    traci = FakePhaseTraCI()
    traci.trafficlight.phase = 1
    command = SignalCommand(
        signal_id="signal-1",
        phase=99,
        hold_s=15.0,
        reason="pressure",
        ts_utc=datetime(2026, 11, 24, 12, tzinfo=UTC),
        command_id="command-1",
    )

    result = bridge.apply_phase_command(traci, command)

    assert traci.trafficlight.calls == []
    assert traci.trafficlight.getPhase("signal-1") == 1
    assert result["applied"] is False
    assert "invalid phase index 99" in result["reason"]
    topic, payload, qos = client.published[-1]
    ack = ControllerAck.model_validate_json(payload)
    assert topic == ACK_TOPIC
    assert qos == 1
    assert ack.applied is False
    assert ack.command_id == "command-1"


def test_bridge_applies_valid_phase(tmp_path: Path) -> None:
    signals_file = tmp_path / "signals.json"
    signals_file.write_text(
        '[{"signal_id":"signal-1","valid_phase_indices":[0,1]}]',
        encoding="utf-8",
    )
    bridge = SumoMqttBridge(
        NetworkProjection(lambda x, y: (44.492, 40.206)),
        FakeMQTTClient(),  # type: ignore[arg-type]
        signals_file=signals_file,
    )
    traci = FakePhaseTraCI()
    command = {
        "command_id": "command-1",
        "signal_id": "signal-1",
        "phase": 1,
        "hold_s": 15.0,
        "reason": "pressure",
        "ts_utc": "2026-11-24T12:00:00Z",
    }

    result = bridge.apply_phase_command(traci, command)

    assert result["applied"] is True
    assert traci.trafficlight.calls == [("signal-1", 1)]
    assert traci.trafficlight.duration_calls == [("signal-1", 15.0)]


def test_bridge_rejects_unsafe_direct_green_to_green_transition(
    tmp_path: Path,
) -> None:
    signals_file = tmp_path / "signals.json"
    signals_file.write_text(
        json.dumps(
            [
                {
                    "signal_id": "signal-1",
                    "valid_phase_indices": [0, 3],
                    "lanes": ["north_0", "east_0"],
                    "phase_detectors": {"0": ["north"], "3": ["east"]},
                    "phases": [
                        {"index": 0, "state": "G", "duration_s": 30, "min_green_s": 5},
                        {"index": 1, "state": "y", "duration_s": 2},
                        {"index": 2, "state": "r", "duration_s": 1},
                        {"index": 3, "state": "g", "duration_s": 30, "min_green_s": 5},
                        {"index": 4, "state": "y", "duration_s": 2},
                        {"index": 5, "state": "r", "duration_s": 1},
                    ],
                }
            ]
        ),
        encoding="utf-8",
    )
    bridge = SumoMqttBridge(
        NetworkProjection(lambda x, y: (44.492, 40.206)),
        FakeMQTTClient(),  # type: ignore[arg-type]
        signals_file=signals_file,
    )
    traci = FakePhaseTraCI()
    command = SignalCommand(
        command_id="unsafe-transition",
        signal_id="signal-1",
        phase=3,
        hold_s=5,
        reason="test",
        ts_utc=datetime(2026, 11, 24, 12, tzinfo=UTC),
    )

    result = bridge.apply_phase_command(traci, command)

    assert result["applied"] is False
    assert "phase transition is not configured" in result["reason"]
    assert traci.trafficlight.calls == []


def test_bridge_does_not_restart_the_current_phase(tmp_path: Path) -> None:
    signals_file = tmp_path / "signals.json"
    signals_file.write_text(
        '[{"signal_id":"signal-1","valid_phase_indices":[0]}]',
        encoding="utf-8",
    )
    bridge = SumoMqttBridge(
        NetworkProjection(lambda x, y: (44.492, 40.206)),
        FakeMQTTClient(),  # type: ignore[arg-type]
        signals_file=signals_file,
    )
    traci = FakePhaseTraCI()
    command = {
        "command_id": "command-hold",
        "signal_id": "signal-1",
        "phase": 0,
        "hold_s": 15.0,
        "reason": "hold current phase",
        "ts_utc": "2026-11-24T12:00:00Z",
        "schema_version": "0.2",
    }

    result = bridge.apply_phase_command(traci, command)

    assert result["applied"] is True
    assert traci.trafficlight.calls == []


def test_bridge_reverts_to_fixed_time_after_broker_stops(
    tmp_path: Path,
) -> None:
    signals_file = tmp_path / "signals.json"
    signals_file.write_text(
        '[{"signal_id":"signal-1","valid_phase_indices":[0,1]}]',
        encoding="utf-8",
    )
    client = FakeMQTTClient()
    bridge = SumoMqttBridge(
        NetworkProjection(lambda x, y: (44.492, 40.206)),
        client,  # type: ignore[arg-type]
        signals_file=signals_file,
        command_timeout_seconds=5,
        clock=lambda: 100.0,
    )
    traci = FakePhaseTraCI()
    bridge.set_traci(traci)
    bridge.connected = True
    command = SignalCommand(
        signal_id="signal-1",
        phase=1,
        hold_s=5.0,
        reason="test",
        ts_utc=datetime(2026, 11, 24, 12, tzinfo=UTC),
        command_id="command-1",
    )

    assert bridge.apply_phase_command(traci, command)["applied"] is True
    assert bridge.enforce_command_timeouts(now=104.9) == ()
    invalid_command = command.model_copy(update={"phase": 99})
    assert bridge.apply_phase_command(traci, invalid_command)["applied"] is False

    bridge.on_disconnect(None, None, None, None, None)  # type: ignore[arg-type]

    assert bridge.connected is False
    assert bridge.enforce_command_timeouts(now=105.1) == ("signal-1",)
    assert traci.trafficlight.program_calls == [("signal-1", "fixed-time")]
    assert bridge.enforce_command_timeouts(now=110) == ()
    assert bridge.fallback_count == 1
    assert traci.trafficlight.program_calls == [("signal-1", "fixed-time")]


@pytest.mark.parametrize(
    ("phase_id", "expected_applied", "expected_phase", "expected_reason"),
    [
        (1, True, 1, "phase applied"),
        (99, False, 0, "invalid phase index 99"),
    ],
)
def test_bridge_processes_mqtt_phase_commands_and_publishes_ack(
    tmp_path: Path,
    phase_id: int,
    expected_applied: bool,
    expected_phase: int,
    expected_reason: str,
) -> None:
    signals_file = tmp_path / "signals.json"
    signals_file.write_text(
        '[{"signal_id":"signal-1","valid_phase_indices":[0,1]}]',
        encoding="utf-8",
    )
    client = FakeMQTTClient()
    bridge = SumoMqttBridge(
        NetworkProjection(lambda x, y: (44.492, 40.206)),
        client,  # type: ignore[arg-type]
        signals_file=signals_file,
    )
    traci = FakePhaseTraCI()
    bridge.set_traci(traci)
    bridge.on_connect(client, None, None, FakeReasonCode(False), None)  # type: ignore[arg-type]
    command = SignalCommand(
        signal_id="signal-1",
        phase=phase_id,
        hold_s=15.0,
        reason="queue_pressure",
        ts_utc=datetime(2026, 11, 24, 12, tzinfo=UTC),
        command_id="command-1",
    )
    bridge.on_message(
        client,
        None,
        SimpleNamespace(topic=COMMAND_TOPIC, payload=command.model_dump_json().encode()),
    )

    assert bridge.process_pending_commands() == 1

    assert client.subscriptions == [(COMMAND_TOPIC, 1)]
    assert traci.trafficlight.calls == (
        [("signal-1", phase_id)] if expected_applied else []
    )
    assert traci.trafficlight.getPhase("signal-1") == expected_phase
    topic, payload, qos = client.published[-1]
    ack = ControllerAck.model_validate_json(payload)
    assert topic == ACK_TOPIC
    assert qos == 1
    assert ack.command_id == "command-1"
    assert ack.signal_id == "signal-1"
    assert ack.phase == phase_id
    assert ack.hold_s == 15.0
    assert ack.applied is expected_applied
    assert expected_reason in ack.reason


def test_bridge_processes_only_the_queue_snapshot_for_each_tick(
    tmp_path: Path,
) -> None:
    signals_file = tmp_path / "signals.json"
    signals_file.write_text(
        '[{"signal_id":"signal-1","valid_phase_indices":[0,1]}]',
        encoding="utf-8",
    )
    client = FakeMQTTClient()
    bridge = SumoMqttBridge(
        NetworkProjection(lambda x, y: (44.492, 40.206)),
        client,  # type: ignore[arg-type]
        signals_file=signals_file,
    )
    traci = FakePhaseTraCI()
    bridge.set_traci(traci)
    bridge.on_connect(client, None, None, FakeReasonCode(False), None)  # type: ignore[arg-type]
    commands = [
        SignalCommand(
            signal_id="signal-1",
            phase=phase,
            hold_s=15.0,
            reason="queue_pressure",
            ts_utc=datetime(2026, 11, 24, 12, tzinfo=UTC),
            command_id=f"command-{phase}",
        )
        for phase in (1, 0)
    ]
    for command in commands[:1]:
        bridge.on_message(
            client,
            None,
            SimpleNamespace(
                topic=COMMAND_TOPIC,
                payload=command.model_dump_json().encode(),
            ),
        )

    original_apply = bridge.apply_phase_command
    enqueued = False

    def enqueue_during_apply(*args: object, **kwargs: object) -> dict[str, object]:
        nonlocal enqueued
        result = original_apply(*args, **kwargs)  # type: ignore[arg-type]
        if not enqueued:
            enqueued = True
            bridge.on_message(
                client,
                None,
                SimpleNamespace(
                    topic=COMMAND_TOPIC,
                    payload=commands[1].model_dump_json().encode(),
                ),
            )
        return result

    bridge.apply_phase_command = enqueue_during_apply  # type: ignore[method-assign]

    assert bridge.process_pending_commands() == 1
    assert bridge.pending_command_count == 1
    assert bridge.process_pending_commands() == 1
    assert bridge.pending_command_count == 0
    acknowledgments = [
        ControllerAck.model_validate_json(payload)
        for topic, payload, _ in client.published
        if topic == ACK_TOPIC
    ]
    assert [ack.command_id for ack in acknowledgments] == [
        "command-1",
        "command-0",
    ]


def test_sumo_binary_and_python_tool_versions_must_match(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setattr(
        "sim.sumo_mqtt_bridge.subprocess.run",
        lambda *args, **kwargs: SimpleNamespace(stdout="Eclipse SUMO sumo 1.28.0\n"),
    )

    assert validate_sumo_tool_versions(
        Path("sumo"),
        SimpleNamespace(__version__="1.28.0"),
        SimpleNamespace(__version__="1.28.0"),
    ) == "1.28.0"
    with pytest.raises(RuntimeError, match="SUMO tool version mismatch"):
        validate_sumo_tool_versions(
            Path("sumo"),
            SimpleNamespace(__version__="1.28.0"),
            SimpleNamespace(__version__="1.25.0"),
        )
    with pytest.raises(RuntimeError, match="SUMO tool version mismatch"):
        validate_sumo_tool_versions(
            Path("sumo"),
            SimpleNamespace(__version__="1.25.0"),
            SimpleNamespace(__version__="1.28.0"),
        )

    tools = tmp_path / "tools"
    traci_package = tools / "traci"
    sumolib_package = tools / "sumolib"
    traci_package.mkdir(parents=True)
    sumolib_package.mkdir()
    assert validate_sumo_tool_versions(
        Path("sumo"),
        SimpleNamespace(
            __version__="0.0.0",
            __file__=str(traci_package / "__init__.py"),
        ),
        SimpleNamespace(
            __version__="1.28.0",
            __file__=str(sumolib_package / "__init__.py"),
        ),
    ) == "1.28.0"
    with pytest.raises(RuntimeError, match="SUMO tool version mismatch"):
        validate_sumo_tool_versions(
            Path("sumo"),
            SimpleNamespace(__version__="0.0.0"),
            SimpleNamespace(__version__="1.28.0"),
        )


def test_sumo_tool_versions_use_distribution_metadata_when_missing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "sim.sumo_mqtt_bridge.subprocess.run",
        lambda *args, **kwargs: SimpleNamespace(stdout="Eclipse SUMO sumo 1.28.0\n"),
    )
    versions = {"traci": "1.28.0", "sumolib": "1.28.0"}
    monkeypatch.setattr(
        "sim.sumo_mqtt_bridge.package_version",
        lambda distribution: versions[distribution],
    )

    assert validate_sumo_tool_versions(
        Path("sumo"),
        SimpleNamespace(),
        SimpleNamespace(),
    ) == "1.28.0"

    versions["traci"] = "1.25.0"
    with pytest.raises(RuntimeError, match="SUMO tool version mismatch"):
        validate_sumo_tool_versions(
            Path("sumo"),
            SimpleNamespace(),
            SimpleNamespace(),
        )


def test_approach_alerts_use_sim_time_and_preserve_missing_observations() -> None:
    client = FakeMQTTClient()
    bridge = SumoMqttBridge(
        NetworkProjection(lambda x, y: (44.492, 40.206)), client,
        seed=102, scenario_label="normal", approach_speeds={"edge": 10},
    )
    bridge.connected = True
    for tick, speed, active in [(0, 4, False), (9, 4, False), (10, 5, True),
                                (11, None, True), (12, 5.8, True), (13, 6, False)]:
        bridge.set_simulation_time(tick)
        bridge.update_congestion({} if speed is None else {"edge": [speed]})
        assert bridge.publish_metrics(FakeMetricsTraCI()) == 1
        snapshot = MetricsSnapshot.model_validate_json(client.published[-1][1])
        assert snapshot.seed == 102 and snapshot.scenario_label == "normal"
        assert snapshot.congested_approaches == (["edge"] if active else [])
        assert snapshot.observed_approaches == ([] if speed is None else ["edge"])


def test_commands_and_timeouts_take_effect_before_advancing_simulation():
    from sim.sumo_mqtt_bridge import advance_controlled_step

    calls = []
    bridge = SimpleNamespace(
        pending_command_count=1,
        process_pending_commands=lambda: calls.append("apply"),
        enforce_command_timeouts=lambda: calls.append("fallback") or (),
        set_active_operation=lambda _: None,
    )
    traci = SimpleNamespace(simulationStep=lambda: calls.append("advance"))
    assert advance_controlled_step(bridge, traci, 5)[0] == 1
    assert calls == ["apply", "fallback", "advance"]


def test_signal_batch_requires_each_id_and_preserves_invalid_payloads():
    from collections import deque
    from threading import Condition

    def command(signal):
        return SignalCommand(
            command_id=f"hold-{signal}", signal_id=signal, phase=0, hold_s=5,
            reason="hold", ts_utc=datetime.now(UTC)
        ).model_dump_json(by_alias=True).encode()

    queue = deque([command("a"), command("a"), b"bad"])
    bridge = SimpleNamespace(
        connected=True,
        signal_approach_lanes={"a": {}, "b": {}},
        _pending_commands_lock=Condition(),
        _pending_commands=queue,
    )
    assert not SumoMqttBridge.wait_for_signal_batch(bridge, 0.001)
    queue.append(command("b"))
    assert SumoMqttBridge.wait_for_signal_batch(bridge, 0)
    assert len(queue) == 4
    bridge.connected = False
    assert not SumoMqttBridge.wait_for_signal_batch(bridge, 0)


@pytest.mark.parametrize("phase,elapsed,hold", [
    (0,1,5), (0,100,21), (1,1,1), (2,1,1),
])
def test_duration_rejected_before_traci_mutation(phase,elapsed,hold):
    bridge = SumoMqttBridge(NetworkProjection(lambda x, y: (44.492, 40.206)), FakeMQTTClient())
    api = FakePhaseTraCI()
    api.trafficlight.phase = phase
    api.trafficlight.getSpentDuration = lambda _: elapsed
    cmd = SignalCommand(signal_id="11144080253", command_id="short", phase=phase, hold_s=hold,
                        ts_utc=datetime.now(UTC),reason="test")
    assert not bridge.apply_phase_command(api,cmd)["applied"]
    assert not api.trafficlight.calls and not api.trafficlight.duration_calls


def test_stale_and_duplicate_commands_cannot_reset_fallback():
    from datetime import timedelta

    bridge = SumoMqttBridge(NetworkProjection(lambda x, y: (44.492, 40.206)), FakeMQTTClient(),
                            command_timeout_seconds=5)
    api = FakePhaseTraCI()
    now = datetime.now(UTC)
    cmd = SignalCommand(signal_id="11144080253",command_id="one",phase=0,hold_s=5,
                        ts_utc=now,reason="test")
    assert not bridge.apply_phase_command(api,cmd,now+timedelta(seconds=5))["applied"]
    assert bridge.apply_phase_command(api,cmd,now)["applied"]
    applied = dict(bridge._last_valid_command_at)
    assert not bridge.apply_phase_command(api,cmd,now)["applied"]
    older = cmd.model_copy(update={"command_id":"delayed","ts_utc":now-timedelta(seconds=1)})
    assert not bridge.apply_phase_command(api,older,now)["applied"]
    assert bridge._last_valid_command_at == applied
    assert len(api.trafficlight.duration_calls)==1
