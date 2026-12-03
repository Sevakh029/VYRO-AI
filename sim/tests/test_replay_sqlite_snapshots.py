import io
import json
import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

import pytest

from sim.replay_sqlite_snapshots import (
    INTERSECTION_STATE_TOPIC,
    replay_snapshots,
    replay_sqlite_snapshots,
)

SIGNAL_ID = "signal-1"


def _create_database(path: Path) -> sqlite3.Connection:
    connection = sqlite3.connect(path)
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
    return connection


def _insert_snapshot(
    connection: sqlite3.Connection,
    signal_id: str,
    *,
    message_id: int,
    valid: int = 1,
) -> None:
    timestamp = datetime(2026, 12, 3, 10, 0, message_id, tzinfo=UTC)
    payload = json.dumps(
        {
            "schema_version": "0.2",
            "signal_id": signal_id,
            "phase": 0,
            "time_in_phase_s": 12,
            "detector_counts": {"north": 3},
            "timestamp": timestamp.isoformat(),
        }
    ).encode()
    connection.execute(
        """
        INSERT INTO received_messages (id, topic, payload, received_at, valid)
        VALUES (?, ?, ?, ?, ?)
        """,
        (message_id, INTERSECTION_STATE_TOPIC, payload, timestamp.isoformat(), valid),
    )


def _write_signals(path: Path) -> None:
    path.write_text(
        json.dumps(
            [
                {
                    "signal_id": SIGNAL_ID,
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


def test_replays_valid_snapshots_through_estimator_and_controller(
    tmp_path: Path,
) -> None:
    database = tmp_path / "messages.db"
    signals = tmp_path / "signals.json"
    _write_signals(signals)
    with closing(_create_database(database)) as connection, connection:
        _insert_snapshot(connection, "another-signal", message_id=1)
        _insert_snapshot(connection, SIGNAL_ID, message_id=2)
        _insert_snapshot(connection, SIGNAL_ID, message_id=3, valid=0)

    replay = replay_sqlite_snapshots(database, signals, SIGNAL_ID)

    assert len(replay) == 1
    assert replay[0]["signal_id"] == SIGNAL_ID
    assert replay[0]["observed_phase"] == 0
    assert replay[0]["estimated_detector_counts"] == {"north": 3}
    assert replay[0]["phase_wait_s"] == {0: 0.0}
    assert replay[0]["decisions"] == [
        {"phase": 0, "hold_s": 18.0, "reason": "hold_current_phase"}
    ]


def test_replay_json_lines_api_writes_estimated_queues(tmp_path: Path) -> None:
    database = tmp_path / "messages.db"
    signals = tmp_path / "signals.json"
    _write_signals(signals)
    with closing(_create_database(database)) as connection, connection:
        _insert_snapshot(connection, SIGNAL_ID, message_id=1)

    output = io.StringIO()
    count = replay_snapshots(database, signals, SIGNAL_ID, output)

    records = [json.loads(line) for line in output.getvalue().splitlines()]
    assert count == 1
    assert records[0]["estimated_queues"] == {"north": 3}
    assert records[0]["decisions"] == [
        {"phase": 0, "hold_s": 18.0, "reason": "hold_current_phase"}
    ]


def test_replay_requires_valid_snapshots_for_requested_signal(
    tmp_path: Path,
) -> None:
    database = tmp_path / "messages.db"
    signals = tmp_path / "signals.json"
    _write_signals(signals)
    with closing(_create_database(database)) as connection, connection:
        _insert_snapshot(connection, "another-signal", message_id=1)

    with pytest.raises(ValueError, match="no valid intersection-state snapshots"):
        replay_sqlite_snapshots(database, signals, SIGNAL_ID)
