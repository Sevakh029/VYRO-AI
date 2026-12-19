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


@dataclass(frozen=True)
class _MessageRecord:
    topic: str
    payload: bytes
    received_at: datetime
    schema_version: str | None
    valid: bool
    error: str | None


@dataclass
class _PendingWrite:
    topic: str
    operation: Callable[[sqlite3.Connection], int] | None
    message_record: _MessageRecord | None
    future: Future[int] | None
    submitted_at: float
    queued: int
    savepoint_required: bool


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
        # Only the single executor worker touches this handle. Synchronous
        # callers retain independently owned connections.
        self._batch_connection: sqlite3.Connection | None = None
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
        operation: Callable[[sqlite3.Connection], int] | None,
        *,
        message_record: _MessageRecord | None = None,
        savepoint_required: bool = True,
    ) -> Future[int]:
        submitted_at = monotonic()
        future: Future[int] = Future()
        future.add_done_callback(
            lambda completed: self._report_async_failure(topic, completed)
        )
        self._enqueue_write(
            _PendingWrite(
                topic=topic,
                operation=operation,
                message_record=message_record,
                future=future,
                submitted_at=submitted_at,
                queued=0,
                savepoint_required=savepoint_required,
            )
        )
        return future

    def _enqueue_write(self, item: _PendingWrite) -> None:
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
            item.queued = self._pending_write_count
            self._write_batch.append(item)
            if not self._write_batch_scheduled:
                self._write_batch_scheduled = True
                try:
                    self._executor.submit(self._flush_write_batch)
                except Exception as exc:
                    self._write_batch.pop()
                    self._write_batch_scheduled = False
                    self._pending_write_count -= 1
                    self._queue_condition.notify_all()
                    if item.future is None:
                        self._write_failures += 1
                        self.last_error = str(exc)
                        logger.exception(
                            "Unable to enqueue SQLite message from topic %s",
                            item.topic,
                        )
                        raise RuntimeError("Unable to enqueue SQLite message") from exc
                    item.future.set_exception(exc)

    def _close_writer(self) -> None:
        connection, self._batch_connection = self._batch_connection, None
        if connection is not None:
            connection.close()

    def _writer(self) -> sqlite3.Connection:
        if self._batch_connection is None:
            self._batch_connection = sqlite3.connect(self.database_path, timeout=5)
        return self._batch_connection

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
            use_savepoints = any(item.savepoint_required for item in batch)
            message_batch = all(item.message_record is not None for item in batch)
            try:
                self.initialize()
                # Commit each batch independently. Reopening the last WAL
                # connection per batch forces repeated close-time checkpoints.
                with self._writer() as connection:
                    connection.execute("BEGIN")
                    if message_batch:
                        self._write_message_batch(connection, batch, results)
                    else:
                        for index, item in enumerate(batch):
                            savepoint = f"write_{index}"
                            if use_savepoints:
                                connection.execute(f"SAVEPOINT {savepoint}")
                            try:
                                if item.message_record is not None:
                                    record = item.message_record
                                    results[index] = self.log_message(
                                        record.topic,
                                        record.payload,
                                        valid=record.valid,
                                        error=record.error,
                                        timestamp=record.received_at,
                                        schema_version=record.schema_version,
                                        connection=connection,
                                    )
                                elif item.operation is not None:
                                    results[index] = item.operation(connection)
                                else:
                                    raise RuntimeError(
                                        "SQLite write has no operation or message record"
                                    )
                            except Exception as exc:
                                if not use_savepoints:
                                    raise
                                failures[index] = exc
                                connection.execute(f"ROLLBACK TO {savepoint}")
                            finally:
                                if use_savepoints:
                                    connection.execute(f"RELEASE {savepoint}")
            except Exception as exc:
                self._close_writer()
                if use_savepoints:
                    for index, failure in enumerate(failures):
                        if failure is None:
                            failures[index] = exc
                else:
                    results = [None] * len(batch)
                    failures = [exc] * len(batch)

            finished_at = monotonic()
            batch_write_ms = (finished_at - started_at) * 1000
            with self._queue_condition:
                self._batch_write_latency_ms.append(batch_write_ms)
                self._pending_write_count -= len(batch)
                remaining = self._pending_write_count
                self._queue_condition.notify_all()

            reported_background_failures: set[int] = set()
            for index, item in enumerate(batch):
                failure = failures[index]
                if failure is not None:
                    if item.future is None:
                        self.last_error = str(failure)
                        if id(failure) not in reported_background_failures:
                            logger.error(
                                "SQLite background persistence failed for topic %s: %s",
                                item.topic,
                                failure,
                            )
                            reported_background_failures.add(id(failure))
                    else:
                        item.future.set_exception(failure)
                elif results[index] is not None:
                    if item.future is not None:
                        item.future.set_result(results[index])
                else:
                    failure = RuntimeError("SQLite batch completed without a write result")
                    if item.future is None:
                        self.last_error = str(failure)
                        logger.error(
                            "SQLite background persistence failed for topic %s: %s",
                            item.topic,
                            failure,
                        )
                    else:
                        item.future.set_exception(failure)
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

    def _message_record_values(
        self,
        record: _MessageRecord,
    ) -> tuple[str, memoryview, str, str | None, int, str | None]:
        if record.received_at.tzinfo is None or record.received_at.utcoffset() is None:
            raise ValueError("received_at must be timezone-aware")
        schema_version = (
            record.schema_version
            if record.schema_version is not None
            else self._extract_schema_version(record.payload)
        )
        return (
            record.topic,
            sqlite3.Binary(record.payload),
            record.received_at.astimezone(UTC).isoformat(),
            schema_version,
            int(record.valid),
            record.error,
        )

    def _cleanup_message_retention(
        self,
        connection: sqlite3.Connection,
        first_id: int,
        last_id: int,
    ) -> None:
        retention_limit = max(1, self.retention_limit)
        cleanup_interval = max(1, min(1000, retention_limit // 20))
        cleanup_ids = [
            row_id
            for row_id in range(first_id, last_id + 1)
            if row_id > retention_limit
            and (row_id - retention_limit) % cleanup_interval == 0
        ]
        if not cleanup_ids:
            return
        connection.execute(
            "DELETE FROM received_messages WHERE id <= ?",
            (cleanup_ids[-1] - retention_limit,),
        )
        with self._queue_lock:
            self._retention_cleanup_count += len(cleanup_ids)

    def _write_message_batch(
        self,
        connection: sqlite3.Connection,
        batch: list[_PendingWrite],
        results: list[int | None],
    ) -> None:
        records = [item.message_record for item in batch]
        if any(record is None for record in records):
            raise RuntimeError("SQLite message batch contains a non-message write")
        message_records = [record for record in records if record is not None]
        values = [self._message_record_values(record) for record in message_records]
        connection.executemany(
            """
            INSERT INTO received_messages
                (topic, payload, received_at, schema_version, valid, error)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            values,
        )
        row = connection.execute("SELECT last_insert_rowid()").fetchone()
        if row is None or row[0] is None:
            raise RuntimeError("SQLite did not return an ID for the message batch")
        last_id = int(row[0])
        first_id = last_id - len(message_records) + 1
        self._cleanup_message_retention(connection, first_id, last_id)
        for index in range(len(batch)):
            results[index] = first_id + index

    def log_message(
        self,
        topic: str,
        payload: bytes,
        *,
        valid: bool = False,
        error: str | None = None,
        timestamp: datetime | None = None,
        schema_version: str | None = None,
        connection: sqlite3.Connection | None = None,
    ) -> int:
        self.initialize()
        timestamp = timestamp or self._received_at()
        if timestamp.tzinfo is None or timestamp.utcoffset() is None:
            raise ValueError("received_at must be timezone-aware")
        values = self._message_record_values(
            _MessageRecord(
                topic=topic,
                payload=payload,
                received_at=timestamp,
                schema_version=schema_version,
                valid=valid,
                error=error,
            )
        )
        try:
            with self._write_connection(connection) as connection:
                cursor = connection.execute(
                    """
                    INSERT INTO received_messages
                        (topic, payload, received_at, schema_version, valid, error)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    values,
                )
                if cursor.lastrowid is None:
                    raise RuntimeError("SQLite did not return an ID for the inserted message")
                self._cleanup_message_retention(
                    connection,
                    cursor.lastrowid,
                    cursor.lastrowid,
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
        schema_version: str | None = None,
    ) -> Future[int]:
        if self._closed:
            self._reopen()
        timestamp = self._received_at()
        return self._submit_persistence(
            topic,
            None,
            message_record=_MessageRecord(
                topic=topic,
                payload=payload,
                received_at=timestamp,
                schema_version=schema_version,
                valid=valid,
                error=error,
            ),
            savepoint_required=False,
        )

    def enqueue_message(
        self,
        topic: str,
        payload: bytes,
        *,
        valid: bool = False,
        error: str | None = None,
        schema_version: str | None = None,
    ) -> None:
        if self._closed:
            self._reopen()
        self._enqueue_write(
            _PendingWrite(
                topic=topic,
                operation=None,
                message_record=_MessageRecord(
                    topic=topic,
                    payload=payload,
                    received_at=self._received_at(),
                    schema_version=schema_version,
                    valid=valid,
                    error=error,
                ),
                future=None,
                submitted_at=monotonic(),
                queued=0,
                savepoint_required=False,
            )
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
        with self._queue_condition:
            if self._closed:
                return
            self._closed = True
            self._queue_condition.notify_all()
            executor = self._executor
            closed = executor.submit(self._close_writer)
        executor.shutdown(wait=True, cancel_futures=False)
        closed.result()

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
