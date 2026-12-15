import json
import logging
import sqlite3
import statistics
from collections import deque
from collections.abc import Callable, Iterator
from concurrent.futures import CancelledError, Future, ThreadPoolExecutor
from contextlib import closing, contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from threading import Condition, Lock
from time import monotonic, sleep

from .schemas import ControllerAck, SignalCommand
from .timestamps import utc_now

logger = logging.getLogger(__name__)
WRITE_BATCH_SIZE = 256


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
        max_pending_writes: int | None = None,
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
        self._queue_condition = Condition(self._queue_lock)
        self._pending_write_count = 0
        self.max_pending_writes = (
            max_pending_writes
            if max_pending_writes is not None
            else int(__import__("os").getenv("VYRO_SQLITE_MAX_PENDING_WRITES", "20000"))
        )
        if self.max_pending_writes <= 0:
            raise ValueError("max_pending_writes must be positive")
        self._peak_pending_write_count = 0
        self._writes_completed = 0
        self._write_failures = 0
        self._write_latency_ms: deque[float] = deque(maxlen=10_000)
        self._write_queue_wait_ms: deque[float] = deque(maxlen=10_000)
        self._batch_write_latency_ms: deque[float] = deque(maxlen=10_000)
        self._write_batch: list[_PendingWrite] = []
        self._write_batch_scheduled = False
        self.retention_limit = int(
            __import__("os").getenv("VYRO_LOG_RETENTION_LIMIT", "100000")
        )
        self._retention_cleanup_count = 0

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
        with self._queue_condition:
            while self._pending_write_count >= self.max_pending_writes:
                if self._closed:
                    raise RuntimeError("SQLite logger is closed while waiting for queue capacity")
                self._queue_condition.wait()
            self._pending_write_count += 1
            self._peak_pending_write_count = max(
                self._peak_pending_write_count,
                self._pending_write_count,
            )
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
                    self._queue_condition.notify_all()
                    future.set_exception(exc)
        return future

    def _flush_write_batch(self) -> None:
        sleep(0.01)
        while True:
            with self._queue_lock:
                batch = self._write_batch[:WRITE_BATCH_SIZE]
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
            batch_write_ms = (finished_at - started_at) * 1000
            with self._queue_condition:
                self._batch_write_latency_ms.append(batch_write_ms)
                self._pending_write_count -= len(batch)
                remaining = self._pending_write_count
                self._queue_condition.notify_all()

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
                    failure = RuntimeError("SQLite batch completed without a write result")
                with self._queue_condition:
                    self._write_latency_ms.append(
                        (finished_at - item.submitted_at) * 1000
                    )
                    self._write_queue_wait_ms.append(
                        (started_at - item.submitted_at) * 1000
                    )
                    if failure is None:
                        self._writes_completed += 1
                    else:
                        self._write_failures += 1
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

            with self._queue_condition:
                if self._closed:
                    continue
                if self._write_batch:
                    continue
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
                retention_limit = max(1, self.retention_limit)
                cleanup_interval = max(1, min(1000, retention_limit // 20))
                if (
                    cursor.lastrowid > retention_limit
                    and (cursor.lastrowid - retention_limit) % cleanup_interval == 0
                ):
                    connection.execute(
                        """
                        DELETE FROM received_messages
                        WHERE id <= ?
                        """,
                        (cursor.lastrowid - retention_limit,),
                    )
                    self._retention_cleanup_count += 1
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

    def metrics_snapshot(self) -> dict[str, object]:
        with self._queue_lock:
            pending = self._pending_write_count
            peak_pending = self._peak_pending_write_count
            completed = self._writes_completed
            failures = self._write_failures
            retention_cleanups = self._retention_cleanup_count
            latencies = sorted(self._write_latency_ms)
            queue_waits = sorted(self._write_queue_wait_ms)
            batch_write_latencies = sorted(self._batch_write_latency_ms)

        def percentile(values: list[float], fraction: float) -> float:
            if not values:
                return 0.0
            index = min(len(values) - 1, int((len(values) - 1) * fraction))
            return values[index]

        return {
            "queue_depth": pending,
            "peak_queue_depth": peak_pending,
            "persisted_writes": completed,
            "write_failures": failures,
            "retention_cleanup_count": retention_cleanups,
            "latency_sample_count": len(latencies),
            "latency_mean_ms": statistics.fmean(latencies) if latencies else 0.0,
            "latency_p50_ms": percentile(latencies, 0.50),
            "latency_p95_ms": percentile(latencies, 0.95),
            "latency_max_ms": max(latencies, default=0.0),
            "queue_wait_mean_ms": statistics.fmean(queue_waits) if queue_waits else 0.0,
            "queue_wait_p50_ms": percentile(queue_waits, 0.50),
            "queue_wait_p95_ms": percentile(queue_waits, 0.95),
            "queue_wait_max_ms": max(queue_waits, default=0.0),
            "batch_write_sample_count": len(batch_write_latencies),
            "batch_write_mean_ms": (
                statistics.fmean(batch_write_latencies) if batch_write_latencies else 0.0
            ),
            "batch_write_p50_ms": percentile(batch_write_latencies, 0.50),
            "batch_write_p95_ms": percentile(batch_write_latencies, 0.95),
            "batch_write_max_ms": max(batch_write_latencies, default=0.0),
        }

    def close(self) -> None:
        if self._closed:
            return
        with self._queue_condition:
            self._closed = True
            self._queue_condition.notify_all()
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
