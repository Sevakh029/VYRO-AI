"""Replay persisted intersection snapshots through the estimator and controller."""

import argparse
import json
import sqlite3
from pathlib import Path
from typing import TextIO

from vyro_backend.adapters import intersection_to_state
from vyro_backend.schemas import IntersectionState
from vyro_controller.decide import decide
from vyro_controller.estimator import estimate_state
from vyro_controller.pressure import PhaseWaitTracker
from vyro_controller.sumo_config import adapt_sumo_signal_records

TOPIC = "vyro/v1/intersection/state"
ROOT = Path(__file__).resolve().parents[1]


def replay_snapshots(
    database_path: Path,
    signals_path: Path,
    signal_id: str,
    output: TextIO,
) -> int:
    if not signal_id.strip():
        raise ValueError("signal_id must not be empty")
    if not database_path.is_file():
        raise FileNotFoundError(f"SQLite database does not exist: {database_path}")
    if not signals_path.is_file():
        raise FileNotFoundError(f"signal configuration does not exist: {signals_path}")

    records = json.loads(signals_path.read_text(encoding="utf-8"))
    if not isinstance(records, list):
        raise ValueError("signal configuration must contain an array")
    controller_configs, _ = adapt_sumo_signal_records(records)
    config = controller_configs.get(signal_id)
    if config is None:
        raise ValueError(f"signal {signal_id!r} is not configured")
    phase_wait_tracker = PhaseWaitTracker()

    count = 0
    with sqlite3.connect(database_path) as connection:
        rows = connection.execute(
            """
            SELECT payload
            FROM received_messages
            WHERE topic = ? AND valid = 1
            ORDER BY received_at, id
            """,
            (TOPIC,),
        )
        for (payload,) in rows:
            snapshot = IntersectionState.model_validate_json(bytes(payload))
            if snapshot.intersection_id != signal_id:
                continue
            state = phase_wait_tracker.update(
                estimate_state(intersection_to_state(snapshot)),
                config,
            )
            actions = decide(state, config)
            result = {
                "signal_id": signal_id,
                "timestamp": state.timestamp.isoformat(),
                "phase": state.phase_id,
                "time_in_phase_s": state.time_in_phase_s,
                "estimated_queues": state.detector_counts,
                "phase_wait_s": state.phase_wait_s,
                "decisions": [
                    {
                        "phase": action.phase,
                        "hold_s": action.hold_s,
                        "reason": action.reason,
                    }
                    for action in actions
                ],
            }
            output.write(json.dumps(result, sort_keys=True) + "\n")
            count += 1
    return count


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path, help="backend SQLite message database")
    parser.add_argument("signal_id", help="one configured signal to replay")
    parser.add_argument(
        "--signals",
        type=Path,
        default=ROOT / "sim" / "signals.json",
        help="trusted SUMO signal configuration",
    )
    parser.add_argument(
        "--output",
        type=Path,
        help="JSONL destination; defaults to standard output",
    )
    args = parser.parse_args()
    if args.output is None:
        import sys

        replay_snapshots(args.database, args.signals, args.signal_id, sys.stdout)
    else:
        with args.output.open("w", encoding="utf-8", newline="\n") as output:
            replay_snapshots(args.database, args.signals, args.signal_id, output)


if __name__ == "__main__":
    main()
