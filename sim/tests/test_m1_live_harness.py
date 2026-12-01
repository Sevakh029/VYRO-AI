import sqlite3
from pathlib import Path

from scripts.run_m1_live import (
    _acknowledged_signals,
    _healthy_interval_failures,
    _last_simulation_time,
    _reconcile_commands,
    _sanitize_text,
)


def test_last_simulation_time_reads_latest_bridge_tick(tmp_path: Path) -> None:
    bridge_log = tmp_path / "bridge.log"
    bridge_log.write_text(
        "INFO bridge_tick sim_time=239.000\nINFO bridge_tick sim_time=240.000\n",
        encoding="utf-8",
    )

    assert _last_simulation_time(bridge_log) == 240.0


def test_diagnostics_redact_local_mqtt_credentials() -> None:
    env = {"MQTT_USERNAME": "vyro_ci", "MQTT_PASSWORD": "sample-secret"}

    sanitized = _sanitize_text(
        "auth failed for vyro_ci; MQTT_PASSWORD=sample-secret",
        env,
    )

    assert "vyro_ci" not in sanitized
    assert "sample-secret" not in sanitized
    assert sanitized.count("[REDACTED]") == 2


def test_missing_database_is_waitable_during_startup(tmp_path: Path) -> None:
    assert _acknowledged_signals(tmp_path / "not-yet-created.db") == set()


def test_reconciliation_classifies_command_lifecycle_by_command_id(
    tmp_path: Path,
) -> None:
    database = tmp_path / "live.db"
    with sqlite3.connect(database) as connection:
        connection.executescript(
            """
            CREATE TABLE published_commands (
                command_id TEXT, signal_id TEXT, published_at TEXT
            );
            CREATE TABLE received_acknowledgments (
                command_id TEXT, applied INTEGER, received_at TEXT
            );
            CREATE TABLE acknowledgement_statuses (
                command_id TEXT, status TEXT, timestamp TEXT
            );
            """
        )
        connection.executemany(
            "INSERT INTO published_commands VALUES (?, ?, ?)",
            [
                ("applied-1", "signal-1", "2026-12-01T10:00:00+00:00"),
                ("rejected-1", "signal-2", "2026-12-01T10:00:01+00:00"),
                ("timeout-1", "signal-3", "2026-12-01T10:00:02+00:00"),
                ("pending-1", "signal-4", "2026-12-01T10:00:03+00:00"),
            ],
        )
        connection.executemany(
            "INSERT INTO received_acknowledgments VALUES (?, ?, ?)",
            [
                ("applied-1", 1, "2026-12-01T10:00:01+00:00"),
                ("rejected-1", 0, "2026-12-01T10:00:02+00:00"),
            ],
        )
        connection.executemany(
            "INSERT INTO acknowledgement_statuses VALUES (?, ?, ?)",
            [
                ("applied-1", "applied", "2026-12-01T10:00:01+00:00"),
                ("rejected-1", "rejected", "2026-12-01T10:00:02+00:00"),
                ("timeout-1", "timeout", "2026-12-01T10:00:08+00:00"),
                ("timeout-1", "delayed_applied", "2026-12-01T10:00:09+00:00"),
            ],
        )

    result = _reconcile_commands(database)

    assert result["published"] == 4
    assert result["missing"] == [
        {
            "command_id": "pending-1",
            "signal_id": "signal-4",
            "published_at": "2026-12-01T10:00:03+00:00",
        }
    ]
    assert result["terminal_statuses"] == {
        "applied": 1,
        "rejected": 1,
        "delayed": 1,
        "publish_failed": 0,
        "timed_out": 1,
        "duplicate": 0,
    }


def test_safety_rejections_are_reconciled_without_masking_delivery_failures() -> None:
    assert _healthy_interval_failures({
        "applied": 12,
        "rejected": 3,
        "delayed": 0,
        "publish_failed": 0,
        "timed_out": 0,
        "duplicate": 0,
    }) == {}

    assert _healthy_interval_failures({
        "applied": 12,
        "rejected": 3,
        "delayed": 0,
        "publish_failed": 1,
        "timed_out": 2,
        "duplicate": 0,
    }) == {"publish_failed": 1, "timed_out": 2}


def test_reconciliation_can_scope_to_healthy_interval(tmp_path: Path) -> None:
    database = tmp_path / "live.db"
    with sqlite3.connect(database) as connection:
        connection.executescript(
            """
            CREATE TABLE published_commands (
                command_id TEXT, signal_id TEXT, published_at TEXT
            );
            CREATE TABLE received_acknowledgments (
                command_id TEXT, applied INTEGER, received_at TEXT
            );
            CREATE TABLE acknowledgement_statuses (
                command_id TEXT, status TEXT, timestamp TEXT
            );
            """
        )
        connection.executemany(
            "INSERT INTO published_commands VALUES (?, ?, ?)",
            [
                ("old", "signal-1", "2026-12-01T09:59:59+00:00"),
                ("new", "signal-1", "2026-12-01T10:00:01+00:00"),
            ],
        )
        connection.execute(
            "INSERT INTO received_acknowledgments VALUES (?, ?, ?)",
            ("new", 1, "2026-12-01T10:00:02+00:00"),
        )

    result = _reconcile_commands(
        database,
        published_after="2026-12-01T10:00:00+00:00",
    )

    assert result["published"] == 1
    assert result["missing"] == []


def test_reconciliation_scopes_statuses_to_broker_shutdown_boundary(
    tmp_path: Path,
) -> None:
    database = tmp_path / "live.db"
    with sqlite3.connect(database) as connection:
        connection.executescript(
            """
            CREATE TABLE published_commands (
                command_id TEXT, signal_id TEXT, published_at TEXT
            );
            CREATE TABLE received_acknowledgments (
                command_id TEXT, applied INTEGER, received_at TEXT
            );
            CREATE TABLE acknowledgement_statuses (
                command_id TEXT, status TEXT, timestamp TEXT
            );
            """
        )
        connection.executemany(
            "INSERT INTO published_commands VALUES (?, ?, ?)",
            [
                ("healthy", "signal-1", "2026-12-01T10:00:01+00:00"),
                ("late-ack", "signal-1", "2026-12-01T10:00:03+00:00"),
                ("after-shutdown", "signal-1", "2026-12-01T10:00:11+00:00"),
            ],
        )
        connection.executemany(
            "INSERT INTO received_acknowledgments VALUES (?, ?, ?)",
            [
                ("healthy", 1, "2026-12-01T10:00:02+00:00"),
                ("late-ack", 1, "2026-12-01T10:00:11+00:00"),
            ],
        )
        connection.executemany(
            "INSERT INTO acknowledgement_statuses VALUES (?, ?, ?)",
            [
                ("healthy", "applied", "2026-12-01T10:00:02+00:00"),
                ("after-shutdown", "publish_failed", "2026-12-01T10:00:12+00:00"),
            ],
        )

    result = _reconcile_commands(
        database,
        published_after="2026-12-01T10:00:00+00:00",
        published_before="2026-12-01T10:00:10+00:00",
        status_after="2026-12-01T10:00:00+00:00",
        status_before="2026-12-01T10:00:10+00:00",
        acknowledgement_before="2026-12-01T10:00:10+00:00",
    )

    assert result["published"] == 2
    assert result["acknowledged"] == 1
    assert [item["command_id"] for item in result["missing"]] == ["late-ack"]
    assert result["terminal_statuses"]["applied"] == 1
    assert result["terminal_statuses"]["publish_failed"] == 0
    assert result["terminal_status_by_id"] == {"healthy": "applied"}
