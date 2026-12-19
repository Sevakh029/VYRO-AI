"""Detector-actuated cyclic service for protected movements in simulation."""

from dataclasses import dataclass
from datetime import datetime
from math import isfinite

from vyro_controller.command_guard import validate_command
from vyro_controller.safety import SignalSafety
from vyro_controller.state import Action, SystemState


@dataclass(frozen=True)
class Actuation:
    """A remaining duration for the current green. None leaves the program alone."""

    reason: str
    action: Action | None = None


def plan_cycle(config: SignalSafety) -> None:
    """Require detector coverage and a hard bound on red even with full extensions."""
    phases = config.phases
    greens = phases[::3]
    if len(greens) < 2 or len(phases) != 3 * len(greens):
        raise ValueError("actuation requires at least two complete movements")
    detectors = set()
    clearance = 0.0
    for i, phase in enumerate(phases):
        if (
            phase.kind != ("green", "yellow", "all_red")[i % 3]
            or phase.allowed_next != (phases[(i + 1) % len(phases)].phase,)
        ):
            raise ValueError("invalid cyclic clearance order")
        if phase.kind == "green":
            if not 0 < phase.minimum_green_s <= config.max_green_s:
                raise ValueError("invalid service bounds")
            if not phase.detector_ids or detectors.intersection(phase.detector_ids):
                raise ValueError("each green requires independent detector coverage")
            detectors.update(phase.detector_ids)
        else:
            duration = phase.yellow_s if phase.kind == "yellow" else phase.all_red_s
            if not isfinite(duration) or duration <= 0:
                raise ValueError("missing clearance")
            clearance += duration
    if (len(greens) - 1) * config.max_green_s + clearance > config.max_wait_s:
        raise ValueError("maximum red bound cannot be met")


def actuate(state: SystemState, config: SignalSafety, now: datetime) -> Actuation:
    """Use only current E2 presence counts. Allow the configured successor to run."""
    plan_cycle(config)
    if (state.intersection_id != config.signal_id
            or not 0 <= (now - state.timestamp).total_seconds() < 1):
        return Actuation("untrusted_observation")
    current = next((p for p in config.phases if p.phase == state.phase_id), None)
    if not current or current.kind != "green":
        return Actuation("native_clearance")
    greens = config.phases[::3]
    if set(state.detector_counts) != {d for p in greens for d in p.detector_ids}:
        return Actuation("missing_or_unknown_detector")
    elapsed = state.time_in_phase_s
    if elapsed >= config.max_green_s:
        return Actuation("maximum")
    loads = {
        p.phase: sum(state.detector_counts[d] for d in p.detector_ids)
        for p in greens
    }
    served = loads[current.phase]
    opposing = max(v for k, v in loads.items() if k != current.phase)
    # Bound the service even if the next sample never arrives. The normal program
    # supplies every clearance and every next green, including after sensor failure.
    if elapsed < current.minimum_green_s - 1:
        return Actuation("minimum")
    if served == 0 and opposing > 0:
        reason, hold = "gap_out", 1
    elif opposing > served + 1:
        reason, hold = "yield_to_queue", 1
    elif served > 0:
        reason, hold = "extend", 3
    else:
        reason, hold = "idle_rotation", 1
    remaining = min(config.max_green_s - elapsed, max(hold, current.minimum_green_s - elapsed))
    action = Action(state.intersection_id, current.phase, reason, now, hold_s=remaining)
    verdict = validate_command(action, state, config)
    return Actuation(reason, action) if verdict.accepted else Actuation("unsafe")
