"""Adapt exported SUMO signal programs to the canonical controller schema."""

import math
from collections.abc import Mapping, Sequence
from typing import Any

from vyro_controller.safety import SignalSafety, signal_safety_from_dict
from vyro_controller.types import SignalConfig, parse_signals_config


def _phase_kind(state: str) -> str:
    if "G" in state or "g" in state:
        return "green"
    if "Y" in state or "y" in state:
        return "yellow"
    if "r" in state or "R" in state:
        return "all_red"
    raise ValueError(f"SUMO phase has unsupported state: {state!r}")


def adapt_sumo_signal_records(
    records: Sequence[Mapping[str, Any]],
) -> tuple[dict[str, SignalConfig], dict[str, SignalSafety]]:
    controller_signals: dict[str, dict[str, Any]] = {}
    safety_signals: dict[str, SignalSafety] = {}
    for record in records:
        signal_id = record.get("signal_id")
        raw_phases = record.get("phases")
        if not isinstance(signal_id, str) or not signal_id.strip():
            raise ValueError("SUMO signal records require a signal_id")
        if signal_id in controller_signals:
            raise ValueError(f"duplicate SUMO signal_id: {signal_id}")
        if not isinstance(raw_phases, list) or not raw_phases:
            raise ValueError(f"signal {signal_id} must define SUMO phases")

        approaches = record.get("lanes", record.get("approaches", []))
        if not isinstance(approaches, list) or any(
            not isinstance(value, str) or not value for value in approaches
        ):
            raise ValueError(f"signal {signal_id} has invalid approach detectors")
        phase_detectors = record.get("phase_detectors", {})
        if not isinstance(phase_detectors, Mapping):
            raise ValueError(f"signal {signal_id} has invalid phase_detectors")
        green_count = sum(
            1
            for phase in raw_phases
            if isinstance(phase, Mapping)
            and isinstance(phase.get("state"), str)
            and _phase_kind(phase["state"]) == "green"
        )

        normalized: list[dict[str, Any]] = []
        controller_phases: dict[str, dict[str, Any]] = {}
        green_indices: list[int] = []
        yellow_indices: list[int] = []
        all_red_indices: list[int] = []
        phase_ids: list[int] = []
        for raw_phase in raw_phases:
            if not isinstance(raw_phase, Mapping):
                raise ValueError(f"signal {signal_id} contains an invalid phase")
            phase_id = raw_phase.get("index", raw_phase.get("phase"))
            state = raw_phase.get("state")
            duration = raw_phase.get("duration_s")
            if (
                isinstance(phase_id, bool)
                or not isinstance(phase_id, int)
                or phase_id < 0
                or not isinstance(state, str)
                or isinstance(duration, bool)
                or not isinstance(duration, (int, float))
                or duration <= 0
            ):
                raise ValueError(f"signal {signal_id} contains invalid phase data")
            if phase_id in phase_ids:
                raise ValueError(f"signal {signal_id} has duplicate phase {phase_id}")
            phase_ids.append(phase_id)
            kind = _phase_kind(state)
            duration_s = float(duration)
            green_minimum_s = float(
                raw_phase.get("minimum_green_s", raw_phase.get("min_green_s", duration_s))
            )
            if not math.isfinite(green_minimum_s) or green_minimum_s <= 0:
                raise ValueError(
                    f"signal {signal_id} phase {phase_id} has invalid minimum green"
                )
            if kind == "green":
                green_indices.append(phase_id)
            elif kind == "yellow":
                yellow_indices.append(phase_id)
            else:
                all_red_indices.append(phase_id)

            detectors = phase_detectors.get(str(phase_id), raw_phase.get("detectors"))
            if detectors is None:
                detectors = (
                    approaches
                    if kind == "green" and green_count == 1
                    else []
                )
            if not isinstance(detectors, list) or any(
                not isinstance(value, str) or not value for value in detectors
            ):
                raise ValueError(
                    f"signal {signal_id} phase {phase_id} has invalid detectors"
                )
            normalized.append(
                {
                    "phase": phase_id,
                    "kind": kind,
                    "minimum_green_s": green_minimum_s,
                    "yellow_s": duration_s if kind == "yellow" else 0.0,
                    "all_red_s": duration_s if kind == "all_red" else 0.0,
                    "detectors": detectors,
                }
            )
            controller_phases[str(phase_id)] = {
                "kind": kind,
                "min_green_s": green_minimum_s,
                "yellow_s": duration_s if kind == "yellow" else 0.0,
                "all_red_s": duration_s if kind == "all_red" else 0.0,
                "detectors": detectors,
                "max_wait_s": record.get("max_wait_s", 120.0),
                "max_green_s": record.get("max_green_s", 120.0),
            }

        if not green_indices or not yellow_indices or not all_red_indices:
            raise ValueError(
                f"signal {signal_id} must define green, yellow, and all-red phases"
            )
        if len(green_indices) > 1 and not phase_detectors and any(
            not phase["detectors"] for phase in normalized if phase["kind"] == "green"
        ):
            raise ValueError(
                f"signal {signal_id} needs phase-specific detectors for multiple greens"
            )
        valid_indices = record.get("valid_phase_indices", green_indices)
        if (
            not isinstance(valid_indices, list)
            or not valid_indices
            or any(index not in green_indices for index in valid_indices)
        ):
            raise ValueError(
                f"signal {signal_id} valid_phase_indices must identify green phases"
            )

        ordered_ids = [phase["phase"] for phase in normalized]
        for index, phase in enumerate(normalized):
            phase["allowed_next"] = [ordered_ids[(index + 1) % len(ordered_ids)]]
            controller_phases[str(phase["phase"])]["allowed_next"] = phase[
                "allowed_next"
            ]
        for phase in normalized:
            following = phase["allowed_next"][0]
            next_phase = next(item for item in normalized if item["phase"] == following)
            if phase["kind"] == "green" and next_phase["kind"] != "yellow":
                raise ValueError(
                    f"signal {signal_id} green phase must transition through yellow"
                )
            if phase["kind"] == "yellow" and next_phase["kind"] != "all_red":
                raise ValueError(
                    f"signal {signal_id} yellow phase must transition through all-red"
                )
            if phase["kind"] == "all_red" and next_phase["kind"] != "green":
                raise ValueError(
                    f"signal {signal_id} all-red phase must transition to green"
                )

        controller_signals[signal_id] = {
            "phases": controller_phases,
            "phase_order": ordered_ids,
        }
        safety_signals[signal_id] = signal_safety_from_dict(
            {
                "signal_id": signal_id,
                "phases": normalized,
                "yellow_phase": yellow_indices[0],
                "all_red_phase": all_red_indices[0],
                "max_wait_s": record.get("max_wait_s", 120.0),
                "max_green_s": record.get("max_green_s", 120.0),
            }
        )

    return parse_signals_config({"signals": controller_signals}), safety_signals
