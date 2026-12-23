"""Pure safety checks for configured signal phases."""

import math
from collections.abc import Mapping
from dataclasses import dataclass

from vyro_controller.state import Action, SystemState
from vyro_controller.types import PhaseConfig, SignalConfig


@dataclass(frozen=True)
class PhaseSafety:
    phase: int
    kind: str
    minimum_green_s: float
    yellow_s: float
    all_red_s: float
    detector_ids: tuple[str, ...] = ()
    allowed_next: tuple[int, ...] | None = None


@dataclass(frozen=True)
class SignalSafety:
    signal_id: str
    phases: tuple[PhaseSafety, ...]
    yellow_phase: int
    all_red_phase: int
    max_wait_s: float
    max_green_s: float = 120.0


@dataclass(frozen=True)
class SafetyDecision:
    accepted: bool
    reason: str


def signal_safety_from_dict(raw: Mapping[str, object]) -> SignalSafety:
    signal_id = raw.get("signal_id")
    if not isinstance(signal_id, str) or not signal_id.strip():
        raise ValueError("signal_id must not be empty")
    raw_phases = raw.get("phases")
    if not isinstance(raw_phases, list) or not raw_phases:
        raise ValueError(f"signal {signal_id} must define phases")

    phases: list[PhaseSafety] = []
    for item in raw_phases:
        if not isinstance(item, Mapping):
            raise ValueError(f"signal {signal_id} has an invalid phase")
        phase = item.get("phase")
        kind = item.get("kind")
        values = (
            item.get("minimum_green_s"),
            item.get("yellow_s"),
            item.get("all_red_s"),
        )
        if isinstance(phase, bool) or not isinstance(phase, int) or phase < 0:
            raise ValueError(f"signal {signal_id} has an invalid phase index")
        if not isinstance(kind, str) or kind not in {"green", "yellow", "all_red"}:
            raise ValueError(f"signal {signal_id} has an invalid phase kind")
        if any(
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not math.isfinite(value)
            or value < 0
            for value in values
        ):
            raise ValueError(f"signal {signal_id} phase {phase} has invalid timing")
        minimum, yellow, all_red = (float(value) for value in values)
        detector_value = item.get("detectors", item.get("detector_ids", []))
        detector_ids = (
            tuple(str(detector) for detector in detector_value)
            if isinstance(detector_value, (list, tuple))
            else ()
        )
        raw_allowed_next = item.get("allowed_next")
        allowed_next = (
            tuple(int(candidate) for candidate in raw_allowed_next)
            if isinstance(raw_allowed_next, (list, tuple))
            else None
        )
        phases.append(
            PhaseSafety(
                phase,
                kind,
                minimum,
                yellow,
                all_red,
                detector_ids,
                allowed_next,
            )
        )
    if len({phase.phase for phase in phases}) != len(phases):
        raise ValueError(f"signal {signal_id} has duplicate phase indices")

    yellow_phase = raw.get("yellow_phase")
    all_red_phase = raw.get("all_red_phase")
    max_wait = raw.get("max_wait_s")
    max_green = raw.get("max_green_s", 120.0)
    if isinstance(yellow_phase, bool) or not isinstance(yellow_phase, int):
        raise ValueError(f"signal {signal_id} has an invalid yellow phase")
    if isinstance(all_red_phase, bool) or not isinstance(all_red_phase, int):
        raise ValueError(f"signal {signal_id} has an invalid all-red phase")
    if (
        isinstance(max_wait, bool)
        or not isinstance(max_wait, (int, float))
        or not math.isfinite(max_wait)
        or max_wait <= 0
    ):
        raise ValueError(f"signal {signal_id} has an invalid max_wait_s")
    if (
        isinstance(max_green, bool)
        or not isinstance(max_green, (int, float))
        or not math.isfinite(max_green)
        or max_green <= 0
    ):
        raise ValueError(f"signal {signal_id} has an invalid max_green_s")
    phases_by_id = {phase.phase: phase for phase in phases}
    if (
        yellow_phase not in phases_by_id
        or phases_by_id[yellow_phase].kind != "yellow"
        or all_red_phase not in phases_by_id
        or phases_by_id[all_red_phase].kind != "all_red"
        or any(
            candidate not in phases_by_id
            for phase in phases
            for candidate in (phase.allowed_next or ())
        )
    ):
        raise ValueError(f"signal {signal_id} clearance phases are not configured")
    return SignalSafety(
        signal_id,
        tuple(phases),
        yellow_phase,
        all_red_phase,
        float(max_wait),
        float(max_green),
    )


