import json
import sqlite3
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from threading import Event

import pytest
from vyro_backend.message_handler import MQTTMessageHandler
from vyro_backend.schemas import ControllerAck, SignalCommand
from vyro_backend.sqlite_logger import SQLiteMessageLogger
from vyro_backend.websocket_manager import WebSocketManager

UTC_TIMESTAMP = datetime(2026, 11, 22, 16, 30, tzinfo=UTC)


def test_database_initializes_and_stores_received_message(tmp_path) -> None:
    database = tmp_path / "messages.db"
    logger = SQLiteMessageLogger(database, received_at=lambda: UTC_TIMESTAMP)
    payload = b'{"vehicle_id":"vehicle-1","schema_version":"0.2"}'

    record_id = logger.log_message("vyro/v1/vehicle/state", payload)
    logger.close()

    with sqlite3.connect(database) as connection:
        row = connection.execute(
            """
            SELECT id, topic, payload, received_at, schema_version
            FROM received_messages
            WHERE id = ?
            """,
            (record_id,),
        ).fetchone()

    assert row == (
        record_id,
        "vyro/v1/vehicle/state",
        payload,
        UTC_TIMESTAMP.isoformat(),
        "0.2",
    )


def test_wal_writer_completes_while_reader_holds_snapshot(tmp_path) -> None:
    database = tmp_path / "concurrent.db"
    logger = SQLiteMessageLogger(database)
    logger.initialize()
    reader = sqlite3.connect(database)
    reader.execute("BEGIN")
    reader.execute("SELECT COUNT(*) FROM received_messages").fetchone()

    future = logger.log_async("vyro/v1/vehicle/state", b"payload")
    assert future.result(timeout=5) > 0

    reader.rollback()
    reader.close()
    logger.close()


def test_flush_waits_for_write_queued_while_batch_is_writing(tmp_path, monkeypatch) -> None:
    logger = SQLiteMessageLogger(tmp_path / "flush.db")
    started = Event()
    release = Event()
    initialize = logger.initialize

    def wait_then_initialize():
        started.set()
        assert release.wait(timeout=5)
        initialize()

    monkeypatch.setattr(logger, "initialize", wait_then_initialize)
    first = logger.log_async("vyro/v1/vehicle/state", b"first")
    assert started.wait(timeout=5)
    second = logger.log_async("vyro/v1/vehicle/state", b"second")

    with ThreadPoolExecutor() as executor:
        flush = executor.submit(logger.flush, timeout=5)
        release.set()
        flush.result(timeout=5)

    assert first.result(timeout=5) > 0
    assert second.result(timeout=5) > 0
    logger.close()


def test_async_batch_keeps_other_writes_when_one_operation_fails(tmp_path) -> None:
    database = tmp_path / "partial-failure.db"
    logger = SQLiteMessageLogger(database)
    first = logger.log_async("vyro/v1/vehicle/state", b"first")
    failed = logger.log_decision_async({})
    last = logger.log_async("vyro/v1/intersection/state", b"last")

    with pytest.raises(KeyError):
        failed.result(timeout=5)
    logger.close()

    with sqlite3.connect(database) as connection:
        rows = connection.execute(
            "SELECT topic, payload FROM received_messages ORDER BY id"
        ).fetchall()
    assert first.result(timeout=5) > 0
    assert last.result(timeout=5) > 0
    assert rows == [
        ("vyro/v1/vehicle/state", b"first"),
        ("vyro/v1/intersection/state", b"last"),
    ]


