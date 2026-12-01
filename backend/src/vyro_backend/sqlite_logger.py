import json
import logging
import sqlite3
from collections.abc import Callable, Iterator
from concurrent.futures import CancelledError, Future, ThreadPoolExecutor
from contextlib import closing, contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from threading import Lock
from time import monotonic, sleep

from .schemas import ControllerAck, SignalCommand
from .timestamps import utc_now

logger = logging.getLogger(__name__)


@dataclass
class _PendingWrite:
    topic: str
    operation: Callable[[sqlite3.Connection], int]
    future: Future[int]
    submitted_at: float
    queued: int


class SQLiteMessageLogger:
    def __init__(
        self,
        database_path: str | Path,
        received_at: Callable[[], datetime] | None = None,
    ) -> None:
        self.database_path = Path(database_path)
        self._received_at = received_at or utc_now
        self._executor = ThreadPoolExecutor(
            max_workers=1,
            thread_name_prefix="vyro-sqlite-logger",
        )
        self._closed = False
        self.last_error: str | None = None
        self._initialized = False
        self._initialization_lock = Lock()
        self._queue_lock = Lock()
        self._pending_write_count = 0
        self._write_batch: list[_PendingWrite] = []
        self._write_batch_scheduled = False
        self.retention_limit = int(
            __import__("os").getenv("VYRO_LOG_RETENTION_LIMIT", "100000")
        )

    @contextmanager
    def _write_connection(
        self,
        connection: sqlite3.Connection | None,
    ) -> Iterator[sqlite3.Connection]:
        if connection is not None:
            yield connection
            return
        with closing(sqlite3.connect(self.database_path)) as owned_connection:
            owned_connection.execute("PRAGMA busy_timeout = 5000")
            with owned_connection:
                yield owned_connection

    def _submit_persistence(
        self,
        topic: str,
        operation: Callable[[sqlite3.Connection], int],
    ) -> Future[int]:
        submitted_at = monotonic()
        future: Future[int] = Future()
        future.add_done_callback(
            lambda completed: self._report_async_failure(topic, completed)
        )
        with self._queue_lock:
            self._pending_write_count += 1
            queued = self._pending_write_count
            self._write_batch.append(
                _PendingWrite(
                    topic=topic,
                    operation=operation,
                    future=future,
                    submitted_at=submitted_at,
                    queued=queued,
                )
            )
            if not self._write_batch_scheduled:
                self._write_batch_scheduled = True
                try:
                    self._executor.submit(self._flush_write_batch)
                except Exception as exc:
                    self._write_batch.pop()
                    self._write_batch_scheduled = False
                    self._pending_write_count -= 1
                    future.set_exception(exc)
        return future

    def _flush_write_batch(self) -> None:
        sleep(0.01)
        while True:
            with self._queue_lock:
                batch = self._write_batch[:64]
                del self._write_batch[: len(batch)]
                if not batch:
                    self._write_batch_scheduled = False
                    return

            started_at = monotonic()
            results: list[int | None] = [None] * len(batch)
            failures: list[Exception | None] = [None] * len(batch)
            try:
                self.initialize()
                with self._write_connection(None) as connection:
                    connection.execute("BEGIN")
                    for index, item in enumerate(batch):
                        savepoint = f"write_{index}"
                        connection.execute(f"SAVEPOINT {savepoint}")
                        try:
                            results[index] = item.operation(connection)
                        except Exception as exc:
                            failures[index] = exc
                            connection.execute(f"ROLLBACK TO {savepoint}")
                        finally:
                            connection.execute(f"RELEASE {savepoint}")
            except Exception as exc:
                for index, failure in enumerate(failures):
                    if failure is None:
                        failures[index] = exc

            finished_at = monotonic()
            with self._queue_lock:
                self._pending_write_count -= len(batch)
                remaining = self._pending_write_count

            for index, item in enumerate(batch):
                failure = failures[index]
                if failure is not None:
                    item.future.set_exception(failure)
                elif results[index] is not None:
                    item.future.set_result(results[index])
                else:
                    item.future.set_exception(
                        RuntimeError("SQLite batch completed without a write result")
                    )
                if item.topic.startswith("vyro/v1/controller/"):
                    logger.info(
                        "sqlite_persistence topic=%s queue_depth=%d "
                        "queued_at_submit=%d queue_wait_ms=%.3f write_ms=%.3f",
                        item.topic,
                        remaining,
                        item.queued,
                        (started_at - item.submitted_at) * 1000,
                        (finished_at - started_at) * 1000,
                    )

            with self._queue_lock:
                if self._closed:
                    continue
                if self._write_batch:
                    try:
                        self._executor.submit(self._flush_write_batch)
                    except Exception as exc:
                        failed_batch = self._write_batch
                        self._write_batch = []
                        self._write_batch_scheduled = False
                        self._pending_write_count -= len(failed_batch)
                        for item in failed_batch:
                            item.future.set_exception(exc)
                    return
                self._write_batch_scheduled = False
                return

    def initialize(self) -> None:
        if self._initialized:
            return
        with self._initialization_lock:
            if self._initialized:
                return
            try:
                self.database_path.parent.mkdir(parents=True, exist_ok=True)
                with closing(sqlite3.connect(self.database_path)) as connection, connection:
                    connection.execute("PRAGMA busy_timeout = 5000")
                    connection.execute("PRAGMA journal_mode = WAL")
                    connection.execute(
                        """
                        CREATE TABLE IF NOT EXISTS received_messages (
                            id INTEGER PRIMARY KEY AUTOINCREMENT,
                            topic TEXT NOT NULL,
                            payload BLOB NOT NULL,
                            received_at TEXT NOT NULL,
                            schema_version TEXT,
                            valid INTEGER NOT NULL DEFAULT 0,
                            error TEXT
                        )
                        """
                    )
                    columns = {
                        row[1]
                        for row in connection.execute(
                            "PRAGMA table_info(received_messages)"
                        ).fetchall()
                    }
                    if "valid" not in columns:
                        connection.execute(
                            "ALTER TABLE received_messages "
                            "ADD COLUMN valid INTEGER NOT NULL DEFAULT 0"
                        )
                    if "error" not in columns:
                        connection.execute(
                            "ALTER TABLE received_messages ADD COLUMN error TEXT"
                        )
                    connection.execute(
                        """
                        CREATE INDEX IF NOT EXISTS idx_received_messages_topic
                        ON received_messages(topic)
                        """
                    )
                    connection.execute(
                        """
                        CREATE INDEX IF NOT EXISTS idx_received_messages_received_at
                        ON received_messages(received_at)
                        """
                    )
                    connection.execute(
                        """
                        CREATE TABLE IF NOT EXISTS published_commands (
                            id INTEGER PRIMARY KEY AUTOINCREMENT,
                            command_id TEXT NOT NULL UNIQUE,
                            signal_id TEXT NOT NULL,
                            phase INTEGER NOT NULL,
                            hold_s REAL NOT NULL,
                            reason TEXT NOT NULL,
                            ts_utc TEXT NOT NULL,
                            published_at TEXT NOT NULL,
                            schema_version TEXT NOT NULL,
                            payload BLOB NOT NULL
                        )
                        """
                    )
                    connection.execute(
                        """
                        CREATE TABLE IF NOT EXISTS received_acknowledgments (
                            id INTEGER PRIMARY KEY AUTOINCREMENT,
                            command_id TEXT NOT NULL,
                            signal_id TEXT NOT NULL,
                            phase INTEGER NOT NULL,
                            hold_s REAL NOT NULL,
                            applied INTEGER NOT NULL,
                            reason TEXT NOT NULL,
                            ts_utc TEXT NOT NULL,
                            received_at TEXT NOT NULL,
                            schema_version TEXT NOT NULL,
                            payload BLOB NOT NULL,
                            UNIQUE (
                                command_id, ts_utc, applied, reason,
                                signal_id, phase, hold_s
                            )
                        )
                        """
                    )
                    connection.execute(
                        """
                        CREATE TABLE IF NOT EXISTS controller_decisions (
                            id INTEGER PRIMARY KEY AUTOINCREMENT,
                            signal_id TEXT NOT NULL,
                            timestamp TEXT NOT NULL,
                            state_phase INTEGER NOT NULL,
                            time_in_phase_s REAL NOT NULL,
                            pressure_per_phase TEXT NOT NULL,
                            decisions TEXT NOT NULL
                        )
                        """
                    )
                    connection.execute(
                        """
                        CREATE TABLE IF NOT EXISTS acknowledgement_statuses (
                            id INTEGER PRIMARY KEY AUTOINCREMENT,
                            command_id TEXT,
                            status TEXT NOT NULL,
                            reason TEXT NOT NULL,
                            payload TEXT NOT NULL,
                            timestamp TEXT NOT NULL
                        )
                        """
                    )
                self._initialized = True
                self.last_error = None
            except sqlite3.Error as exc:
                self.last_error = str(exc)
                logger.exception("Unable to initialize SQLite message logger")
                raise

    def log_message(
        self,
        topic: str,
        payload: bytes,
        *,
        valid: bool = False,
        error: str | None = None,
        timestamp: datetime | None = None,
        connection: sqlite3.Connection | None = None,
    ) -> int:
        self.initialize()
        timestamp = timestamp or self._received_at()
        if timestamp.tzinfo is None or timestamp.utcoffset() is None:
            raise ValueError("received_at must be timezone-aware")
        received_at = timestamp.astimezone(UTC).isoformat()
        schema_version = self._extract_schema_version(payload)
        try:
            with self._write_connection(connection) as connection:
                cursor = connection.execute(
                    """
                    INSERT INTO received_messages
                        (topic, payload, received_at, schema_version, valid, error)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        topic,
                        sqlite3.Binary(payload),
                        received_at,
                        schema_version,
                        int(valid),
                        error,
                    ),
                )
                if cursor.lastrowid is None:
                    raise RuntimeError("SQLite did not return an ID for the inserted message")
                if cursor.lastrowid > max(1, self.retention_limit):
                    connection.execute(
                        """
                        DELETE FROM received_messages
                        WHERE id NOT IN (
                            SELECT id FROM received_messages
                            ORDER BY id DESC
                            LIMIT ?
                        )
                        """,
                        (max(1, self.retention_limit),),
                    )
                return cursor.lastrowid
        except sqlite3.Error as exc:
            self.last_error = str(exc)
            logger.exception("Failed to persist MQTT message from topic %s", topic)
            raise

    def log_command(
        self,
        command: SignalCommand,
        published_at: datetime | None = None,
        *,
        connection: sqlite3.Connection | None = None,
    ) -> int:
        self.initialize()
        published_at = published_at or datetime.now(UTC)
        payload = command.model_dump_json(by_alias=True).encode("utf-8")
        try:
            with self._write_connection(connection) as connection:
                cursor = connection.execute(
                    """
                    INSERT OR IGNORE INTO published_commands
                        (command_id, signal_id, phase, hold_s, reason, ts_utc,
                         published_at, schema_version, payload)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        command.command_id,
                        command.signal_id,
                        command.phase,
                        command.hold_s,
                        command.reason,
                        command.ts_utc.astimezone(UTC).isoformat(),
                        published_at.isoformat(),
                        command.schema_version,
                        sqlite3.Binary(payload),
                    ),
                )
                del cursor
                row = connection.execute(
                    "SELECT id FROM published_commands WHERE command_id = ?",
                    (command.command_id,),
                ).fetchone()
                if row is None:
                    raise RuntimeError("SQLite did not persist published command")
                return int(row[0])
        except sqlite3.Error as exc:
            self.last_error = str(exc)
            logger.exception("Failed to persist published command %s", command.command_id)
            raise

    def log_acknowledgement(
        self,
        ack: ControllerAck,
        received_at: datetime | None = None,
        *,
        connection: sqlite3.Connection | None = None,
    ) -> int:
        self.initialize()
        received_at = received_at or datetime.now(UTC)
        payload = ack.model_dump_json(by_alias=True).encode("utf-8")
        try:
            with self._write_connection(connection) as connection:
                cursor = connection.execute(
                    """
                    INSERT OR IGNORE INTO received_acknowledgments
                        (command_id, signal_id, phase, hold_s, applied, reason,
                         ts_utc, received_at, schema_version, payload)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        ack.command_id,
                        ack.signal_id,
                        ack.phase,
                        ack.hold_s,
                        int(ack.applied),
                        ack.reason,
                        ack.ts_utc.astimezone(UTC).isoformat(),
                        received_at.isoformat(),
                        ack.schema_version,
                        sqlite3.Binary(payload),
                    ),
                )
                del cursor
                row = connection.execute(
                    "SELECT id FROM received_acknowledgments WHERE command_id = ?",
                    (ack.command_id,),
                ).fetchone()
                if row is None:
                    raise RuntimeError("SQLite did not persist acknowledgment")
                return int(row[0])
        except sqlite3.Error as exc:
            self.last_error = str(exc)
            logger.exception("Failed to persist acknowledgment %s", ack.command_id)
            raise

    def log_decision(
        self,
        decision: dict[str, object],
        *,
        connection: sqlite3.Connection | None = None,
    ) -> int:
        self.initialize()
        try:
            with self._write_connection(connection) as connection:
                cursor = connection.execute(
                    """
                    INSERT INTO controller_decisions
                        (signal_id, timestamp, state_phase, time_in_phase_s,
                         pressure_per_phase, decisions)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        str(decision["signal_id"]),
                        str(decision["timestamp"]),
                        int(decision["state_phase"]),
                        float(decision["time_in_phase_s"]),
                        json.dumps(decision["pressure_per_phase"]),
                        json.dumps(decision["decisions"]),
                    ),
                )
                if cursor.lastrowid is None:
                    raise RuntimeError("SQLite did not persist controller decision")
                return cursor.lastrowid
        except sqlite3.Error as exc:
            self.last_error = str(exc)
            logger.exception("Failed to persist controller decision")
            raise

    def log_acknowledgement_status(
        self,
        status: dict[str, object],
        *,
        connection: sqlite3.Connection | None = None,
    ) -> int:
        self.initialize()
        timestamp_value = status.get("timestamp")
        timestamp = (
            datetime.fromisoformat(str(timestamp_value))
            if timestamp_value is not None
            else datetime.now(UTC)
        )
        if timestamp.tzinfo is None or timestamp.utcoffset() is None:
            raise ValueError("acknowledgement status timestamp must be timezone-aware")
        timestamp = timestamp.astimezone(UTC)
        ack = status.get("ack")
        command_id = (
            str(status.get("command_id"))
            if status.get("command_id") is not None
            else (
                str(ack.get("command_id"))
                if isinstance(ack, dict) and ack.get("command_id") is not None
                else None
            )
        )
        try:
            with self._write_connection(connection) as connection:
                cursor = connection.execute(
                    """
                    INSERT INTO acknowledgement_statuses
                        (command_id, status, reason, payload, timestamp)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (
                        command_id,
                        str(status["status"]),
                        str(status.get("reason", "")),
                        json.dumps(status),
                        timestamp.isoformat(),
                    ),
                )
                if cursor.lastrowid is None:
                    raise RuntimeError("SQLite did not persist acknowledgement status")
                return cursor.lastrowid
        except sqlite3.Error as exc:
            self.last_error = str(exc)
            logger.exception("Failed to persist acknowledgement status")
            raise

    def log_command_async(self, command: SignalCommand) -> Future[int]:
        if self._closed:
            self._reopen()
        published_at = datetime.now(UTC)
        future = self._submit_persistence(
            "vyro/v1/controller/command",
            lambda connection: self.log_command(
                command,
                published_at,
                connection=connection,
            ),
        )
        return future

    def log_acknowledgement_async(self, ack: ControllerAck) -> Future[int]:
        if self._closed:
            self._reopen()
        received_at = datetime.now(UTC)
        future = self._submit_persistence(
            "vyro/v1/controller/ack",
            lambda connection: self.log_acknowledgement(
                ack,
                received_at,
                connection=connection,
            ),
        )
        return future

    def log_decision_async(self, decision: dict[str, object]) -> Future[int]:
        if self._closed:
            self._reopen()
        future = self._submit_persistence(
            "vyro/v1/controller/decision",
            lambda connection: self.log_decision(
                decision,
                connection=connection,
            ),
        )
        return future

    def log_acknowledgement_status_async(
        self,
        status: dict[str, object],
    ) -> Future[int]:
        if self._closed:
            self._reopen()
        timestamped_status = {
            **status,
            "timestamp": datetime.now(UTC).isoformat(),
        }
        future = self._submit_persistence(
            "vyro/v1/controller/ack",
            lambda connection: self.log_acknowledgement_status(
                timestamped_status,
                connection=connection,
            ),
        )
        return future

    def log_async(
        self,
        topic: str,
        payload: bytes,
        *,
        valid: bool = False,
        error: str | None = None,
    ) -> Future[int]:
        if self._closed:
            self._reopen()
        timestamp = self._received_at()
        return self._submit_persistence(
            topic,
            lambda connection: self.log_message(
                topic,
                payload,
                valid=valid,
                error=error,
                timestamp=timestamp,
                connection=connection,
            ),
        )

    def _reopen(self) -> None:
        self._executor = ThreadPoolExecutor(
            max_workers=1,
            thread_name_prefix="vyro-sqlite-logger",
        )
        self._initialized = False
        with self._queue_lock:
            self._closed = False
            self._write_batch = []
            self._write_batch_scheduled = False
            self._pending_write_count = 0

    def _report_async_failure(self, topic: str, future: Future[int]) -> None:
        try:
            future.result()
        except CancelledError:
            logger.error("SQLite persistence task was cancelled for topic %s", topic)
        except Exception as exc:
            self.last_error = str(exc)
            if not isinstance(exc, sqlite3.Error):
                logger.exception(
                    "SQLite persistence task failed for topic %s",
                    topic,
                    exc_info=(type(exc), exc, exc.__traceback__),
                )

    def flush(self, timeout: float | None = None) -> None:
        deadline = None if timeout is None else monotonic() + timeout
        self._executor.submit(lambda: None).result(timeout=timeout)
        while True:
            with self._queue_lock:
                pending = self._pending_write_count
            if pending == 0:
                return
            if deadline is not None:
                remaining = deadline - monotonic()
                if remaining <= 0:
                    raise TimeoutError("SQLite persistence queue did not drain")
                sleep(min(0.01, remaining))
            else:
                sleep(0.01)

    def close(self) -> None:
        if self._closed:
            return
        with self._queue_lock:
            self._closed = True
        self._executor.shutdown(wait=True, cancel_futures=False)

    @staticmethod
    def _extract_schema_version(payload: bytes) -> str | None:
        try:
            data = json.loads(payload)
        except (json.JSONDecodeError, UnicodeDecodeError):
            return None
        if not isinstance(data, dict):
            return None
        for key in ("schema_version", "schemaVersion"):
            value = data.get(key)
            if isinstance(value, (str, int, float)):
                return str(value)
        return None
