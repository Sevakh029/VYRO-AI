from pathlib import Path

import pytest

from sim.phase_timing import elapsed_phase_seconds


class _TrafficLight:
    def __init__(self, elapsed: float) -> None:
        self.elapsed = elapsed

    def getSpentDuration(self, signal_id: str) -> float:
        del signal_id
        return self.elapsed


class _SimulationApi:
    def __init__(self, elapsed: float) -> None:
        self.trafficlight = _TrafficLight(elapsed)


def test_elapsed_phase_seconds_uses_spent_duration() -> None:
    assert elapsed_phase_seconds(_SimulationApi(15.5), "signal-1") == 15.5


def test_elapsed_phase_seconds_rejects_negative_time() -> None:
    with pytest.raises(ValueError, match="negative phase elapsed time"):
        elapsed_phase_seconds(_SimulationApi(-1.0), "signal-1")


def test_headless_runner_uses_spent_duration_not_next_switch() -> None:
    source = (
        Path(__file__).resolve().parents[1] / "headless_runner.py"
    ).read_text(encoding="utf-8")
    assert "elapsed_phase_seconds(" in source
    assert "getPhaseDuration" not in source
    assert "getNextSwitch" not in source
