"""Replay one signal's persisted intersection snapshots through the controller."""

from __future__ import annotations

import argparse
import json
import sqlite3
from contextlib import closing
from pathlib import Path
from typing import TypedDict

from vyro_backend.adapters import intersection_to_state
from vyro_backend.schemas import IntersectionState
from vyro_controller.decide import decide
from vyro_controller.estimator import estimate_state
from vyro_controller.sumo_config import adapt_sumo_signal_records

INTERSECTION_STATE_TOPIC = "vyro/v1/intersection/state"


class ReplayDecision(TypedDict):
    message_id: int
    received_at: str
    timestamp: str
    signal_id: str
    observed_phase: int
    estimated_detector_counts: dict[str, int]
    decisions: list[dict[str, int | float | str]]


def replay_sqlite_snapshots(
    database_file: Path,
    signals_file: Path,
    signal_id: str,
) -> list[ReplayDecision]:
    """Replay valid persisted state messages in insertion order for one signal."""
    if not database_file.is_file():
        raise FileNotFoundError(database_file)
    if not signals_file.is_file():
        raise FileNotFoundError(signals_file)
    if not signal_id.strip():
        raise ValueError("signal_id must not be empty")
    signal_id = signal_id.strip()

    raw_signals = json.loads(signals_file.read_text(encoding="utf-8"))
    if not isinstance(raw_signals, list):
        raise ValueError("signals file must contain a JSON array")
    configs, _ = adapt_sumo_signal_records(raw_signals)
    if signal_id not in configs:
        raise ValueError(f"signal {signal_id!r} is not configured in {signals_file}")

    database_uri = database_file.resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(database_uri, uri=True)) as connection:
        rows = connection.execute(
            """
            SELECT id, payload, received_at
            FROM received_messages
            WHERE topic = ? AND valid = 1
            ORDER BY id
            """,
            (INTERSECTION_STATE_TOPIC,),
        )
        replay: list[ReplayDecision] = []
        for message_id, payload, received_at in rows:
            message = IntersectionState.model_validate_json(payload)
            if message.intersection_id != signal_id:
                continue
            state = estimate_state(intersection_to_state(message))
            actions = decide(state, configs[signal_id])
            replay.append(
                {
                    "message_id": int(message_id),
                    "received_at": str(received_at),
                    "timestamp": state.timestamp.isoformat(),
                    "signal_id": signal_id,
                    "observed_phase": state.phase_id,
                    "estimated_detector_counts": state.detector_counts,
                    "decisions": [
                        {
                            "phase": action.phase,
                            "hold_s": action.hold_s,
                            "reason": action.reason,
                        }
                        for action in actions
                    ],
                }
            )

    if not replay:
        raise ValueError(
            f"database has no valid intersection-state snapshots for signal {signal_id!r}"
        )
    return replay


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, required=True)
    parser.add_argument("--signals", type=Path, default=Path("sim/signals.json"))
    parser.add_argument("--signal", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    replay = replay_sqlite_snapshots(args.database, args.signals, args.signal)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(replay, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"Replayed {len(replay)} snapshots for {args.signal} to {args.output}")


if __name__ == "__main__":
    main()
