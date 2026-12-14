"""Pressure-based phase selection for mock and live aggregated states."""

from collections.abc import Mapping, Sequence
from dataclasses import replace
from datetime import datetime
from typing import Any

from vyro_controller.safety import apply_safety
from vyro_controller.state import SystemState
from vyro_controller.types import Action, SignalConfig


def weighted_queue_pressure(
    detector_counts: Mapping[str, int],
    weights: Mapping[str, float] | None = None,
    phase_detector_ids: Sequence[str] = (),
) -> float:
    """Sum weighted queue counts, optionally restricted to a phase's detectors."""
    selected = detector_counts if not phase_detector_ids else {
        detector_id: detector_counts.get(detector_id, 0)
        for detector_id in phase_detector_ids
    }
    pressure = 0.0
    for detector_id, count in selected.items():
        weight = 1.0 if weights is None else weights.get(detector_id, 0.0)
        pressure += float(count) * float(weight)
    return pressure


def phase_pressure(
    phase: int,
    detector_counts: Mapping[str, int],
    detector_weights: Mapping[str, float] | None,
) -> float:
    del phase
    return weighted_queue_pressure(detector_counts, detector_weights)


class PressureController:
    """Select the highest-pressure admissible phase with a switching penalty."""

    def __init__(
        self,
        signals: Mapping[str, SignalConfig] | None = None,
        switching_penalty: float = 0.0,
    ) -> None:
        if switching_penalty < 0:
            raise ValueError("switching_penalty must be non-negative")
        self.signals = dict(signals or {})
        self.switching_penalty = switching_penalty

    def _state_values(
        self,
        state: Any,
    ) -> tuple[str, int, float, Mapping[str, int], Mapping[int, float]]:
        if isinstance(state, SystemState):
            return (
                state.intersection_id,
                state.phase_id,
                state.time_in_phase_s,
                state.detector_counts,
                state.phase_wait_s,
            )
        if isinstance(state, Mapping):
            signal_id = str(state.get("signal_id", state.get("intersection_id", "")))
            phase = int(state.get("phase", state.get("phase_id", 0)))
            elapsed = float(state.get("time_in_phase_s", state.get("elapsed_s", 0)))
            counts = state.get("detector_counts", state.get("queues", {}))
            phase_waits = state.get("phase_wait_s", {})
            if not isinstance(counts, Mapping):
                raise ValueError("detector_counts/queues must be a mapping")
            if not isinstance(phase_waits, Mapping):
                raise ValueError("phase_wait_s must be a mapping")
            return signal_id, phase, elapsed, counts, phase_waits
        raise ValueError("state must be a SystemState or mapping")

    def decide(self, state: Any) -> list[Action]:
        signal_id, current_phase, elapsed, counts, phase_waits = self._state_values(state)
        signal = self.signals.get(signal_id)
        if signal is None:
            return []
        if not any(phase.phase == current_phase for phase in signal.phases):
            return []

        current = next(
            phase for phase in signal.phases if phase.phase == current_phase
        )
        green_phases = [
            phase for phase in signal.phases if phase.kind == "green"
        ]
        if current.kind == "green":
            if (
                current.max_green_s is not None
                and elapsed >= current.max_green_s
            ):
                pressured_alternatives = [
                    phase
                    for phase in green_phases
                    if phase.phase != current_phase
                    and weighted_queue_pressure(
                        counts,
                        None,
                        phase.detector_ids,
                    ) > 0
                ]
                green_order = [
                    phase_id
                    for phase_id in signal.phase_order
                    if any(phase.phase == phase_id for phase in pressured_alternatives)
                ]
                green_order.extend(
                    phase.phase
                    for phase in pressured_alternatives
                    if phase.phase not in green_order
                )
                if green_order:
                    safe_target = apply_safety(
                        signal,
                        green_order[0],
                        current_phase,
                        elapsed,
                    )
                    phase = next(
                        phase for phase in signal.phases
                        if phase.phase == safe_target
                    )
                    return [
                        Action(
                            signal_id=signal_id,
                            phase=safe_target,
                            hold_s=max(phase.min_green_s, 0.001),
                            reason="max_green_cap",
                        )
                    ]

                clearance = next(
                    (
                        phase_id
                        for phase_id in (current.allowed_next or ())
                        if next(
                            phase for phase in signal.phases
                            if phase.phase == phase_id
                        ).kind != "green"
                    ),
                    None,
                )
                if clearance is not None:
                    phase = next(
                        phase for phase in signal.phases
                        if phase.phase == clearance
                    )
                    return [
                        Action(
                            signal_id=signal_id,
                            phase=clearance,
                            hold_s=max(phase.min_green_s, 0.001),
                            reason="max_green_cap",
                        )
                    ]

            starved = [
                phase
                for phase in green_phases
                if phase.phase != current_phase
                and phase.max_wait_s is not None
                and float(phase_waits.get(phase.phase, 0.0)) >= phase.max_wait_s
                and weighted_queue_pressure(
                    counts,
                    None,
                    phase.detector_ids,
                ) > 0
            ]
            if starved:
                target = max(
                    starved,
                    key=lambda phase: (
                        weighted_queue_pressure(
                            counts,
                            None,
                            phase.detector_ids,
                        )
                        * phase.weight,
                        -phase.phase,
                    ),
                )
                safe_target = apply_safety(
                    signal,
                    target.phase,
                    current_phase,
                    elapsed,
                )
                phase = next(
                    phase for phase in signal.phases
                    if phase.phase == safe_target
                )
                return [
                    Action(
                        signal_id=signal_id,
                        phase=safe_target,
                        hold_s=max(phase.min_green_s, 0.001),
                        reason="starvation_protection",
                    )
                ]

        scored: list[tuple[float, int]] = []
        for phase_config in green_phases:
            pressure = weighted_queue_pressure(
                counts,
                None,
                phase_config.detector_ids,
            ) * phase_config.weight
            if phase_config.phase != current_phase:
                pressure -= self.switching_penalty
            scored.append((pressure, phase_config.phase))

        if not scored:
            return []
        target = max(
            scored,
            key=lambda item: (
                item[0],
                item[1] == current_phase,
                -item[1],
            ),
        )[1]
        target = apply_safety(signal, target, current_phase, elapsed)

        phase = next(config for config in signal.phases if config.phase == target)
        reason = "hold_current_phase" if target == current_phase else "queue_pressure"
        return [
            Action(
                signal_id=signal_id,
                phase=target,
                hold_s=(
                    max(phase.min_green_s - elapsed, 0.001)
                    if target == current_phase
                    else max(phase.min_green_s, 0.001)
                ),
                reason=reason,
            )
        ]


