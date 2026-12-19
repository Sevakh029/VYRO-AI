import json
from pathlib import Path

import pytest
from pydantic import ValidationError
from vyro_backend.schemas import (
    ControllerAck,
    IntersectionState,
    MetricsSnapshot,
    PreemptionRequest,
    SignalCommand,
    VehicleAdvisory,
    VehicleState,
)

UTC_TIMESTAMP = "2026-11-20T10:00:00Z"


@pytest.mark.parametrize(
    ("model", "payload"),
    [
        (
            VehicleState,
            {
                "vehicle_id": "vehicle-1",
                "latitude": 40.18,
                "longitude": 44.49,
                "speed_mps": 12.5,
                "heading_deg": 90,
                "timestamp": UTC_TIMESTAMP,
            },
        ),
        (
            IntersectionState,
            {
                "intersection_id": "intersection-1",
                "phase_id": 2,
                "time_in_phase_s": 15.5,
                "detector_counts": {"approach_north": 4},
                "timestamp": UTC_TIMESTAMP,
            },
        ),
        (
            SignalCommand,
            {
                "command_id": "command-1",
                "signal_id": "signal-1",
                "phase": 1,
                "hold_s": 15.0,
                "reason": "queue_pressure",
                "ts_utc": UTC_TIMESTAMP,
            },
        ),
        (
            VehicleAdvisory,
            {
                "vehicle_id": "vehicle-1",
                "advisory_type": "speed",
                "message": "Reduce speed",
                "timestamp": UTC_TIMESTAMP,
            },
        ),
        (
            MetricsSnapshot,
            {
                "vehicle_count": 200,
                "mean_speed_mps": 8.2,
                "stopped_vehicle_count": 12,
                "mean_waiting_time_s": 3.4,
                "timestamp": UTC_TIMESTAMP,
            },
        ),
        (
            ControllerAck,
            {
                "command_id": "command-1",
                "signal_id": "signal-1",
                "phase": 1,
                "hold_s": 15.0,
                "applied": True,
                "reason": "phase applied",
                "ts_utc": UTC_TIMESTAMP,
            },
        ),
        (
            PreemptionRequest,
            {
                "intersection_id": "intersection-1",
                "vehicle_id": "ambulance-1",
                "lead_time_s": 8.0,
                "state": "requested",
                "timestamp": UTC_TIMESTAMP,
            },
        ),
    ],
)
def test_valid_schema_instances(model: type, payload: dict) -> None:
    instance = model.model_validate(payload)
    timestamp = getattr(instance, "ts_utc", getattr(instance, "timestamp", None))
    assert timestamp is not None
    assert timestamp.tzinfo is not None


@pytest.mark.parametrize(
    ("model", "payload"),
    [
        (
            VehicleState,
            {
                "vehicle_id": "vehicle-1",
                "latitude": 91,
                "longitude": 44.49,
                "speed_mps": 1,
                "timestamp": UTC_TIMESTAMP,
            },
        ),
        (
            IntersectionState,
            {
                "intersection_id": "intersection-1",
                "phase_id": -1,
                "time_in_phase_s": 1,
                "timestamp": UTC_TIMESTAMP,
            },
        ),
        (
            SignalCommand,
            {
                "command_id": "command-1",
                "signal_id": "signal-1",
                "phase": 1,
                "hold_s": 15.0,
                "reason": "",
                "ts_utc": UTC_TIMESTAMP,
            },
        ),
        (
            VehicleAdvisory,
            {
                "vehicle_id": "",
                "advisory_type": "speed",
                "message": "Reduce speed",
                "timestamp": UTC_TIMESTAMP,
            },
        ),
        (
            MetricsSnapshot,
            {
                "vehicle_count": -1,
                "mean_speed_mps": 5,
                "stopped_vehicle_count": 1,
                "mean_waiting_time_s": 2.0,
                "timestamp": UTC_TIMESTAMP,
            },
        ),
    ],
)
def test_invalid_schema_values(model: type, payload: dict) -> None:
    with pytest.raises(ValidationError):
        model.model_validate(payload)


