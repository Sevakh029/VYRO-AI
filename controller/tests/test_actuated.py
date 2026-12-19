from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest
from vyro_controller.actuated import actuate, plan_cycle
from vyro_controller.safety import PhaseSafety, SignalSafety
from vyro_controller.state import SystemState

NOW = datetime(2026, 1, 1, tzinfo=UTC)


@pytest.fixture
def config():
    return SignalSafety("site", tuple(
        PhaseSafety(i, ("green", "yellow", "all_red")[i % 3],
                    10 if i % 3 == 0 else 0, 4 if i % 3 == 1 else 0,
                    5 if i % 3 == 2 else 0, (str(i),) if i % 3 == 0 else (),
                    ((i + 1) % 9,))
        for i in range(9)
    ), 1, 2, 90, 30)


def sample(load=3, opposing=0):
    return SystemState("site", 0, 11, {"0": load, "3": opposing, "6": 0}, NOW)


def test_same_clock_different_traffic_changes_action(config):
    a = actuate(sample(), config, NOW)
    b = actuate(sample(0, 3), config, NOW)
    c = actuate(sample(1, 4), config, NOW)
    assert a.action.hold_s == 3 and a.reason == "extend"
    assert b.action.hold_s == 1 and b.reason == "gap_out"
    assert c.action.hold_s == 1 and c.reason == "yield_to_queue"
    assert a.action.phase_id == b.action.phase_id == c.action.phase_id == 0


def test_missing_future_stale_and_cross_site_do_not_override_program(config):
    for changes in ({"timestamp": NOW + timedelta(seconds=1)},
                    {"timestamp": NOW - timedelta(seconds=1)},
                    {"detector_counts": {"0": 4}}, {"intersection_id": "other"}):
        assert actuate(replace(sample(), **changes), config, NOW).action is None


def test_duration_and_red_bound(config):
    for phase in range(9):
        for elapsed in range(31):
            state = replace(sample(), phase_id=phase, time_in_phase_s=elapsed)
            action = actuate(state, config, NOW).action
            if phase % 3 or elapsed < 9 or elapsed >= 30:
                assert action is None
            else:
                assert action.phase_id == phase and 10 <= action.hold_s + elapsed <= 30
    with pytest.raises(ValueError, match="red bound"):
        plan_cycle(replace(config, max_wait_s=86))
    with pytest.raises(ValueError, match="cyclic"):
        plan_cycle(replace(config, phases=tuple(reversed(config.phases))))