def test_message_batch_failure_is_reported_without_committing_partial_rows(
    tmp_path,
    monkeypatch,
) -> None:
    import vyro_backend.sqlite_logger as sqlite_logger_module

    database = tmp_path / "message-batch-failure.db"
    logger = SQLiteMessageLogger(database)
    original_sleep = sqlite_logger_module.sleep
    writer_started = Event()
    release_writer = Event()
    original_message_values = logger._message_record_values

    def gate_writer(delay: float) -> None:
        writer_started.set()
        assert release_writer.wait(timeout=5)
        original_sleep(delay)

    def fail_one_message(record: sqlite_logger_module._MessageRecord):
        if record.payload == b"fail":
            raise ValueError("message write failed")
        return original_message_values(record)

    monkeypatch.setattr(sqlite_logger_module, "sleep", gate_writer)
    monkeypatch.setattr(logger, "_message_record_values", fail_one_message)
    first = logger.log_async("vyro/v1/vehicle/state", b"first")
    assert writer_started.wait(timeout=5)
    failed = logger.log_async("vyro/v1/vehicle/state", b"fail")
    last = logger.log_async("vyro/v1/vehicle/state", b"last")
    release_writer.set()

    logger.flush(timeout=5)
    for future in (first, failed, last):
        with pytest.raises(ValueError, match="message write failed"):
            future.result(timeout=5)

    with sqlite3.connect(database) as connection:
        count = connection.execute(
            "SELECT COUNT(*) FROM received_messages"
        ).fetchone()[0]
    logger.close()
    assert count == 0


def test_async_message_uses_provided_schema_version_without_reparsing(
    tmp_path,
    monkeypatch,
) -> None:
    logger = SQLiteMessageLogger(tmp_path / "schema-version.db")

    def unexpected_parse(payload: bytes) -> str | None:
        del payload
        raise AssertionError("schema version should come from the validated model")

    monkeypatch.setattr(logger, "_extract_schema_version", unexpected_parse)
    future = logger.log_async(
        "vyro/v1/vehicle/state",
        b'{"schema_version":"0.2"}',
        valid=True,
        schema_version="0.2",
    )
    future.result(timeout=5)

    with sqlite3.connect(tmp_path / "schema-version.db") as connection:
        version = connection.execute(
            "SELECT schema_version FROM received_messages"
        ).fetchone()[0]
    logger.close()
    assert version == "0.2"


def test_close_drains_queued_writes(tmp_path) -> None:
    database = tmp_path / "close-drain.db"
    logger = SQLiteMessageLogger(database)
    futures = [
        logger.log_async("vyro/v1/vehicle/state", str(index).encode())
        for index in range(10)
    ]

    logger.close()

    assert all(future.result(timeout=5) > 0 for future in futures)
    with sqlite3.connect(database) as connection:
        count = connection.execute("SELECT COUNT(*) FROM received_messages").fetchone()[0]
    assert count == len(futures)


def test_write_queue_applies_backpressure_at_configured_bound(tmp_path, monkeypatch) -> None:
    logger = SQLiteMessageLogger(tmp_path / "bounded.db", max_pending_writes=1)
    started = Event()
    release = Event()
    initialize = logger.initialize

    def wait_then_initialize():
        started.set()
        assert release.wait(timeout=5)
        initialize()

    monkeypatch.setattr(logger, "initialize", wait_then_initialize)
    first = logger.log_async("vyro/v1/vehicle/state", b"first")
    assert started.wait(timeout=5)

    with ThreadPoolExecutor() as executor:
        second = executor.submit(logger.log_async, "vyro/v1/vehicle/state", b"second")
        try:
            time.sleep(0.05)
            assert not second.done()
        finally:
            release.set()
        second_future = second.result(timeout=5)

    assert first.result(timeout=5) > 0
    assert second_future.result(timeout=5) > 0
    metrics = logger.metrics_snapshot()
    assert metrics["peak_queue_depth"] == 1
    assert metrics["queue_depth"] == 0
    assert metrics["persisted_writes"] == 2
    logger.close()


