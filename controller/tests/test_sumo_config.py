from datetime import UTC, datetime

import pytest
from vyro_controller.decide import decide
from vyro_controller.state import SystemState
from vyro_controller.sumo_config import adapt_sumo_signal_records

TIMESTAMP = datetime(2026, 12, 1, tzinfo=UTC)
MULTI_PHASE_RECORD = {
    "signal_id": "signal-1",
    "valid_phase_indices": [0, 3],
    "lanes": ["north", "east"],
    "phase_detectors": {
        "0": ["north"],
        "3": ["east"],
    },
    "phases": [
        {"index": 0, "state": "G", "duration_s": 30, "min_green_s": 5},
        {"index": 1, "state": "y", "duration_s": 2},
        {"index": 2, "state": "r", "duration_s": 1},
        {"index": 3, "state": "g", "duration_s": 30, "min_green_s": 5},
        {"index": 4, "state": "y", "duration_s": 2},
        {"index": 5, "state": "r", "duration_s": 1},
    ],
}


def test_sumo_adapter_supports_safe_competing_green_phases() -> None:
    config, _ = adapt_sumo_signal_records([MULTI_PHASE_RECORD])

    north_queue = SystemState(
        "signal-1",
        3,
        10,
        {"north": 9, "east": 1},
        TIMESTAMP,
    )
    east_queue = SystemState(
        "signal-1",
        0,
        10,
        {"north": 1, "east": 9},
        TIMESTAMP,
    )

    assert decide(north_queue, config)[0].phase == 4
    assert decide(east_queue, config)[0].phase == 1
    assert config["signal-1"].phases[0].detector_ids == ("north",)
    assert config["signal-1"].phases[3].detector_ids == ("east",)


def test_sumo_adapter_requires_phase_detectors_for_competing_greens() -> None:
    record = {**MULTI_PHASE_RECORD, "phase_detectors": {}}
    record["phases"] = [
        {key: value for key, value in phase.items() if key != "detectors"}
        for phase in MULTI_PHASE_RECORD["phases"]
    ]

    with pytest.raises(ValueError, match="phase-specific detectors"):
        adapt_sumo_signal_records([record])


def test_sumo_adapter_rejects_green_program_without_clearance() -> None:
    record = {
        "signal_id": "unsafe",
        "phase_detectors": {"0": ["north"], "1": ["east"]},
        "lanes": ["north", "east"],
        "phases": [
            {"index": 0, "state": "G", "duration_s": 10},
            {"index": 1, "state": "G", "duration_s": 10},
            {"index": 2, "state": "y", "duration_s": 2},
            {"index": 3, "state": "r", "duration_s": 1},
        ],
    }

    with pytest.raises(ValueError, match="transition through yellow"):
        adapt_sumo_signal_records([record])
