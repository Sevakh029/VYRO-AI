"""Replay one signal's persisted intersection snapshots through the controller."""

from __future__ import annotations

import argparse
import json
import sqlite3
from contextlib import closing
from pathlib import Path
from typing import TextIO, TypedDict

from vyro_backend.adapters import intersection_to_state
from vyro_backend.schemas import IntersectionState
from vyro_controller.decide import decide
from vyro_controller.estimator import estimate_state
from vyro_controller.pressure import PhaseWaitTracker
from vyro_controller.sumo_config import adapt_sumo_signal_records

INTERSECTION_STATE_TOPIC = "vyro/v1/intersection/state"
ROOT = Path(__file__).resolve().parents[1]


class ReplayDecision(TypedDict):
    message_id: int
    received_at: str
    timestamp: str
    signal_id: str
    observed_phase: int
    time_in_phase_s: float
    estimated_detector_counts: dict[str, int]
    phase_wait_s: dict[int, float]
    decisions: list[dict[str, int | float | str]]


def replay_sqlite_snapshots(
    database_file: Path,
    signals_file: Path,
    signal_id: str,
) -> list[ReplayDecision]:
    """Replay valid persisted state messages in recorded order for one signal."""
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

    phase_wait_tracker = PhaseWaitTracker()
    database_uri = database_file.resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(database_uri, uri=True)) as connection:
        rows = connection.execute(
            """
            SELECT id, payload, received_at
            FROM received_messages
            WHERE topic = ? AND valid = 1
            ORDER BY received_at, id
            """,
            (INTERSECTION_STATE_TOPIC,),
        )
        replay: list[ReplayDecision] = []
        for message_id, payload, received_at in rows:
            message = IntersectionState.model_validate_json(payload)
            if message.intersection_id != signal_id:
                continue
            state = phase_wait_tracker.update(
                estimate_state(intersection_to_state(message)),
                configs[signal_id],
            )
            actions = decide(state, configs[signal_id])
            replay.append(
                {
                    "message_id": int(message_id),
                    "received_at": str(received_at),
                    "timestamp": state.timestamp.isoformat(),
                    "signal_id": signal_id,
                    "observed_phase": state.phase_id,
                    "time_in_phase_s": state.time_in_phase_s,
                    "estimated_detector_counts": state.detector_counts,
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
            )

    if not replay:
        raise ValueError(
            f"database has no valid intersection-state snapshots for signal {signal_id!r}"
        )
    return replay


def replay_snapshots(
    database_path: Path,
    signals_path: Path,
    signal_id: str,
    output: TextIO,
) -> int:
    """Write replay decisions as JSON Lines and return the record count."""
    records = replay_sqlite_snapshots(database_path, signals_path, signal_id)
    for record in records:
        output.write(
            json.dumps(
                {
                    "signal_id": record["signal_id"],
                    "timestamp": record["timestamp"],
                    "phase": record["observed_phase"],
                    "time_in_phase_s": record["time_in_phase_s"],
                    "estimated_queues": record["estimated_detector_counts"],
                    "phase_wait_s": record["phase_wait_s"],
                    "decisions": record["decisions"],
                },
                sort_keys=True,
            )
            + "\n"
        )
    return len(records)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database_arg", nargs="?", type=Path)
    parser.add_argument("signal_arg", nargs="?")
    parser.add_argument("--database", dest="database_option", type=Path)
    parser.add_argument("--signal", dest="signal_option")
    parser.add_argument(
        "--signals",
        type=Path,
        default=ROOT / "sim" / "signals.json",
    )
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()

    if args.database_arg is not None and args.database_option is not None:
        parser.error("specify the database either positionally or with --database")
    if args.signal_arg is not None and args.signal_option is not None:
        parser.error("specify the signal either positionally or with --signal")
    database = args.database_option or args.database_arg
    signal_id = args.signal_option or args.signal_arg
    if database is None or signal_id is None:
        parser.error("provide a database and signal ID")

    if args.database_option is not None or args.signal_option is not None:
        records = replay_sqlite_snapshots(database, args.signals, signal_id)
        if args.output is None:
            print(json.dumps(records, indent=2))
        else:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(
                json.dumps(records, indent=2) + "\n",
                encoding="utf-8",
            )
        return

    import sys

    if args.output is None:
        replay_snapshots(database, args.signals, signal_id, sys.stdout)
    else:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with args.output.open("w", encoding="utf-8", newline="\n") as output:
            replay_snapshots(database, args.signals, signal_id, output)


if __name__ == "__main__":
    main()
