from datetime import UTC, datetime

from vyro_controller import parse_signals_config
from vyro_controller.decide import decide
from vyro_controller.pressure import PressureController
from vyro_controller.state import SystemState
from vyro_controller.types import Action

TIMESTAMP = datetime(2026, 11, 20, 10, tzinfo=UTC)
SIGNALS = parse_signals_config(
    {
        "signals": {
            "intersection-1": {
                "phases": {
                    "0": {
                        "min_green_s": 10,
                        "detectors": ["north"],
                        "allowed_next": [1],
                    },
                    "1": {
                        "min_green_s": 10,
                        "detectors": ["east"],
                        "allowed_next": [0],
                    },
                }
            }
        }
    }
)


def test_decide_holds_current_phase() -> None:
    state = SystemState("intersection-1", 2, 15.5, {"approach_north": 4}, TIMESTAMP)

    assert decide(state) == []


def test_decide_returns_safe_pressure_action() -> None:
    state = SystemState(
        "intersection-1",
        0,
        12,
        {"north": 1, "east": 8},
        TIMESTAMP,
    )

    actions = decide(state, SIGNALS)

    assert len(actions) == 1
    assert isinstance(actions[0], Action)
    assert actions[0].phase == 1
    assert actions[0].reason == "queue_pressure"
    assert actions[0].hold_s == 10


def test_decide_rechecks_pressure_action_and_holds_on_unsafe_switch(monkeypatch) -> None:
    state = SystemState("intersection-1", 0, 5, {"east": 8}, TIMESTAMP)
    monkeypatch.setattr(
        PressureController,
        "decide",
        lambda *_: [Action("intersection-1", 1, 15, "queue_pressure")],
    )

    actions = decide(state, SIGNALS)

    assert len(actions) == 1
    assert actions[0].phase == state.phase_id
    assert actions[0].hold_s == 5
    assert actions[0].reason == "hold_current_phase"


def test_decide_emits_no_action_for_unconfigured_observed_phase() -> None:
    state = SystemState("intersection-1", 9, 20, {"east": 8}, TIMESTAMP)

    assert decide(state, SIGNALS) == []


def test_phase_pressure_uses_only_relevant_approach_detectors() -> None:
    state = SystemState(
        "intersection-1",
        0,
        25,
        {"north": 9, "east": 1},
        TIMESTAMP,
    )
    actions = decide(state, SIGNALS)

    assert len(actions) == 1
    assert actions[0].phase == 0


def test_max_green_cap_rotates_to_starved_demanded_phases() -> None:
    signal = parse_signals_config(
        {
            "signals": {
                "signal-1": {
                    "phase_order": [0, 1, 2, 3, 4, 5],
                    "phases": {
                        "0": {
                            "kind": "green",
                            "min_green_s": 10,
                            "max_green_s": 20,
                            "detectors": ["north"],
                            "allowed_next": [1],
                        },
                        "1": {
                            "kind": "yellow",
                            "min_green_s": 0,
                            "allowed_next": [2],
                        },
                        "2": {
                            "kind": "all_red",
                            "min_green_s": 0,
                            "allowed_next": [3],
                        },
                        "3": {
                            "kind": "green",
                            "min_green_s": 10,
                            "max_green_s": 20,
                            "detectors": ["east"],
                            "allowed_next": [4],
                        },
                        "4": {
                            "kind": "yellow",
                            "min_green_s": 0,
                            "allowed_next": [5],
                        },
                        "5": {
                            "kind": "all_red",
                            "min_green_s": 0,
                            "allowed_next": [0],
                        },
                    },
                }
            }
        }
    )["signal-1"]
    first_state = SystemState(
        "signal-1",
        0,
        20,
        {"north": 10, "east": 1},
        TIMESTAMP,
    )
    second_state = SystemState(
        "signal-1",
        3,
        20,
        {"north": 10, "east": 1},
        TIMESTAMP,
    )

    first_action = decide(first_state, signal)[0]
    second_action = decide(second_state, signal)[0]

    assert first_action.phase == 1
    assert second_action.phase == 4


def test_max_green_cap_holds_when_no_competing_phase_has_demand() -> None:
    signal = parse_signals_config(
        {
            "signals": {
                "signal-1": {
                    "phases": {
                        "0": {
                            "kind": "green",
                            "min_green_s": 10,
                            "max_green_s": 20,
                            "detectors": ["north"],
                            "allowed_next": [1],
                        },
                        "1": {
                            "kind": "yellow",
                            "min_green_s": 0,
                            "allowed_next": [2],
                        },
                        "2": {
                            "kind": "all_red",
                            "min_green_s": 0,
                            "allowed_next": [3],
                        },
                        "3": {
                            "kind": "green",
                            "min_green_s": 10,
                            "max_green_s": 20,
                            "detectors": ["east"],
                            "allowed_next": [4],
                        },
                        "4": {
                            "kind": "yellow",
                            "min_green_s": 0,
                            "allowed_next": [5],
                        },
                        "5": {
                            "kind": "all_red",
                            "min_green_s": 0,
                            "allowed_next": [0],
                        },
                    },
                }
            }
        }
    )["signal-1"]
    state = SystemState("signal-1", 3, 25, {"north": 0, "east": 1}, TIMESTAMP)

    actions = decide(state, signal)

    assert len(actions) == 1
    assert actions[0].phase == 3