def validate_action(
    action: Action,
    state: SystemState,
    config: SignalSafety,
) -> SafetyDecision:
    if action.intersection_id != config.signal_id:
        return SafetyDecision(False, "action signal_id does not match trusted signal configuration")
    phases = {phase.phase: phase for phase in config.phases}
    target = phases.get(action.phase_id)
    if target is None:
        return SafetyDecision(False, "phase is not configured for this signal")
    current = phases.get(state.phase_id)
    if current is None:
        return SafetyDecision(False, "current phase is not configured for this signal")
    if action.phase_id == state.phase_id:
        if target.kind == "green" and state.time_in_phase_s >= config.max_green_s:
            return SafetyDecision(False, "maximum green duration exceeded")
        if (
            target.kind == "green"
            and state.time_in_phase_s + action.hold_s > config.max_green_s
        ):
            return SafetyDecision(False, "maximum green duration would be exceeded")
        return SafetyDecision(True, "hold current phase")
    if current.allowed_next is not None:
        if action.phase_id not in current.allowed_next:
            return SafetyDecision(False, "phase transition is not configured")
        required_duration = (
            current.minimum_green_s
            if current.kind == "green"
            else current.yellow_s
            if current.kind == "yellow"
            else current.all_red_s
        )
        if state.time_in_phase_s < required_duration:
            return SafetyDecision(False, "phase clearance duration not elapsed")
        return SafetyDecision(True, "configured phase transition approved")
    if current.kind == "green" and state.time_in_phase_s < current.minimum_green_s:
        return SafetyDecision(False, "minimum green time has not elapsed")
    if target.kind == "yellow" and current.kind == "green":
        return SafetyDecision(True, "yellow transition approved")
    if target.kind == "all_red":
        if state.phase_id != config.yellow_phase:
            return SafetyDecision(False, "all-red requires preceding yellow transition")
        if state.time_in_phase_s < phases[config.yellow_phase].yellow_s:
            return SafetyDecision(False, "yellow clearance duration not elapsed")
        return SafetyDecision(True, "all-red transition approved")
    if target.kind == "green":
        if state.phase_id != config.all_red_phase:
            return SafetyDecision(False, "green change requires yellow and all-red clearance")
        if state.time_in_phase_s < current.minimum_green_s:
            return SafetyDecision(False, "all-red clearance duration not elapsed")
        return SafetyDecision(True, "green action approved after clearance")
    return SafetyDecision(False, "unsupported unsafe phase transition")


def allowed_phases(signal: SignalConfig) -> tuple[int, ...]:
    """Return the complete set of configured valid phase IDs."""
    return tuple(phase.phase for phase in signal.phases)


def is_allowed_phase(signal: SignalConfig, phase: int) -> bool:
    return phase in allowed_phases(signal)


def min_green_met(time_in_phase_s: float, min_green_s: float) -> bool:
    if time_in_phase_s < 0 or min_green_s < 0:
        raise ValueError("durations must be non-negative")
    return time_in_phase_s >= min_green_s


def can_switch(
    signal: SignalConfig,
    current_phase: int,
    target_phase: int,
    time_in_phase_s: float,
) -> bool:
    """Check valid phase, minimum-green, and configured transition constraints."""
    if not is_allowed_phase(signal, target_phase):
        return False
    current = next((phase for phase in signal.phases if phase.phase == current_phase), None)
    if current is None:
        return False
    if not min_green_met(time_in_phase_s, current.min_green_s):
        return False
    if target_phase == current_phase:
        return True
    if current.allowed_next is not None:
        return target_phase in current.allowed_next
    return True


def clearance_for_transition(
    signal: SignalConfig,
    current_phase: int,
) -> tuple[float, float]:
    """Return (yellow_s, all_red_s) for a configured source phase."""
    current = next((phase for phase in signal.phases if phase.phase == current_phase), None)
    if current is None:
        raise ValueError(f"unknown phase {current_phase} for signal {signal.signal_id}")
    return current.yellow_s, current.all_red_s


def yellow_all_red(
    signal: SignalConfig,
    from_phase: int,
    to_phase: int,
) -> tuple[float, float]:
    del to_phase
    return clearance_for_transition(signal, from_phase)


def max_wait_exceeded(wait_s: float, max_wait_s: float) -> bool:
    if wait_s < 0 or max_wait_s < 0:
        raise ValueError("durations must be non-negative")
    return wait_s >= max_wait_s


def apply_safety(
    signal: SignalConfig,
    requested_phase: int,
    current_phase: int,
    time_in_phase_s: float,
) -> int:
    """Return a safe target or its next configured clearance phase."""
    if not can_switch(signal, current_phase, requested_phase, time_in_phase_s):
        current = next(
            (phase for phase in signal.phases if phase.phase == current_phase),
            None,
        )
        if current is None or current.allowed_next is None:
            return current_phase
        for transition_phase in current.allowed_next:
            if can_switch(
                signal,
                current_phase,
                transition_phase,
                time_in_phase_s,
            ):
                return transition_phase
        return current_phase
    return requested_phase


def phase_config(signal: SignalConfig, phase: int) -> PhaseConfig:
    for config in signal.phases:
        if config.phase == phase:
            return config
    raise ValueError(f"unknown phase {phase} for signal {signal.signal_id}")


get_allowed_phases = allowed_phases
minimum_green_met = min_green_met