def test_multiple_messages_and_topics_are_separate_records(tmp_path) -> None:
    database = tmp_path / "messages.db"
    logger = SQLiteMessageLogger(database, received_at=lambda: UTC_TIMESTAMP)

    logger.log_async(
        "vyro/v1/vehicle/state",
        b'{"vehicle_id":"vehicle-1","schemaVersion":"v1.0"}',
    )
    logger.log_async(
        "vyro/v1/vehicle/state",
        b'{"vehicle_id":"vehicle-2"}',
    )
    logger.log_async(
        "vyro/v1/intersection/state",
        b'{"intersection_id":"intersection-1"}',
    )
    logger.flush(timeout=5)

    with sqlite3.connect(database) as connection:
        rows = connection.execute(
            """
            SELECT topic, payload, received_at, schema_version
            FROM received_messages
            ORDER BY id
            """
        ).fetchall()

    logger.close()

    assert len(rows) == 3
    assert [row[0] for row in rows] == [
        "vyro/v1/vehicle/state",
        "vyro/v1/vehicle/state",
        "vyro/v1/intersection/state",
    ]
    assert bytes(rows[0][1]) == b'{"vehicle_id":"vehicle-1","schemaVersion":"v1.0"}'
    assert bytes(rows[1][1]) == b'{"vehicle_id":"vehicle-2"}'
    assert bytes(rows[2][1]) == b'{"intersection_id":"intersection-1"}'
    assert all(row[2] == UTC_TIMESTAMP.isoformat() for row in rows)
    assert rows[0][3] == "v1.0"
    assert rows[1][3] is None


def test_malformed_payload_is_preserved_with_no_schema_version(tmp_path) -> None:
    database = tmp_path / "messages.db"
    logger = SQLiteMessageLogger(database)
    payload = b"{malformed"

    logger.log_async("vyro/v1/vehicle/state", payload)
    logger.flush(timeout=5)

    with sqlite3.connect(database) as connection:
        row = connection.execute(
            "SELECT payload, schema_version FROM received_messages"
        ).fetchone()

    logger.close()
    assert bytes(row[0]) == payload
    assert row[1] is None


def test_restart_preserves_existing_records(tmp_path) -> None:
    database = tmp_path / "messages.db"
    first = SQLiteMessageLogger(database)
    first.log_async(
        "vyro/v1/vehicle/state",
        b'{"vehicle_id":"vehicle-before-restart"}',
    )
    first.flush(timeout=5)
    first.close()

    second = SQLiteMessageLogger(database)
    second.log_async(
        "vyro/v1/vehicle/state",
        b'{"vehicle_id":"vehicle-after-restart"}',
    )
    second.flush(timeout=5)

    with sqlite3.connect(database) as connection:
        payloads = [
            bytes(row[0])
            for row in connection.execute(
                "SELECT payload FROM received_messages ORDER BY id"
            ).fetchall()
        ]

    second.close()
    assert payloads == [
        b'{"vehicle_id":"vehicle-before-restart"}',
        b'{"vehicle_id":"vehicle-after-restart"}',
    ]


def test_logger_can_reopen_after_close(tmp_path) -> None:
    logger = SQLiteMessageLogger(tmp_path / "messages.db")
    logger.close()

    future = logger.log_async(
        "vyro/v1/vehicle/state",
        b'{"vehicle_id":"after-reopen"}',
    )
    assert future.result(timeout=5) > 0
    logger.close()


def test_fire_and_forget_message_is_persisted_and_drained(tmp_path) -> None:
    database = tmp_path / "fire-and-forget.db"
    logger = SQLiteMessageLogger(database)

    logger.enqueue_message(
        "vyro/v1/vehicle/state",
        b'{"vehicle_id":"vehicle-1"}',
        valid=True,
        schema_version="0.2",
    )
    logger.flush(timeout=5)

    with sqlite3.connect(database) as connection:
        row = connection.execute(
            "SELECT topic, payload, valid, schema_version FROM received_messages"
        ).fetchone()
    metrics = logger.metrics_snapshot()
    logger.close()

    assert row == (
        "vyro/v1/vehicle/state",
        b'{"vehicle_id":"vehicle-1"}',
        1,
        "0.2",
    )
    assert metrics["queue_depth"] == 0
    assert metrics["persisted_writes"] == 1
    assert metrics["write_failures"] == 0


def test_fire_and_forget_message_persistence_failure_is_reported(
    tmp_path, monkeypatch, caplog
) -> None:
    logger = SQLiteMessageLogger(tmp_path / "fire-and-forget-failure.db")

    def fail_connect(*args, **kwargs):
        del args, kwargs
        raise sqlite3.OperationalError("database unavailable")

    monkeypatch.setattr(sqlite3, "connect", fail_connect)
    logger.enqueue_message("vyro/v1/vehicle/state", b"payload")
    logger.flush(timeout=5)

    assert logger.last_error == "database unavailable"
    assert "SQLite background persistence failed" in caplog.text
    assert logger.metrics_snapshot()["write_failures"] == 1
    logger.close()


