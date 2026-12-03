import json
import sqlite3
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from sim.webster_demands_from_sqlite import (
    VEHICLE_STATE_TOPIC,
    measure_webster_demands,
)

START = datetime(2026, 12, 3, 10, tzinfo=UTC)


def _insert_vehicle(
    connection: sqlite3.Connection,
    vehicle_id: str,
    edge_id: str | None,
    timestamp: datetime,
    *,
    valid: int = 1,
) -> None:
    payload = json.dumps(
        {
            "vehicle_id": vehicle_id,
            "latitude": 40.0,
            "longitude": 44.0,
            "speed_mps": 5.0,
            "timestamp": timestamp.isoformat(),
            "edge_id": edge_id,
        }
    ).encode()
    connection.execute(
        """
        INSERT INTO received_messages (topic, payload, received_at, valid)
        VALUES (?, ?, ?, ?)
        """,
        (VEHICLE_STATE_TOPIC, payload, timestamp.isoformat(), valid),
    )


def _write_signals(path: Path, *, multiple_green_phases: bool = False) -> None:
    phases = [
        {"index": 0, "state": "GG"},
        {"index": 1, "state": "yy"},
        {"index": 2, "state": "rr"},
    ]
    valid_phase_indices = [0]
    if multiple_green_phases:
        phases = [
            {"index": 0, "state": "GG"},
            {"index": 1, "state": "yy"},
            {"index": 2, "state": "rr"},
            {"index": 3, "state": "GG"},
            {"index": 4, "state": "yy"},
            {"index": 5, "state": "rr"},
        ]
        valid_phase_indices = [0, 3]
    path.write_text(
        json.dumps(
            [
                {
                    "signal_id": "signal-1",
                    "phases": phases,
                    "valid_phase_indices": valid_phase_indices,
                    "approaches": ["north-edge", "east-edge"],
                }
            ]
        ),
        encoding="utf-8",
    )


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


def test_measures_phase_flow_from_vehicle_edge_transitions_in_time_window(
    tmp_path: Path,
) -> None:
    database = tmp_path / "messages.db"
    signals = tmp_path / "signals.json"
    _write_signals(signals)
    with closing(_create_database(database)) as connection, connection:
        _insert_vehicle(connection, "vehicle-1", "outside", START - timedelta(seconds=1))
        _insert_vehicle(connection, "vehicle-1", "north-edge", START + timedelta(seconds=1))
        _insert_vehicle(connection, "vehicle-1", "north-edge", START + timedelta(seconds=2))
        _insert_vehicle(connection, "vehicle-1", "east-edge", START + timedelta(seconds=3))
        _insert_vehicle(connection, "vehicle-1", "north-edge", START + timedelta(seconds=3600))
        _insert_vehicle(
            connection,
            "invalid-vehicle",
            "north-edge",
            START + timedelta(seconds=2),
            valid=0,
        )

    demands = measure_webster_demands(
        database,
        signals,
        start=START,
        duration_s=3600,
    )

    assert demands == [
        {
            "traffic_light_id": "signal-1",
            "program_id": "0",
            "phase_index": 0,
            "flow_veh_per_hour": 2.0,
        }
    ]


def test_requires_phase_specific_edges_for_multiple_green_phases(
    tmp_path: Path,
) -> None:
    database = tmp_path / "messages.db"
    signals = tmp_path / "signals.json"
    with closing(_create_database(database)) as connection, connection:
        pass
    _write_signals(signals, multiple_green_phases=True)

    with pytest.raises(ValueError, match="phase-specific edge IDs"):
        measure_webster_demands(
            database,
            signals,
            start=START,
            duration_s=3600,
        )


def test_rejects_naive_start_time(tmp_path: Path) -> None:
    database = tmp_path / "messages.db"
    signals = tmp_path / "signals.json"
    with closing(_create_database(database)) as connection, connection:
        pass
    _write_signals(signals)

    with pytest.raises(ValueError, match="timezone-aware"):
        measure_webster_demands(
            database,
            signals,
            start=datetime(2026, 12, 3, 10),
            duration_s=3600,
        )
