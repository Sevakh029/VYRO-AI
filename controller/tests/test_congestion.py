from datetime import UTC, datetime, timedelta

import pytest
from vyro_controller import CongestionDetector

START = datetime(2026, 12, 14, tzinfo=UTC)


def test_congestion_requires_low_ratio_for_full_persistence_window() -> None:
    detector = CongestionDetector()

    assert detector.update("north", 0.5, START) is False
    assert detector.update("north", 0.4, START + timedelta(seconds=9.9)) is False
    assert detector.update("north", 0.5, START + timedelta(seconds=10)) is True


def test_hysteresis_keeps_alert_active_until_recovery_ratio() -> None:
    detector = CongestionDetector()
    detector.update("north", 0.4, START)
    assert detector.update("north", 0.4, START + timedelta(seconds=10)) is True

    assert detector.update("north", 0.55, START + timedelta(seconds=11)) is True
    assert detector.update("north", 0.599, START + timedelta(seconds=12)) is True
    assert detector.update("north", 0.6, START + timedelta(seconds=13)) is False
    assert detector.update("north", 0.55, START + timedelta(seconds=14)) is False


def test_approaches_are_independent_and_missing_data_resets_pending_dwell() -> None:
    detector = CongestionDetector()
    detector.update("north", 0.4, START)
    assert detector.update("east", 0.4, START) is False
    assert detector.update("north", None, START + timedelta(seconds=5)) is False
    assert detector.update("north", 0.4, START + timedelta(seconds=6)) is False
    assert detector.update("east", 0.4, START + timedelta(seconds=10)) is True
    assert detector.update("north", 0.4, START + timedelta(seconds=15)) is False
    assert detector.update("north", 0.4, START + timedelta(seconds=16)) is True


def test_missing_data_does_not_clear_an_active_congestion_state() -> None:
    detector = CongestionDetector()
    detector.update("north", 0.4, START)
    detector.update("north", 0.4, START + timedelta(seconds=10))

    assert detector.update("north", None, START + timedelta(seconds=11)) is True


@pytest.mark.parametrize(
    ("activation_ratio", "recovery_ratio", "persistence_s"),
    [
        (-0.1, 0.6, 10),
        (0.6, 0.5, 10),
        (0.5, 0.5, 10),
        (0.5, 0.6, 0),
        (True, 0.6, 10),
    ],
)
def test_detector_rejects_invalid_configuration(
    activation_ratio: float,
    recovery_ratio: float,
    persistence_s: float,
) -> None:
    with pytest.raises(ValueError):
        CongestionDetector(
            activation_ratio=activation_ratio,
            recovery_ratio=recovery_ratio,
            persistence_s=persistence_s,
        )


@pytest.mark.parametrize("speed_ratio", [-0.1, float("nan"), float("inf"), True])
def test_detector_rejects_invalid_speed_ratio(speed_ratio: float) -> None:
    with pytest.raises(ValueError, match="speed_ratio"):
        CongestionDetector().update("north", speed_ratio, START)


def test_detector_requires_utc_and_monotonic_timestamps() -> None:
    detector = CongestionDetector()
    detector.update("north", 0.4, START)

    with pytest.raises(ValueError, match="UTC"):
        detector.update("north", 0.4, datetime(2026, 12, 14))
    with pytest.raises(ValueError, match="backwards"):
        detector.update("north", 0.4, START - timedelta(seconds=1))


def test_detector_rejects_empty_approach_id() -> None:
    with pytest.raises(ValueError, match="approach_id"):
        CongestionDetector().update(" ", 0.4, START)