class PhaseWaitTracker:
    """Accumulate detector-backed wait time for green phases not being served."""

    def __init__(self, max_elapsed_s: float = 5.0) -> None:
        if max_elapsed_s <= 0:
            raise ValueError("max_elapsed_s must be positive")
        self.max_elapsed_s = max_elapsed_s
        self._last_seen: dict[str, datetime] = {}
        self._waits: dict[str, dict[int, float]] = {}

    def update(self, state: SystemState, signal: SignalConfig) -> SystemState:
        previous = self._last_seen.get(state.intersection_id)
        elapsed = (
            0.0
            if previous is None
            else min(
                max((state.timestamp - previous).total_seconds(), 0.0),
                self.max_elapsed_s,
            )
        )
        waits = self._waits.setdefault(
            state.intersection_id,
            {phase.phase: 0.0 for phase in signal.phases if phase.kind == "green"},
        )
        for phase in signal.phases:
            if phase.kind != "green":
                continue
            queued = weighted_queue_pressure(
                state.detector_counts,
                None,
                phase.detector_ids,
            )
            if phase.phase == state.phase_id or queued <= 0:
                waits[phase.phase] = 0.0
            else:
                waits[phase.phase] = waits.get(phase.phase, 0.0) + elapsed
        self._last_seen[state.intersection_id] = state.timestamp
        return replace(state, phase_wait_s=dict(waits))
