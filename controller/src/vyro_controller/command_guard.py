"""Validate remaining phase duration at both publication and application time."""

from vyro_controller.safety import SafetyDecision, SignalSafety, validate_action
from vyro_controller.state import Action, SystemState


def validate_command(action: Action, state: SystemState, config: SignalSafety) -> SafetyDecision:
    if state.intersection_id != config.signal_id:
        return SafetyDecision(False, "observation belongs to another signal")
    verdict = validate_action(action, state, config)
    if not verdict.accepted:
        return verdict
    phases = {phase.phase: phase for phase in config.phases}
    current = phases[state.phase_id]
    target = phases[action.phase_id]
    same = current.phase == target.phase
    # A SUMO duration command replaces the remaining time. It is not an increment.
    elapsed = state.time_in_phase_s if same else 0.0
    minimum = {
        "green": target.minimum_green_s,
        "yellow": target.yellow_s,
        "all_red": target.all_red_s,
    }[target.kind]
    if action.hold_s < minimum - elapsed:
        return SafetyDecision(False, f"command shortens {target.kind} below its minimum")
    if target.kind == "green" and action.hold_s > config.max_green_s - elapsed:
        return SafetyDecision(False, "command exceeds maximum green duration")
    if not same:
        successor = {"green": "yellow", "yellow": "all_red", "all_red": "green"}
        if successor[current.kind] != target.kind:
            return SafetyDecision(False, "command skips clearance")
        if current.kind == "all_red" and state.time_in_phase_s < current.all_red_s:
            return SafetyDecision(False, "all-red clearance duration not elapsed")
    return verdict
