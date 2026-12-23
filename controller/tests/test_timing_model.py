from datetime import UTC, datetime

import pytest
from vyro_controller import parse_signals_config
from vyro_controller.decide import decide
from vyro_controller.state import SystemState
from vyro_controller.timing_model import DecisionTreeQueueModel

TIMESTAMP = datetime(2026, 11, 20, 10, tzinfo=UTC)


def _constant_model(queue_prediction: float = 2.0) -> DecisionTreeQueueModel:
    return DecisionTreeQueueModel.from_dict(
        {
            "format_version": 1,
            "features": ["queue_count", "elapsed_green_s"],
            "target": "future_queue_count",
            "horizon_s": 5.0,
            "tree": {
                "children_left": [-1],
                "children_right": [-1],
                "feature": [-2],
                "threshold": [-2.0],
                "value": [queue_prediction],
            },
        }
    )


def _signal_config():
    return parse_signals_config(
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
                            "min_green_s": 4,
                            "allowed_next": [2],
                        },
                        "2": {
                            "kind": "all_red",
                            "min_green_s": 2,
                            "allowed_next": [0],
                        },
                    }
                }
            }
        }
    )


def test_model_forecasts_and_ai_extends_only_with_predicted_queue() -> None:
    model = _constant_model()
    state = SystemState("signal-1", 0, 12, {"north": 3}, TIMESTAMP)

    action = decide(state, _signal_config(), timing_model=model)[0]

    assert action.phase == 0
    assert action.hold_s == 5
    assert action.reason == "ai_predicted_queue"


def test_ai_timing_extension_is_capped_by_maximum_green() -> None:
    state = SystemState("signal-1", 0, 18, {"north": 3}, TIMESTAMP)

    action = decide(state, _signal_config(), timing_model=_constant_model())[0]

    assert action.phase == 0
    assert action.hold_s == 2
    assert action.reason == "ai_predicted_queue"


def test_model_without_predicted_queue_keeps_pressure_timing() -> None:
    state = SystemState("signal-1", 0, 12, {"north": 3}, TIMESTAMP)

    action = decide(
        state,
        _signal_config(),
        timing_model=_constant_model(queue_prediction=0),
    )[0]

    assert action.phase == 0
    assert action.hold_s == 0.001
    assert action.reason == "hold_current_phase"


def test_ai_model_does_not_override_max_green_clearance() -> None:
    state = SystemState("signal-1", 0, 20, {"north": 3}, TIMESTAMP)

    action = decide(state, _signal_config(), timing_model=_constant_model())[0]

    assert action.phase == 1
    assert action.reason == "max_green_cap"


def test_model_schema_rejects_mismatched_features_and_invalid_tree() -> None:
    raw = {
        "format_version": 1,
        "features": ["queue_count", "elapsed_green_s"],
        "target": "future_queue_count",
        "horizon_s": 5,
        "tree": {
            "children_left": [-1],
            "children_right": [-1],
            "feature": [-2],
            "threshold": [-2],
            "value": [1],
        },
    }

    assert _constant_model().predict(3, 10) == 2
    with pytest.raises(ValueError, match="features"):
        DecisionTreeQueueModel.from_dict({**raw, "features": ["other"]})
    with pytest.raises(ValueError, match="child index"):
        DecisionTreeQueueModel.from_dict(
            {
                **raw,
                "tree": {
                    "children_left": [1],
                    "children_right": [-1],
                    "feature": [0],
                    "threshold": [1],
                    "value": [1],
                },
            }
        )
