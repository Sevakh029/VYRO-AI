import io
import json
import sqlite3
from datetime import UTC, datetime
from pathlib import Path

from sim.replay_sqlite_snapshots import replay_snapshots


def test_replays_one_signal_through_estimator_and_controller(tmp_path: Path) -> None:
    database = tmp_path / "messages.db"
    signals = tmp_path / "signals.json"
    signals.write_text(
        json.dumps(
            [
                {
                    "signal_id": "signal-1",
                    "max_green_s": 120,
                    "phases": [
                        {"index": 0, "duration_s": 30, "state": "G"},
                        {"index": 1, "duration_s": 4, "state": "y"},
                        {"index": 2, "duration_s": 2, "state": "r"},
                    ],
                    "valid_phase_indices": [0],
                    "approaches": ["north"],
                }
            ]
        ),
        encoding="utf-8",
    )
    payload = json.dumps(
        {
            "signal_id": "signal-1",
            "phase": 0,
            "time_in_phase_s": 10,
            "detector_counts": {"north": 3},
            "ts_utc": datetime(2026, 12, 3, tzinfo=UTC).isoformat(),
        }
    ).encode()
    with sqlite3.connect(database) as connection:
        connection.execute(
            """
            CREATE TABLE received_messages (
                id INTEGER PRIMARY KEY,
                topic TEXT NOT NULL,
                payload BLOB NOT NULL,
                received_at TEXT NOT NULL,
                valid INTEGER NOT NULL
            )
            """
        )
        connection.execute(
            "INSERT INTO received_messages VALUES (?, ?, ?, ?, ?)",
            (1, "vyro/v1/intersection/state", payload, "2026-12-03T00:00:00Z", 1),
        )
        connection.execute(
            "INSERT INTO received_messages VALUES (?, ?, ?, ?, ?)",
            (2, "vyro/v1/intersection/state", payload, "2026-12-03T00:00:01Z", 0),
        )

    output = io.StringIO()
    count = replay_snapshots(database, signals, "signal-1", output)

    rows = [json.loads(line) for line in output.getvalue().splitlines()]
    assert count == 1
    assert rows[0]["estimated_queues"] == {"north": 3}
    assert rows[0]["decisions"] == [
        {"phase": 0, "hold_s": 20.0, "reason": "hold_current_phase"}
    ]