def test_logger_retains_only_configured_number_of_messages(tmp_path) -> None:
    logger = SQLiteMessageLogger(tmp_path / "messages.db")
    logger.retention_limit = 3

    for index in range(5):
        logger.log_async(
            "vyro/v1/vehicle/state",
            f'{{"vehicle_id":"vehicle-{index}"}}'.encode(),
        )
    logger.flush(timeout=5)

    with sqlite3.connect(tmp_path / "messages.db") as connection:
        rows = connection.execute(
            "SELECT payload FROM received_messages ORDER BY id"
        ).fetchall()

    logger.close()
    assert len(rows) == 3


def test_retention_cleanup_is_batched_for_large_logs(tmp_path) -> None:
    database = tmp_path / "large-retention.db"
    logger = SQLiteMessageLogger(database)
    logger.retention_limit = 1000

    for index in range(2500):
        logger.log_async("vyro/v1/vehicle/state", str(index).encode())
    logger.flush(timeout=10)

    with sqlite3.connect(database) as connection:
        rows = connection.execute(
            "SELECT payload FROM received_messages ORDER BY id"
        ).fetchall()

    metrics = logger.metrics_snapshot()
    logger.close()
    assert len(rows) == 1000
    assert [bytes(row[0]) for row in rows] == [
        str(index).encode() for index in range(1500, 2500)
    ]
    assert metrics["retention_cleanup_count"] == 30


def test_message_handler_logs_before_validation_and_preserves_messages(tmp_path) -> None:
    database = tmp_path / "messages.db"
    logger = SQLiteMessageLogger(database)
    handler = MQTTMessageHandler(WebSocketManager(), logger)

    valid = json.dumps(
        {
            "vehicle_id": "vehicle-1",
            "latitude": 40.20,
            "longitude": 44.49,
            "speed_mps": 12.5,
            "timestamp": UTC_TIMESTAMP.isoformat(),
        }
    ).encode()
    assert handler("vyro/v1/vehicle/state", valid) == "vehicle-1"
    assert handler("vyro/v1/vehicle/state", b"{malformed") is False
    assert handler("vyro/v1/unknown", b"unknown payload") is False
    logger.flush(timeout=5)

    with sqlite3.connect(database) as connection:
        rows = connection.execute(
            "SELECT topic, payload, valid, error FROM received_messages ORDER BY id"
        ).fetchall()
    logger.close()

    assert len(rows) == 3
    assert rows[0][0] == "vyro/v1/vehicle/state"
    assert bytes(rows[0][1]) == valid
    assert rows[0][2:] == (1, None)
    assert bytes(rows[1][1]) == b"{malformed"
    assert rows[1][2:] == (0, "schema validation failed")
    assert bytes(rows[2][1]) == b"unknown payload"
    assert rows[2][2:] == (0, "unsupported topic")


def test_logger_rejects_naive_received_at(tmp_path) -> None:
    logger = SQLiteMessageLogger(
        tmp_path / "naive.db",
        received_at=lambda: datetime(2026, 11, 22, 16, 30),
    )

    with pytest.raises(ValueError, match="timezone-aware"):
        logger.log_message("vyro/v1/vehicle/state", b"payload")

    logger.close()


def test_acknowledgement_status_uses_event_timestamp(tmp_path) -> None:
    database = tmp_path / "statuses.db"
    logger = SQLiteMessageLogger(database)
    status = {
        "command_id": "command-1",
        "status": "timeout",
        "timestamp": UTC_TIMESTAMP.isoformat(),
    }

    logger.log_acknowledgement_status(status)
    logger.close()

    with sqlite3.connect(database) as connection:
        timestamp, payload = connection.execute(
            "SELECT timestamp, payload FROM acknowledgement_statuses"
        ).fetchone()
    assert timestamp == UTC_TIMESTAMP.isoformat()
    assert json.loads(payload)["timestamp"] == UTC_TIMESTAMP.isoformat()


