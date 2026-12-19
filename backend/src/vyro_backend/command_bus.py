import logging
import threading
import time
import uuid
from collections import OrderedDict, deque
from collections.abc import Callable
from typing import Protocol

from pydantic import ValidationError

from .schemas import ControllerAck, SignalCommand
from .timestamps import utc_now

logger = logging.getLogger(__name__)

COMMAND_TOPIC = "vyro/v1/controller/command"
ACK_TOPIC = "vyro/v1/controller/ack"


class MQTTBridge(Protocol):
    def publish(self, topic: str, payload: str, qos: int) -> object: ...


class MQTTCommandPublisher:
    def __init__(self, bridge: MQTTBridge) -> None:
        self.bridge = bridge

    def __call__(self, command: SignalCommand) -> object:
        try:
            result = self.bridge.publish(
                COMMAND_TOPIC,
                command.model_dump_json(by_alias=True),
                qos=1,
            )
        except Exception as exc:
            logger.exception("Failed to publish MQTT command %s", command.command_id)
            raise RuntimeError("MQTT command publication failed") from exc
        rc = getattr(result, "rc", 0)
        if rc != 0:
            raise RuntimeError(f"MQTT command publication failed with rc={rc}")
        return result


class CommandBus:
    def __init__(
        self,
        publisher: Callable[[SignalCommand], object],
        timeout_s: float = 2.0,
        command_logger: Callable[[SignalCommand], object] | None = None,
        ack_logger: Callable[[ControllerAck], object] | None = None,
        status_callback: Callable[[dict[str, object]], object] | None = None,
        latency_observer: Callable[[float], None] | None = None,
        history_limit: int = 10_000,
    ) -> None:
        if history_limit <= 0:
            raise ValueError("history_limit must be positive")
        self._history_limit = history_limit
        self._finished: OrderedDict[str, None] = OrderedDict()
        if timeout_s <= 0:
            raise ValueError("timeout_s must be positive")
        self.publisher = publisher
        self.timeout_s = timeout_s
        self.pending: dict[str, SignalCommand] = {}
        self.acks: dict[str, ControllerAck] = {}
        self._lock = threading.Lock()
        self._timers: dict[str, threading.Timer] = {}
        self.fallback_count = 0
        self.latency_samples_s: deque[float] = deque(maxlen=10_000)
        self._published_at: dict[str, float] = {}
        self.statuses: dict[str, dict[str, object]] = {}
        self.command_logger = command_logger
        self.ack_logger = ack_logger
        self.status_callback = status_callback
        self.latency_observer = latency_observer
        self._seen_ack_ids: set[str] = set()

    def _publish_status(self, status: dict[str, object]) -> None:
        acknowledgement = status.get("ack")
        if isinstance(acknowledgement, dict):
            status.setdefault("command_id", acknowledgement.get("command_id"))
            status.setdefault("signal_id", acknowledgement.get("signal_id"))
        status.setdefault("schema_version", "0.2")
        status.setdefault("ts_utc", utc_now().isoformat())
        command_id = status.get("command_id")
        if isinstance(command_id, str) and status["status"] != "pending":
            # SQLite is the durable log. Bound only the in-memory correlation
            # history, never the set of commands awaiting their first outcome.
            with self._lock:
                if command_id not in self.pending:
                    self._finished[command_id] = None
                    if len(self._finished) > self._history_limit:
                        oldest, _ = self._finished.popitem(last=False)
                        self.statuses.pop(oldest, None)
                        self.acks.pop(oldest, None)
                        self._seen_ack_ids.discard(oldest)
                        self._published_at.pop(oldest, None)
        if self.status_callback is not None:
            started = time.monotonic()
            try:
                self.status_callback(status)
            except Exception:
                logger.exception("Failed to publish acknowledgement status over WebSocket")
            finally:
                logger.info(
                    "command_lifecycle status=%s command_id=%s signal_id=%s "
                    "callback_ms=%.3f",
                    status.get("status", "unknown"),
                    status.get("command_id", ""),
                    status.get("signal_id", ""),
                    (time.monotonic() - started) * 1000,
                )

    def publish(
        self,
        signal_id: str,
        phase: int,
        hold_s: float,
        reason: str,
    ) -> SignalCommand:
        command = SignalCommand(
            command_id=str(uuid.uuid4()),
            signal_id=signal_id,
            phase=phase,
            hold_s=hold_s,
            reason=reason,
            ts_utc=utc_now(),
            schema_version="0.2",
        )
        timer = threading.Timer(self.timeout_s, self._fallback, args=(command.command_id,))
        with self._lock:
            self.pending[command.command_id] = command
            pending_status = self.statuses[command.command_id] = {
                "status": "pending",
                "command_id": command.command_id,
                "signal_id": command.signal_id,
                "topic": "vyro/v1/controller/ack",
            }
            self._timers[command.command_id] = timer
        self._publish_status(pending_status)
        self._published_at[command.command_id] = time.monotonic()
        timer.start()
        try:
            publish_started = time.monotonic()
            result = self.publisher(command)
            if result is False:
                raise RuntimeError("MQTT command publication returned failure")
            logger.info(
                "command_published command_id=%s signal_id=%s elapsed_ms=%.3f",
                command.command_id,
                command.signal_id,
                (time.monotonic() - publish_started) * 1000,
            )
        except Exception as exc:
            with self._lock:
                self.pending.pop(command.command_id, None)
                timer.cancel()
                self._timers.pop(command.command_id, None)
                self._published_at.pop(command.command_id, None)
                self.statuses[command.command_id] = {
                    "status": "publish_failed",
                    "command_id": command.command_id,
                    "signal_id": command.signal_id,
                    "reason": str(exc),
                    "topic": "vyro/v1/controller/ack",
                }
            self._publish_status(self.statuses[command.command_id])
            logger.error("Command %s publication failed: %s", command.command_id, exc)
            raise
        if self.command_logger is not None:
            try:
                self.command_logger(command)
            except Exception:
                logger.exception("Failed to log published command %s", command.command_id)
        return command

    def publish_batch(self, commands: list[dict[str, object]]) -> list[SignalCommand]:
        published: list[SignalCommand] = []
        for command in commands:
            published.append(
                self.publish(
                    str(command["signal_id"]),
                    int(command["phase"]),
                    float(command["hold_s"]),
                    str(command["reason"]),
                )
            )
        return published

    def status_snapshot(self) -> dict[str, int]:
        with self._lock:
            return {
                "pending_count": len(self.pending),
                "fallback_count": self.fallback_count,
            }

    def _record_applied_latency(
        self,
        published_at: float | None,
        acknowledged_at: float,
    ) -> None:
        if published_at is None:
            return
        latency_s = max(0.0, acknowledged_at - published_at)
        with self._lock:
            self.latency_samples_s.append(latency_s)
        if self.latency_observer is not None:
            self.latency_observer(latency_s)

    def acknowledge(self, ack: ControllerAck) -> bool:
        acknowledged_at = time.monotonic()
        if self.ack_logger is not None:
            try:
                self.ack_logger(ack)
            except Exception:
                logger.exception("Failed to log acknowledgment %s", ack.command_id)
        with self._lock:
            pending = self.pending.get(ack.command_id)
            mismatch = pending is not None and (
                ack.signal_id != pending.signal_id
                or ack.phase != pending.phase
                or ack.hold_s != pending.hold_s
            )
            duplicate = ack.command_id in self._seen_ack_ids
            if mismatch:
                # Keep the real command and its timer alive until a matching reply arrives.
                status = {
                    "status": "pending",
                    "command_id": ack.command_id,
                    "signal_id": pending.signal_id,
                    "reason": "ignored acknowledgment with mismatched fields",
                    "topic": "vyro/v1/controller/ack",
                }
            elif duplicate:
                status = {
                    "status": "duplicate",
                    "reason": "duplicate acknowledgement ignored",
                    "ack": ack.model_dump(mode="json", by_alias=True),
                    "topic": "vyro/v1/controller/ack",
                }
                self.statuses[ack.command_id] = status
            else:
                self._seen_ack_ids.add(ack.command_id)
                command = self.pending.pop(ack.command_id, None)
                timer = self._timers.pop(ack.command_id, None)
                self.acks[ack.command_id] = ack
        if mismatch:
            logger.error("Acknowledgment fields do not match command %s", ack.command_id)
            self._publish_status(status)
            return False
        if duplicate:
            logger.warning("Received duplicate acknowledgment %s", ack.command_id)
            self._publish_status(status)
            return False
        if timer is not None:
            timer.cancel()
        published_at = self._published_at.pop(ack.command_id, None)
        if command is None:
            prior_status = self.statuses.get(ack.command_id)
            if prior_status is not None and prior_status.get("status") == "timeout":
                if (
                    ack.signal_id != prior_status.get("signal_id")
                    or ack.phase != prior_status.get("phase")
                    or ack.hold_s != prior_status.get("hold_s")
                ):
                    delayed_status = {
                        "status": "rejected",
                        "reason": (
                            "delayed acknowledgment fields do not match "
                            "the timed-out command"
                        ),
                        "command_id": ack.command_id,
                        "signal_id": ack.signal_id,
                        "ack": ack.model_dump(mode="json", by_alias=True),
                        "topic": "vyro/v1/controller/ack",
                    }
                    self.statuses[ack.command_id] = delayed_status
                    logger.error(
                        "Delayed acknowledgment %s does not match the timed-out command",
                        ack.command_id,
                    )
                    self._publish_status(delayed_status)
                    return False
                status = "delayed_applied" if ack.applied else "delayed_rejected"
                delayed_status = {
                    "status": status,
                    "reason": ack.reason,
                    "command_id": ack.command_id,
                    "signal_id": ack.signal_id,
                    "ack": ack.model_dump(mode="json", by_alias=True),
                    "topic": "vyro/v1/controller/ack",
                }
                self.statuses[ack.command_id] = delayed_status
                logger.info("Received delayed acknowledgment %s", ack.command_id)
                if ack.applied:
                    self._record_applied_latency(published_at, acknowledged_at)
                self._publish_status(delayed_status)
                return ack.applied
            self.statuses[ack.command_id] = {
                "status": "unknown",
                "reason": "acknowledgment has no matching pending command",
                "ack": ack.model_dump(mode="json", by_alias=True),
                "topic": "vyro/v1/controller/ack",
            }
            logger.warning("Received unmatched acknowledgment %s", ack.command_id)
            self._publish_status(self.statuses[ack.command_id])
            return False
        prior_status = self.statuses.get(ack.command_id)
        status = "applied" if ack.applied else "rejected"
        if prior_status is not None and prior_status.get("status") == "timeout":
            status = "delayed_applied" if ack.applied else "delayed_rejected"
        self.statuses[ack.command_id] = {
            "status": status,
            "reason": ack.reason,
            "ack": ack.model_dump(mode="json", by_alias=True),
            "topic": "vyro/v1/controller/ack",
        }
        logger.info(
            "Command %s status=%s for signal %s",
            ack.command_id,
            status,
            ack.signal_id,
        )
        terminal_status = self.statuses[ack.command_id]
        terminal_status.setdefault("command_id", ack.command_id)
        terminal_status.setdefault("signal_id", ack.signal_id)
        if ack.applied:
            self._record_applied_latency(published_at, acknowledged_at)
        self._publish_status(terminal_status)
        return ack.applied

    def _fallback(self, command_id: str) -> None:
        with self._lock:
            command = self.pending.pop(command_id, None)
            self._timers.pop(command_id, None)
            if command is not None:
                self.fallback_count += 1
                timeout_status = self.statuses[command_id] = {
                    "status": "timeout",
                    "reason": "acknowledgment timeout",
                    "command_id": command_id,
                    "signal_id": command.signal_id,
                    "phase": command.phase,
                    "hold_s": command.hold_s,
                    "topic": "vyro/v1/controller/ack",
                }
        if command is not None:
            self._publish_status(timeout_status)
            logger.warning(
                "Command %s timed out; signal %s must revert to fixed time",
                command_id,
                command.signal_id,
            )

    def close(self) -> None:
        with self._lock:
            timers = list(self._timers.values())
            self._timers.clear()
            self.pending.clear()
        for timer in timers:
            timer.cancel()


class AcknowledgementHandler:
    def __init__(self, bus: CommandBus) -> None:
        self.bus = bus

    def receive(self, topic: str, payload: bytes) -> bool:
        if topic != ACK_TOPIC:
            return True
        try:
            ack = ControllerAck.model_validate_json(payload)
        except ValidationError as exc:
            logger.warning("Rejected malformed MQTT acknowledgment (%d errors)", exc.error_count())
            return False
        return self.bus.acknowledge(ack)
