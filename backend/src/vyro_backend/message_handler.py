import asyncio
import logging
from threading import Lock
from time import monotonic

from pydantic import ValidationError

from .command_bus import AcknowledgementHandler
from .in_memory_state import InMemoryTrafficState
from .schemas import (
    ControllerAck,
    IntersectionState,
    MetricsSnapshot,
    PreemptionRequest,
    SignalCommand,
    VehicleAdvisory,
    VehicleState,
)
from .sqlite_logger import SQLiteMessageLogger
from .validation import RateLimiter, validate_vehicle_state
from .websocket_manager import WebSocketManager

logger = logging.getLogger(__name__)
MAX_PAYLOAD_BYTES = 1_048_576
MQTT_RATE_LIMIT_BURST_CAPACITY = 5000.0

MESSAGE_SCHEMAS = {
    "vyro/v1/vehicle/state": VehicleState,
    "vyro/v1/intersection/state": IntersectionState,
    "vyro/v1/controller/command": SignalCommand,
    "vyro/v1/controller/ack": ControllerAck,
    "vyro/v1/vehicle/advisory": VehicleAdvisory,
    "vyro/v1/metrics/snapshot": MetricsSnapshot,
    "vyro/v1/preemption/request": PreemptionRequest,
}


class MQTTMessageHandler:
    def __init__(
        self,
        websocket_manager: WebSocketManager,
        sqlite_logger: SQLiteMessageLogger | None = None,
        traffic_state: InMemoryTrafficState | None = None,
        acknowledgement_handler: AcknowledgementHandler | None = None,
    ) -> None:
        self.websocket_manager = websocket_manager
        self.sqlite_logger = sqlite_logger
        self.traffic_state = traffic_state
        self.acknowledgement_handler = acknowledgement_handler
        self.rate_limiter = RateLimiter(
            burst_capacity=MQTT_RATE_LIMIT_BURST_CAPACITY
        )
        self._loop: asyncio.AbstractEventLoop | None = None
        self._loop_lock = Lock()
        self._metrics_lock = Lock()
        self._ingestion_metrics: dict[str, dict[str, int]] = {}

    def activate(self, loop: asyncio.AbstractEventLoop) -> None:
        with self._loop_lock:
            self._loop = loop

    def deactivate(self) -> None:
        with self._loop_lock:
            self._loop = None

    def __call__(
        self,
        topic: str,
        payload: bytes,
        retained: bool = False,
    ) -> bool | str:
        self._record_ingestion(topic, "received")
        if len(payload) > MAX_PAYLOAD_BYTES:
            logger.warning("Rejected oversized MQTT message for topic %s", topic)
            if self.sqlite_logger is not None:
                self.sqlite_logger.enqueue_message(
                    topic, payload, valid=False, error="oversized payload"
                )
            self._record_ingestion(topic, "rejected")
            return False
        if not self.rate_limiter.allow():
            logger.warning("Rejected MQTT message for topic %s due to rate limit", topic)
            if self.sqlite_logger is not None:
                self.sqlite_logger.enqueue_message(
                    topic, payload, valid=False, error="rate limit exceeded"
                )
            self._record_ingestion(topic, "rejected")
            return False
        schema = MESSAGE_SCHEMAS.get(topic)
        if schema is None:
            if self.sqlite_logger is not None:
                self.sqlite_logger.enqueue_message(
                    topic, payload, valid=False, error="unsupported topic"
                )
            self._record_ingestion(topic, "rejected")
            logger.warning("Rejected MQTT message for unsupported topic %s", topic)
            return False

        try:
            message = schema.model_validate_json(payload)
        except ValidationError as exc:
            if self.sqlite_logger is not None:
                self.sqlite_logger.enqueue_message(
                    topic, payload, valid=False, error="schema validation failed"
                )
            self._record_ingestion(topic, "rejected")
            logger.warning(
                "Rejected invalid MQTT message for topic %s (%d validation errors)",
                topic,
                exc.error_count(),
            )
            return False
        if isinstance(message, VehicleState) and not validate_vehicle_state(message):
            if self.sqlite_logger is not None:
                self.sqlite_logger.enqueue_message(
                    topic,
                    payload,
                    valid=False,
                    error="vehicle state rejected",
                    schema_version=message.schema_version,
                )
            self._record_ingestion(topic, "rejected")
            logger.warning("Rejected off-network or impossible vehicle state")
            return False
        if self.sqlite_logger is not None:
            self.sqlite_logger.enqueue_message(
                topic,
                payload,
                valid=True,
                schema_version=message.schema_version,
            )
        if (
            isinstance(message, ControllerAck)
            and self.acknowledgement_handler is not None
        ):
            ack_started = monotonic()
            logger.info(
                "mqtt_ack_handler started command_id=%s signal_id=%s",
                message.command_id,
                message.signal_id,
            )
            accepted = self.acknowledgement_handler.receive(topic, payload)
            logger.info(
                "mqtt_ack_handler finished command_id=%s accepted=%s elapsed_ms=%.3f",
                message.command_id,
                accepted,
                (monotonic() - ack_started) * 1000,
            )

        if self.traffic_state is not None:
            if isinstance(message, VehicleState):
                self.traffic_state.receive_vehicle(message)
            elif isinstance(message, IntersectionState):
                self.traffic_state.receive_intersection(message)
            elif isinstance(message, SignalCommand):
                self.traffic_state.receive_command(message)
        with self._loop_lock:
            loop = self._loop
            if (
                loop is not None
                and loop.is_running()
                and self.websocket_manager.has_connections
            ):
                message_data = message.model_dump(
                    mode="json",
                    by_alias=True,
                    exclude_none=isinstance(message, (MetricsSnapshot, IntersectionState)),
                )
                if retained:
                    message_data["retained"] = True
                loop.call_soon_threadsafe(
                    self._schedule_broadcast,
                    topic,
                    message_data,
                )
        entity_id = getattr(message, "vehicle_id", None) or getattr(
            message, "signal_id", None
        ) or getattr(
            message, "intersection_id", None
        )
        self._record_ingestion(topic, "accepted")
        return entity_id or True

    def _record_ingestion(self, topic: str, outcome: str) -> None:
        with self._metrics_lock:
            metrics = self._ingestion_metrics.setdefault(
                topic,
                {"received": 0, "accepted": 0, "rejected": 0},
            )
            metrics[outcome] += 1

    def ingestion_snapshot(self) -> dict[str, dict[str, int]]:
        with self._metrics_lock:
            return {topic: dict(values) for topic, values in self._ingestion_metrics.items()}

    def _schedule_broadcast(self, topic: str, message: dict[str, object]) -> None:
        asyncio.create_task(self.websocket_manager.broadcast({**message, "topic": topic}))

    def broadcast_status(self, status: dict[str, object]) -> None:
        with self._loop_lock:
            loop = self._loop
        if loop is not None and loop.is_running():
            topic = str(status.get("topic", "vyro/v1/controller/ack"))
            loop.call_soon_threadsafe(
                self._schedule_broadcast,
                topic,
                status,
            )
