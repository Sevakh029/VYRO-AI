from datetime import UTC, datetime, timedelta

from vyro_backend.in_memory_state import InMemoryTrafficState
from vyro_backend.orchestrator import BackendOrchestrator
from vyro_backend.schemas import IntersectionState
from vyro_controller.safety import signal_safety_from_dict
from vyro_controller.state import Action, SystemState
from vyro_controller.timing_model import DecisionTreeQueueModel
from vyro_controller.types import Action as ControllerAction


class FakePublisher:
    def __init__(self) -> None:
        self.commands = []

    def publish(self, signal_id, phase, hold_s, reason):
        command = type("PublishedCommand", (), {
            "signal_id": signal_id,
            "phase": phase,
            "hold_s": hold_s,
            "reason": reason,
        })()
        self.commands.append(command)
        return command


def safety_configs(*signal_ids: str) -> dict:
    result = {}
    for signal_id in signal_ids or ("signal-1", "signal-2"):
        result[signal_id] = signal_safety_from_dict(
            {
                "signal_id": signal_id,
                "phases": [
                    {
                        "phase": 0,
                        "kind": "green",
                        "minimum_green_s": 5,
                        "yellow_s": 0,
                        "all_red_s": 0,
                    },
                    {
                        "phase": 1,
                        "kind": "yellow",
                        "minimum_green_s": 4,
                        "yellow_s": 4,
                        "all_red_s": 0,
                    },
                    {
                        "phase": 2,
                        "kind": "all_red",
                        "minimum_green_s": 5,
                        "yellow_s": 0,
                        "all_red_s": 5,
                    },
                ],
                "yellow_phase": 1,
                "all_red_phase": 2,
                "max_wait_s": 120,
            }
        )
    return result


def add_intersection(state, timestamp=None):
    state.receive_intersection(
        IntersectionState(
            intersection_id="signal-1",
            phase_id=1,
            time_in_phase_s=12,
            timestamp=timestamp or datetime.now(UTC),
        )
    )


def test_successful_tick_publishes_stub_action() -> None:
    state = InMemoryTrafficState()
    add_intersection(state)
    publisher = FakePublisher()
    orchestrator = BackendOrchestrator(
        state,
        publisher,
        signal_configs=safety_configs("signal-1"),
    )

    commands = orchestrator.tick_once()

    assert len(commands) == 1
    assert publisher.commands[0].signal_id == "signal-1"
    assert publisher.commands[0].phase == 2


def test_missing_and_stale_state_are_skipped() -> None:
    state = InMemoryTrafficState()
    publisher = FakePublisher()
    controller_calls: list[SystemState] = []
    orchestrator = BackendOrchestrator(
        state,
        publisher,
        controller=lambda system_state: controller_calls.append(system_state) or [],
    )
    assert orchestrator.tick() == []

    now = datetime.now(UTC)
    for timestamp in (
        now - timedelta(seconds=20),
        now + timedelta(seconds=1),
    ):
        add_intersection(state, timestamp)
        assert orchestrator.tick() == []

    assert controller_calls == []
    assert publisher.commands == []


def test_empty_action_list_is_handled() -> None:
    state = InMemoryTrafficState()
    add_intersection(state)
    orchestrator = BackendOrchestrator(
        state,
        FakePublisher(),
        controller=lambda system_state: [],
    )

    assert orchestrator.tick() == []


def test_multiple_signal_actions_are_published() -> None:
    state = InMemoryTrafficState()
    timestamp = datetime.now(UTC)
    for signal_id in ("signal-1", "signal-2"):
        state.receive_intersection(
            IntersectionState(
                intersection_id=signal_id,
                phase_id=1,
                time_in_phase_s=10,
                timestamp=timestamp,
            )
        )
    publisher = FakePublisher()
    orchestrator = BackendOrchestrator(
        state,
        publisher,
        signal_configs=safety_configs("signal-1", "signal-2"),
        controller=lambda system_state: [
            Action(
                intersection_id=system_state.intersection_id,
                phase_id=2,
                reason="pressure",
                timestamp=timestamp,
            )
        ],
    )

    commands = orchestrator.tick()

    assert len(commands) == 2
    assert {command.signal_id for command in commands} == {"signal-1", "signal-2"}