def test_logger_rejects_naive_acknowledgement_status_timestamp(tmp_path) -> None:
    logger = SQLiteMessageLogger(tmp_path / "naive-status.db")
    status = {
        "command_id": "command-1",
        "status": "timeout",
        "timestamp": "2026-11-22T16:30:00",
    }

    with pytest.raises(ValueError, match="timezone-aware"):
        logger.log_acknowledgement_status(status)

    logger.close()


def test_logger_migrates_preexisting_message_table(tmp_path) -> None:
    database = tmp_path / "previous-schema.db"
    with sqlite3.connect(database) as connection:
        connection.execute(
            """
            CREATE TABLE received_messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                topic TEXT NOT NULL,
                payload BLOB NOT NULL,
                received_at TEXT NOT NULL,
                schema_version TEXT
            )
            """
        )

    logger = SQLiteMessageLogger(database)
    logger.log_message("vyro/v1/vehicle/state", b"payload", valid=True)
    logger.close()

    with sqlite3.connect(database) as connection:
        columns = {
            row[1] for row in connection.execute("PRAGMA table_info(received_messages)")
        }
        row = connection.execute(
            "SELECT valid, error FROM received_messages"
        ).fetchone()

    assert {"valid", "error"} <= columns
    assert row == (1, None)


def test_rate_limited_message_is_logged_as_invalid(tmp_path, monkeypatch) -> None:
    logger = SQLiteMessageLogger(tmp_path / "rate-limited.db")
    handler = MQTTMessageHandler(WebSocketManager(), logger)
    monkeypatch.setattr(handler.rate_limiter, "allow", lambda: False)

    assert handler("vyro/v1/vehicle/state", b"payload") is False
    logger.flush(timeout=5)

    with sqlite3.connect(tmp_path / "rate-limited.db") as connection:
        row = connection.execute(
            "SELECT valid, error FROM received_messages"
        ).fetchone()
    logger.close()

    assert row == (0, "rate limit exceeded")


def test_database_error_is_reported_and_raised(tmp_path, monkeypatch, caplog) -> None:
    database = tmp_path / "messages.db"
    logger = SQLiteMessageLogger(database)

    def fail_connect(*args, **kwargs):
        del args, kwargs
        raise sqlite3.OperationalError("database unavailable")

    monkeypatch.setattr(sqlite3, "connect", fail_connect)

    with pytest.raises(sqlite3.OperationalError, match="database unavailable"):
        logger.log_message("vyro/v1/vehicle/state", b"payload")

    assert "Unable to initialize SQLite message logger" in caplog.text
    assert logger.last_error == "database unavailable"
    logger.close()


def test_async_database_error_is_reported(tmp_path, monkeypatch, caplog) -> None:
    database = tmp_path / "messages.db"
    logger = SQLiteMessageLogger(database)

    def fail_connect(*args, **kwargs):
        del args, kwargs
        raise sqlite3.OperationalError("database unavailable")

    monkeypatch.setattr(sqlite3, "connect", fail_connect)
    future = logger.log_async("vyro/v1/vehicle/state", b"payload")

    with pytest.raises(sqlite3.OperationalError, match="database unavailable"):
        future.result(timeout=5)

    assert logger.last_error == "database unavailable"
    assert "Unable to initialize SQLite message logger" in caplog.text
    logger.close()


