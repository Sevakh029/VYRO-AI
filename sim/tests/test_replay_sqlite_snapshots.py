import json
import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

import pytest

from sim.replay_sqlite_snapshots import INTERSECTION_STATE_TOPIC, replay_sqlite_snapshots

ROOT = Path(__file__).parents[1]
SIGNAL_ID = "11144080253"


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
    valid: int = 1,
) -> None:
    payload = json.dumps(
        {
            "schema_version": "0.2",
            "signal_id": signal_id,
            "phase": 0,
            "time_in_phase_s": 12,
            "detector_counts": {"-487117469#14_0": 3, "487117469#13_0": 2},
            "ts_utc": datetime(2026, 12, 2, 12, tzinfo=UTC).isoformat(),
        }
    ).encode()
    connection.execute(
        """
        INSERT INTO received_messages (topic, payload, received_at, valid)
        VALUES (?, ?, ?, ?)
        """,
        (
            INTERSECTION_STATE_TOPIC,
            payload,
            datetime(2026, 12, 2, 12, tzinfo=UTC).isoformat(),
            valid,
        ),
    )


def test_replays_valid_snapshots_through_estimator_and_controller(
    tmp_path: Path,
) -> None:
    database = tmp_path / "messages.db"
    with closing(_create_database(database)) as connection, connection:
        _insert_snapshot(connection, "another-signal")
        _insert_snapshot(connection, SIGNAL_ID)
        _insert_snapshot(connection, SIGNAL_ID, valid=0)

    replay = replay_sqlite_snapshots(
        database,
        ROOT / "signals.json",
        SIGNAL_ID,
    )

    assert len(replay) == 1
    assert replay[0]["signal_id"] == SIGNAL_ID
    assert replay[0]["observed_phase"] == 0
    assert replay[0]["estimated_detector_counts"] == {
        "-487117469#14_0": 3,
        "487117469#13_0": 2,
    }
    assert replay[0]["decisions"] == [
        {"phase": 0, "hold_s": 69.0, "reason": "hold_current_phase"}
    ]


def test_replay_requires_valid_snapshots_for_the_requested_signal(
    tmp_path: Path,
) -> None:
    database = tmp_path / "messages.db"
    with closing(_create_database(database)) as connection, connection:
        _insert_snapshot(connection, "another-signal")

    with pytest.raises(ValueError, match="no valid intersection-state snapshots"):
        replay_sqlite_snapshots(database, ROOT / "signals.json", SIGNAL_ID)