def test_controller_action_is_published_with_its_hold_duration() -> None:
    state = InMemoryTrafficState()
    add_intersection(state)
    publisher = FakePublisher()
    orchestrator = BackendOrchestrator(
        state,
        publisher,
        signal_configs=safety_configs("signal-1"),
        controller=lambda system_state: [
            ControllerAction(
                signal_id=system_state.intersection_id,
                phase=2,
                hold_s=12.0,
                reason="pressure",
            )
        ],
    )

    commands = orchestrator.tick()

    assert len(commands) == 1
    assert publisher.commands[0].signal_id == "signal-1"
    assert publisher.commands[0].phase == 2
    assert publisher.commands[0].hold_s == 12.0


def test_default_controller_runs_real_decide_for_one_configured_signal(monkeypatch) -> None:
    state = InMemoryTrafficState()
    state.receive_intersection(
        IntersectionState(
            intersection_id="signal-1",
            phase_id=0,
            time_in_phase_s=30,
            detector_counts={"north": 1, "east": 8},
            timestamp=datetime.now(UTC),
        )
    )
    publisher = FakePublisher()
    logged = []
    broadcast = []
    config = signal_safety_from_dict(
        {
            "signal_id": "signal-1",
            "phases": [
                {"phase": 0, "kind": "green", "minimum_green_s": 10, "yellow_s": 4, "all_red_s": 5},
                {"phase": 1, "kind": "green", "minimum_green_s": 10, "yellow_s": 4, "all_red_s": 5},
                {"phase": 2, "kind": "yellow", "minimum_green_s": 4, "yellow_s": 4, "all_red_s": 0},
                {
                    "phase": 3,
                    "kind": "all_red",
                    "minimum_green_s": 5,
                    "yellow_s": 0,
                    "all_red_s": 5,
                },
            ],
            "yellow_phase": 2,
            "all_red_phase": 3,
            "max_wait_s": 120,
        }
    )
    calls = []

    def fake_decide(state, pressure_configs, *, timing_model=None):
        calls.append((state, pressure_configs, timing_model))
        return [
            Action(
                intersection_id="signal-1",
                phase_id=2,
                reason="queue_pressure",
                timestamp=state.timestamp,
            )
        ]

    monkeypatch.setattr("vyro_backend.orchestrator.decide", fake_decide)
    orchestrator = BackendOrchestrator(
        state,
        publisher,
        signal_configs={"signal-1": config},
        decision_logger=logged.append,
        decision_callback=broadcast.append,
        controlled_signal_ids=("signal-1",),
    )

    commands = orchestrator.tick_once()

    assert len(commands) == 1
    assert publisher.commands[0].phase == 2
    assert publisher.commands[0].reason == "queue_pressure"
    assert len(calls) == 1
    assert calls[0][2] is None
    assert len(logged) == 1
    assert logged[0]["pressure_per_phase"] == {"0": 9.0, "1": 9.0}
    assert logged[0]["decisions"][0]["action"]["phase_id"] == 2
    assert broadcast[0]["pressure_per_phase"] == logged[0]["pressure_per_phase"]
    assert broadcast[0]["decisions"][0]["action"]["phase_id"] == 2