def test_command_acknowledgement_correlation_and_duplicate_deduplication(tmp_path) -> None:
    database = tmp_path / "commands.db"
    logger = SQLiteMessageLogger(database)
    timestamp = datetime(2026, 11, 22, 16, 30, tzinfo=UTC)
    command = SignalCommand(
        command_id="command-1",
        signal_id="signal-1",
        phase=2,
        hold_s=15.0,
        reason="queue_pressure",
        ts_utc=timestamp,
    )
    applied = ControllerAck(
        command_id="command-1",
        signal_id="signal-1",
        phase=2,
        hold_s=15.0,
        applied=True,
        reason="phase applied",
        ts_utc=timestamp,
    )

    command_id = logger.log_command(command)
    ack_id = logger.log_acknowledgement(applied)
    duplicate_ack_id = logger.log_acknowledgement(applied)

    with sqlite3.connect(database) as connection:
        command_row = connection.execute(
            """
            SELECT command_id, signal_id, phase, hold_s
            FROM published_commands WHERE id = ?
            """,
            (command_id,),
        ).fetchone()
        ack_row = connection.execute(
            """
            SELECT command_id, applied, reason
            FROM received_acknowledgments WHERE id = ?
            """,
            (ack_id,),
        ).fetchone()
        ack_count = connection.execute(
            "SELECT COUNT(*) FROM received_acknowledgments"
        ).fetchone()[0]

    logger.close()
    assert command_row == ("command-1", "signal-1", 2, 15.0)
    assert ack_row == ("command-1", 1, "phase applied")
    assert ack_id == duplicate_ack_id
    assert ack_count == 1


def test_rejected_acknowledgement_is_stored_separately(tmp_path) -> None:
    database = tmp_path / "rejected.db"
    logger = SQLiteMessageLogger(database)
    timestamp = datetime(2026, 11, 22, 16, 30, tzinfo=UTC)
    rejected = ControllerAck(
        command_id="command-rejected",
        signal_id="signal-1",
        phase=1,
        hold_s=10.0,
        applied=False,
        reason="invalid phase",
        ts_utc=timestamp,
    )

    record_id = logger.log_acknowledgement(rejected)

    with sqlite3.connect(database) as connection:
        row = connection.execute(
            """
            SELECT command_id, applied, reason
            FROM received_acknowledgments WHERE id = ?
            """,
            (record_id,),
        ).fetchone()

    logger.close()
    assert row == ("command-rejected", 0, "invalid phase")


def test_timeout_status_is_persisted_with_command_id(tmp_path) -> None:
    database = tmp_path / "status.db"
    logger = SQLiteMessageLogger(database)

    record_id = logger.log_acknowledgement_status({
        "command_id": "command-timeout",
        "status": "timeout",
        "reason": "acknowledgment timeout",
        "signal_id": "signal-1",
        "topic": "vyro/v1/controller/ack",
    })

    with sqlite3.connect(database) as connection:
        row = connection.execute(
            "SELECT command_id, status, reason FROM acknowledgement_statuses WHERE id = ?",
            (record_id,),
        ).fetchone()

    logger.close()
    assert row == ("command-timeout", "timeout", "acknowledgment timeout")


def test_batch_worker_reuses_connection_and_recovers_after_rollback(tmp_path, monkeypatch):
    database = tmp_path / "transactions.db"
    writer = SQLiteMessageLogger(database)
    writer.initialize()
    original = sqlite3.connect
    opened = []

    def connect(*args, **kwargs):
        opened.append(1)
        return original(*args, **kwargs)

    monkeypatch.setattr(sqlite3, "connect", connect)
    for item in (b"one", b"two"):
        writer.enqueue_message("topic", item, valid=True)
        writer.flush(timeout=5)
    assert len(opened) == 1
    with original(database) as reader:
        assert reader.execute("select count(*) from received_messages").fetchone() == (2,)
    reader.close()
    operation = writer._write_message_batch

    def fail_after_insert(*args):
        operation(*args)
        raise sqlite3.OperationalError("abort batch")

    monkeypatch.setattr(writer, "_write_message_batch", fail_after_insert)
    writer.enqueue_message("topic", b"discard", valid=True)
    writer.flush(timeout=5)
    assert writer.metrics_snapshot()["write_failures"] == 1
    monkeypatch.setattr(writer, "_write_message_batch", operation)
    writer.enqueue_message("topic", b"three", valid=True)
    writer.close()
    assert len(opened) == 2
    assert writer._batch_connection is None
    with original(database) as reader:
        assert reader.execute(
            "select payload from received_messages order by id"
        ).fetchall() == [(b"one",), (b"two",), (b"three",)]
    reader.close()