@pytest.mark.parametrize(
    "model",
    [
        VehicleState,
        IntersectionState,
        SignalCommand,
        VehicleAdvisory,
        MetricsSnapshot,
        ControllerAck,
        PreemptionRequest,
    ],
)
def test_missing_required_field_is_rejected(model: type) -> None:
    with pytest.raises(ValidationError):
        model.model_validate({})


@pytest.mark.parametrize(
    ("model", "example_name"),
    [
        (VehicleState, "vehicle_state.json"),
        (IntersectionState, "intersection_state.json"),
        (SignalCommand, "signal_command.json"),
        (VehicleAdvisory, "vehicle_advisory.json"),
        (MetricsSnapshot, "metrics_snapshot.json"),
        (ControllerAck, "controller_ack.json"),
        (PreemptionRequest, "preemption_request.json"),
    ],
)
def test_example_json_loads(model: type, example_name: str) -> None:
    example_path = (
        Path(__file__).parents[2] / "schemas" / "examples" / example_name
    )
    with example_path.open(encoding="utf-8") as file:
        payload = json.load(file)

    assert isinstance(model.model_validate(payload), model)


def test_schema_version_defaults_to_0_2_and_accepts_explicit_value() -> None:
    payload = {
        "vehicle_id": "vehicle-1",
        "latitude": 40.18,
        "longitude": 44.49,
        "speed_mps": 12.5,
        "timestamp": UTC_TIMESTAMP,
    }

    defaulted = VehicleState.model_validate(payload)
    explicit = VehicleState.model_validate({**payload, "schema_version": "0.2"})

    assert defaulted.schema_version == "0.2"
    assert explicit.schema_version == "0.2"


def test_intersection_state_accepts_canonical_names_and_serializes_them() -> None:
    state = IntersectionState.model_validate(
        {
            "signal_id": "signal-1",
            "phase": 2,
            "time_in_phase_s": 15.5,
            "detector_counts": {"approach_north": 4},
            "ts_utc": UTC_TIMESTAMP,
        }
    )

    payload = state.model_dump(by_alias=True)

    assert state.intersection_id == "signal-1"
    assert state.phase_id == 2
    assert state.timestamp.isoformat() == "2026-11-20T10:00:00+00:00"
    assert payload["signal_id"] == "signal-1"
    assert payload["phase"] == 2
    assert payload["ts_utc"].tzinfo is not None


@pytest.mark.parametrize(
    ("model", "example_name"),
    [
        (VehicleState, "vehicle_state.json"),
        (IntersectionState, "intersection_state.json"),
        (SignalCommand, "signal_command.json"),
        (VehicleAdvisory, "vehicle_advisory.json"),
        (MetricsSnapshot, "metrics_snapshot.json"),
        (ControllerAck, "controller_ack.json"),
        (PreemptionRequest, "preemption_request.json"),
    ],
)
def test_schema_models_reject_naive_timestamps(model: type, example_name: str) -> None:
    example_path = Path(__file__).parents[2] / "schemas" / "examples" / example_name
    payload = json.loads(example_path.read_text(encoding="utf-8"))
    timestamp_field = (
        "ts_utc"
        if "signal_command" in example_name or "controller_ack" in example_name
        else "timestamp"
    )
    payload[timestamp_field] = "2026-11-24T10:00:00"

    with pytest.raises(ValidationError, match="timezone-aware UTC"):
        model.model_validate(payload)


@pytest.mark.parametrize("field,value", [
    ("phase", True),("time_in_phase_s",False),("detector_counts",{"id":-1}),
    ("detector_counts",{"id":True}),("detector_counts",{" ":1}),
    ("lane_queue_counts",{"a":1," a":0}),("lane_queue_counts",{"a":"1"}),
])
def test_bad_observation_fails_before_control_loop(field,value):
    data = dict(signal_id="demo", phase=0, time_in_phase_s=1, ts_utc=UTC_TIMESTAMP)
    data[field]=value
    with pytest.raises(ValidationError):
        IntersectionState(**data)