def test_default_controller_uses_configured_timing_model() -> None:
    traffic = InMemoryTrafficState()
    traffic.receive_intersection(
        IntersectionState(
            intersection_id="signal-1",
            phase_id=0,
            time_in_phase_s=12,
            detector_counts={"north": 1},
            timestamp=datetime.now(UTC),
        )
    )
    config = signal_safety_from_dict(
        {
            "signal_id": "signal-1",
            "phases": [
                {
                    "phase": 0,
                    "kind": "green",
                    "minimum_green_s": 10,
                    "yellow_s": 0,
                    "all_red_s": 0,
                    "detectors": ["north"],
                },
                {
                    "phase": 1,
                    "kind": "yellow",
                    "minimum_green_s": 4,
                    "yellow_s": 4,
                    "all_red_s": 0,
                },
                {
                    "phase": 2,
                    "kind": "all_red",
                    "minimum_green_s": 2,
                    "yellow_s": 0,
                    "all_red_s": 2,
                },
            ],
            "yellow_phase": 1,
            "all_red_phase": 2,
            "max_wait_s": 120,
            "max_green_s": 20,
        }
    )
    model = DecisionTreeQueueModel.from_dict(
        {
            "format_version": 1,
            "features": ["queue_count", "elapsed_green_s"],
            "target": "future_queue_count",
            "horizon_s": 5,
            "tree": {
                "children_left": [-1],
                "children_right": [-1],
                "feature": [-2],
                "threshold": [-2],
                "value": [2],
            },
        }
    )
    publisher = FakePublisher()
    orchestrator = BackendOrchestrator(
        traffic,
        publisher,
        signal_configs={"signal-1": config},
        timing_model=model,
    )

    commands = orchestrator.tick()

    assert len(commands) == 1
    assert publisher.commands[0].phase == 0
    assert publisher.commands[0].hold_s == 5
    assert publisher.commands[0].reason == "ai_predicted_queue"


def test_logged_pressure_is_phase_specific_not_total_aggregate() -> None:
    state = InMemoryTrafficState()
    config = signal_safety_from_dict(
        {
            "signal_id": "signal-1",
            "phases": [
                {
                    "phase": 0,
                    "kind": "green",
                    "minimum_green_s": 10,
                    "yellow_s": 4,
                    "all_red_s": 5,
                    "detectors": ["north"],
                },
                {
                    "phase": 1,
                    "kind": "green",
                    "minimum_green_s": 10,
                    "yellow_s": 4,
                    "all_red_s": 5,
                    "detectors": ["east"],
                },
                {"phase": 2, "kind": "yellow", "minimum_green_s": 4, "yellow_s": 4, "all_red_s": 0},
                {
                    "phase": 3,
                    "kind": "all_red",
                    "minimum_green_s": 5,
                    "yellow_s": 0,
                    "all_red_s": 5,
                },
            ],
            "yellow_phase": 2,
            "all_red_phase": 3,
            "max_wait_s": 120,
        }
    )
    orchestrator = BackendOrchestrator(
        state,
        FakePublisher(),
        signal_configs={"signal-1": config},
    )
    system_state = SystemState(
        "signal-1",
        0,
        10,
        {"north": 8, "east": 2},
        datetime.now(UTC),
    )

    assert orchestrator._pressure_per_phase(system_state) == {"0": 8.0, "1": 2.0}


def test_controller_exception_is_logged_and_tick_continues() -> None:
    state = InMemoryTrafficState()
    add_intersection(state)
    publisher = FakePublisher()

    def broken_controller(system_state):
        raise RuntimeError("controller unavailable")

    orchestrator = BackendOrchestrator(state, publisher, controller=broken_controller)
    assert orchestrator.tick() == []
    assert publisher.commands == []


def test_command_publication_failure_does_not_raise() -> None:
    state = InMemoryTrafficState()
    add_intersection(state)

    class BrokenPublisher:
        def publish(self, *args):
            raise OSError("broker unavailable")

    orchestrator = BackendOrchestrator(state, BrokenPublisher())
    assert orchestrator.tick() == []


def test_orchestrator_rejects_action_not_in_trusted_config(tmp_path) -> None:
    config = tmp_path / "signals.json"
    config.write_text(
        '{"signals":[{"signal_id":"signal-1","phases":[{"phase":0,"kind":"green","minimum_green_s":20,"yellow_s":0,"all_red_s":0},{"phase":1,"kind":"yellow","minimum_green_s":4,"yellow_s":4,"all_red_s":0},{"phase":2,"kind":"all_red","minimum_green_s":5,"yellow_s":0,"all_red_s":5}],"yellow_phase":1,"all_red_phase":2,"max_wait_s":120}]}',
        encoding="utf-8",
    )
    state = InMemoryTrafficState()
    add_intersection(state)
    publisher = FakePublisher()
    orchestrator = BackendOrchestrator(
        state,
        publisher,
        controller=lambda system_state: Action(
            intersection_id="signal-1",
            phase_id=99,
            reason="unsafe",
            timestamp=datetime.now(UTC),
        ),
        signal_config_path=str(config),
    )

    assert orchestrator.tick() == []
    assert publisher.commands == []


