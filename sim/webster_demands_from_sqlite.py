"""Derive Webster phase flows from persisted vehicle edge transitions."""

from __future__ import annotations

import argparse
import json
import math
import sqlite3
from collections import defaultdict
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from vyro_backend.schemas import VehicleState

VEHICLE_STATE_TOPIC = "vyro/v1/vehicle/state"


def _validate_window(start: datetime, duration_s: float) -> None:
    if start.tzinfo is None or start.utcoffset() != UTC.utcoffset(start):
        raise ValueError("start must be timezone-aware UTC")
    if (
        isinstance(duration_s, bool)
        or not isinstance(duration_s, (int, float))
        or not math.isfinite(duration_s)
        or duration_s <= 0
    ):
        raise ValueError("duration_s must be finite and positive")


def _phase_edges(record: dict[str, Any]) -> dict[int, tuple[str, ...]]:
    raw_phases = record.get("phases")
    if not isinstance(raw_phases, list) or not raw_phases:
        raise ValueError("each signal must define phases")
    green_indices = [
        phase.get("index", phase.get("phase"))
        for phase in raw_phases
        if isinstance(phase, dict)
        and isinstance(phase.get("state"), str)
        and ("G" in phase["state"] or "g" in phase["state"])
    ]
    if any(
        isinstance(index, bool) or not isinstance(index, int) or index < 0
        for index in green_indices
    ):
        raise ValueError("green phases must have non-negative integer indices")
    if len(set(green_indices)) != len(green_indices):
        raise ValueError("green phase indices must be unique")
    valid_indices = record.get("valid_phase_indices", green_indices)
    if (
        not isinstance(valid_indices, list)
        or not valid_indices
        or any(
            isinstance(index, bool)
            or not isinstance(index, int)
            or index not in green_indices
            for index in valid_indices
        )
    ):
        raise ValueError("valid_phase_indices must identify green phases")
    if len(set(valid_indices)) != len(valid_indices):
        raise ValueError("valid_phase_indices must be unique")

    approaches = record.get("approaches")
    phase_detectors = record.get("phase_detectors", {})
    if not isinstance(phase_detectors, dict):
        raise ValueError("phase_detectors must be an object")
    if approaches is None:
        approaches = []
    elif not isinstance(approaches, list) or any(
        not isinstance(edge, str) or not edge for edge in approaches
    ):
        raise ValueError("approaches must contain non-empty edge IDs")
    if len(valid_indices) > 1 and not phase_detectors:
        raise ValueError(
            "multiple green phases require phase-specific edge IDs in phase_detectors"
        )

    result: dict[int, tuple[str, ...]] = {}
    for phase in valid_indices:
        if phase_detectors:
            edges = phase_detectors.get(str(phase), phase_detectors.get(phase))
        else:
            edges = approaches
        if not isinstance(edges, list) or not edges or any(
            not isinstance(edge, str) or not edge for edge in edges
        ):
            raise ValueError(f"phase {phase} must define approach edge IDs")
        result[phase] = tuple(dict.fromkeys(edges))
    return result


def measure_webster_demands(
    database_file: Path,
    signals_file: Path,
    *,
    start: datetime,
    duration_s: float,
) -> list[dict[str, int | float | str]]:
    """Count vehicle entries to configured approach edges during a normal-run window."""
    _validate_window(start, duration_s)
    if not database_file.is_file():
        raise FileNotFoundError(database_file)
    if not signals_file.is_file():
        raise FileNotFoundError(signals_file)
    records = json.loads(signals_file.read_text(encoding="utf-8"))
    if not isinstance(records, list) or not records:
        raise ValueError("signals file must contain a non-empty JSON array")

    edge_phases: dict[str, dict[str, tuple[int, ...]]] = {}
    phase_orders: dict[str, dict[int, tuple[str, ...]]] = {}
    program_ids: dict[str, str] = {}
    for record in records:
        if not isinstance(record, dict):
            raise ValueError("each signal record must be an object")
        signal_id = record.get("signal_id")
        if not isinstance(signal_id, str) or not signal_id:
            raise ValueError("each signal record must have a signal_id")
        if signal_id in edge_phases:
            raise ValueError(f"duplicate signal_id: {signal_id}")
        phase_edges = _phase_edges(record)
        for phase, edges in phase_edges.items():
            for edge in edges:
                edge_phases.setdefault(edge, {}).setdefault(signal_id, tuple())
                current = edge_phases[edge][signal_id]
                edge_phases[edge][signal_id] = (*current, phase)
        phase_orders[signal_id] = phase_edges
        program_id = record.get("program_id", "0")
        if not isinstance(program_id, str) or not program_id:
            raise ValueError(f"signal {signal_id} has an invalid program_id")
        program_ids[signal_id] = program_id

    counts: defaultdict[tuple[str, int], int] = defaultdict(int)
    previous_edges: dict[str, str | None] = {}
    observations_in_window = 0
    window_start = start.astimezone(UTC).timestamp()
    end = window_start + duration_s
    database_uri = database_file.resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(database_uri, uri=True)) as connection:
        rows = connection.execute(
            """
            SELECT payload
            FROM received_messages
            WHERE topic = ? AND valid = 1
            ORDER BY id
            """,
            (VEHICLE_STATE_TOPIC,),
        )
        for (payload,) in rows:
            vehicle = VehicleState.model_validate_json(payload)
            timestamp = vehicle.timestamp
            timestamp_s = timestamp.timestamp()
            if window_start <= timestamp_s < end:
                observations_in_window += 1
            has_previous_edge = vehicle.vehicle_id in previous_edges
            previous_edge = previous_edges.get(vehicle.vehicle_id)
            edge_id = vehicle.edge_id
            if (
                has_previous_edge
                and window_start <= timestamp_s < end
                and edge_id is not None
                and edge_id != previous_edge
            ):
                for signal_id, phase_ids in edge_phases.get(edge_id, {}).items():
                    for phase_id in phase_ids:
                        counts[(signal_id, phase_id)] += 1
            previous_edges[vehicle.vehicle_id] = edge_id

    if not observations_in_window:
        raise ValueError("no valid vehicle-state observations in the selected window")

    return [
        {
            "traffic_light_id": signal_id,
            "program_id": program_ids[signal_id],
            "phase_index": phase_id,
            "flow_veh_per_hour": counts[(signal_id, phase_id)] * 3600 / duration_s,
        }
        for signal_id, phase_edges in phase_orders.items()
        for phase_id in phase_edges
    ]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, required=True)
    parser.add_argument("--signals", type=Path, default=Path("sim/signals.json"))
    parser.add_argument(
        "--start",
        type=lambda value: datetime.fromisoformat(value.replace("Z", "+00:00")),
        required=True,
        help="normal-run window start as an ISO-8601 timestamp with timezone",
    )
    parser.add_argument("--duration-s", type=float, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    demands = measure_webster_demands(
        args.database,
        args.signals,
        start=args.start,
        duration_s=args.duration_s,
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(demands, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {len(demands)} measured phase flows to {args.output}")


if __name__ == "__main__":
    main()