def test_orchestrator_controls_only_configured_signal(tmp_path) -> None:
    config = tmp_path / "signals.json"
    config.write_text(
        '{"signals":[{"signal_id":"signal-1","phases":[{"phase":0,"kind":"green","minimum_green_s":20,"yellow_s":0,"all_red_s":0},{"phase":1,"kind":"yellow","minimum_green_s":4,"yellow_s":4,"all_red_s":0},{"phase":2,"kind":"all_red","minimum_green_s":5,"yellow_s":0,"all_red_s":5}],"yellow_phase":1,"all_red_phase":2,"max_wait_s":120}]}',
        encoding="utf-8",
    )
    state = InMemoryTrafficState()
    timestamp = datetime.now(UTC)
    for signal_id in ("signal-1", "signal-2"):
        state.receive_intersection(
            IntersectionState(
                intersection_id=signal_id,
                phase_id=0,
                time_in_phase_s=30,
                timestamp=timestamp,
            )
        )
    publisher = FakePublisher()
    orchestrator = BackendOrchestrator(
        state,
        publisher,
        controller=lambda system_state: Action(
            intersection_id=system_state.intersection_id,
            phase_id=0,
            reason="hold",
            timestamp=timestamp,
        ),
        controlled_signal_ids=("signal-1",),
        signal_config_path=str(config),
    )

    commands = orchestrator.tick()
    assert [command.signal_id for command in commands] == ["signal-1"]


def test_typed_decision_is_usable_by_live_dashboard() -> None:
    state = InMemoryTrafficState()
    state.receive_intersection(IntersectionState(
        signal_id="signal-1", phase=0, time_in_phase_s=8, timestamp=datetime.now(UTC),
    ))
    feed = []
    runner = BackendOrchestrator(
        state, FakePublisher(), controller=lambda _: [ControllerAction("signal-1", 0, 5, "hold")],
        signal_configs=safety_configs(), decision_callback=feed.append,
    )
    assert len(runner.tick_once()) == 1
    result = feed[0]["decisions"][0]
    assert result["action"]["phase_id"] == 0
    assert result["action"]["intersection_id"] == "signal-1"
    assert result["safety"] == "accepted"


def test_duplicate_and_out_of_order_states_are_not_republished():
    from threading import Event

    traffic = InMemoryTrafficState()
    ts = datetime.now(UTC)
    add_intersection(traffic, ts)
    add_intersection(traffic, ts - timedelta(seconds=2))
    targets = frozenset(["signal-1", "signal-2"])
    stop = Event()
    batch = traffic.next_observations({}, targets, stop, 0)
    assert list(batch) == ["signal-1"]
    assert batch["signal-1"].timestamp == ts
    add_intersection(traffic, ts)
    assert not traffic.next_observations({"signal-1": ts}, targets, stop, 0)
    stop.set()
    assert not traffic.next_observations({}, targets, stop, 0)


def test_controller_thread_wakes_on_observation_and_stops_while_idle():
    from threading import Event

    traffic = InMemoryTrafficState()
    publisher = FakePublisher()
    finished = Event()
    runner = BackendOrchestrator(
        traffic, publisher, interval_s=30, controlled_signal_ids=["signal-1"],
        signal_configs=safety_configs(), decision_callback=lambda _: finished.set(),
    )
    runner.start()
    try:
        add_intersection(traffic)
        assert finished.wait(2)
        assert len(publisher.commands) == 1
    finally:
        runner.stop()
    assert not runner.is_running()
