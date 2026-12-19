"""Bridge live TraCI vehicle positions to the VYRO MQTT vehicle-state topic."""

import argparse
import json
import logging
import math
import os
import re
import subprocess
import sys
from collections import deque
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from importlib.metadata import PackageNotFoundError
from importlib.metadata import version as package_version
from pathlib import Path
from threading import Condition, Event, Lock, Thread, get_ident
from time import monotonic, sleep
from typing import Any

import paho.mqtt.client as mqtt
from paho.mqtt.enums import CallbackAPIVersion
from paho.mqtt.properties import Properties
from paho.mqtt.reasoncodes import ReasonCode
from pydantic import ValidationError
from vyro_backend.advisories import ADVISORY_TOPIC, CongestionAdvisoryAgent
from vyro_backend.schemas import (
    ControllerAck,
    IntersectionState,
    MetricsSnapshot,
    SignalCommand,
    VehicleState,
)
from vyro_backend.timestamps import utc_now
from vyro_controller.command_guard import validate_command
from vyro_controller.congestion import CongestionDetector
from vyro_controller.safety import SignalSafety
from vyro_controller.seeds import TUNING_SEEDS
from vyro_controller.state import Action as StateAction
from vyro_controller.state import SystemState
from vyro_controller.sumo_config import adapt_sumo_signal_records

try:
    from .phase_timing import elapsed_phase_seconds
except ImportError:
    from phase_timing import elapsed_phase_seconds

VEHICLE_STATE_TOPIC = "vyro/v1/vehicle/state"
INTERSECTION_STATE_TOPIC = "vyro/v1/intersection/state"
COMMAND_TOPIC = "vyro/v1/controller/command"
ACK_TOPIC = "vyro/v1/controller/ack"
METRICS_TOPIC = "vyro/v1/metrics/snapshot"
logger = logging.getLogger(__name__)


def _load_signals_config(
    signals_file: Path,
) -> tuple[
    dict[str, tuple[int, ...]],
    dict[str, dict[str, tuple[str, ...]]],
    dict[str, SignalSafety],
]:
    if not signals_file.is_file():
        raise FileNotFoundError(f"Signals configuration does not exist: {signals_file}")
    data = json.loads(signals_file.read_text(encoding="utf-8"))
    if isinstance(data, dict):
        data = data.get("signals")
    if not isinstance(data, list):
        raise ValueError("signals.json must contain a signal array")
    safety_configs: dict[str, SignalSafety] = {}
    if all(
        isinstance(record, dict)
        and isinstance(record.get("phases"), list)
        and all(
            isinstance(phase, dict)
            and "state" in phase
            and ("index" in phase or "phase" in phase)
            for phase in record["phases"]
        )
        for record in data
    ):
        _, safety_configs = adapt_sumo_signal_records(data)

    signals: dict[str, tuple[int, ...]] = {}
    approach_lanes: dict[str, dict[str, tuple[str, ...]]] = {}
    for record in data:
        if not isinstance(record, dict):
            raise ValueError("each signals.json record must be a JSON object")
        signal_id = record.get("signal_id")
        valid_indices = record.get("valid_phase_indices")
        phases = record.get("phases")
        if valid_indices is None:
            valid_indices = (
                [
                    phase.get("index", phase.get("phase"))
                    for phase in phases
                    if isinstance(phase, dict)
                ]
                if isinstance(phases, list)
                else None
            )
        if signal_id in safety_configs and isinstance(phases, list):
            valid_indices = [
                phase.get("index", phase.get("phase"))
                for phase in phases
                if isinstance(phase, dict)
            ]
        if not isinstance(signal_id, str) or not signal_id:
            raise ValueError("each signal requires a non-empty signal_id")
        if not isinstance(valid_indices, list):
            raise ValueError(f"signal {signal_id} requires valid_phase_indices")
        if any(
            isinstance(index, bool) or not isinstance(index, int) or index < 0
            for index in valid_indices
        ):
            raise ValueError(f"signal {signal_id} has invalid valid_phase_indices")
        if signal_id in signals:
            raise ValueError(f"duplicate signal_id in signals.json: {signal_id}")
        signals[signal_id] = tuple(valid_indices)

        lanes = record.get("lanes", [])
        if not isinstance(lanes, list) or any(
            not isinstance(lane, str) or not lane for lane in lanes
        ):
            raise ValueError(f"signal {signal_id} has invalid lanes")
        lane_groups: dict[str, list[str]] = {}
        for lane in lanes:
            approach_id, separator, lane_index = lane.rpartition("_")
            if not approach_id or not separator or not lane_index.isdigit():
                raise ValueError(f"signal {signal_id} has invalid lane ID: {lane}")
            if lane in lane_groups.get(approach_id, []):
                raise ValueError(f"signal {signal_id} has duplicate lane ID: {lane}")
            lane_groups.setdefault(approach_id, []).append(lane)
        approach_lanes[signal_id] = {
            approach_id: tuple(sorted(group))
            for approach_id, group in sorted(lane_groups.items())
        }
    return signals, approach_lanes, safety_configs


def load_signals_config(signals_file: Path) -> dict[str, tuple[int, ...]]:
    signals, _, _ = _load_signals_config(signals_file)
    return signals


@dataclass(frozen=True)
class NetworkProjection:
    convert_xy_to_lonlat: Callable[[float, float], tuple[float, float]]

    def position_to_latlon(self, x: float, y: float) -> tuple[float, float]:
        longitude, latitude = self.convert_xy_to_lonlat(x, y)
        return latitude, longitude


class SumoMqttBridge:
    def __init__(
        self,
        projection: NetworkProjection,
        client: mqtt.Client,
        vehicle_type: str = "unknown",
        signals_file: Path | str | None = None,
        metrics_window_size: int = 60,
        command_timeout_seconds: float = 30.0,
        clock: Callable[[], float] = monotonic,
        seed: int | None = None,
        scenario_label: str | None = None,
        approach_speeds: dict[str, float] | None = None,
    ) -> None:
        if not math.isfinite(command_timeout_seconds) or command_timeout_seconds <= 0:
            raise ValueError("command_timeout_seconds must be finite and greater than zero")
        self.seed = seed
        self.scenario_label = scenario_label
        self.fallback_count = 0
        self.approach_speeds = approach_speeds or {}
        self.detector = CongestionDetector()
        self.advisory_agent = CongestionAdvisoryAgent()
        self.congested: list[str] = []
        self.observed: list[str] = []
        self.projection = projection
        self.client = client
        self.vehicle_type = vehicle_type
        self.command_timeout_seconds = command_timeout_seconds
        self._clock = clock
        self.metrics_window_size = max(1, metrics_window_size)
        self._metrics_history: deque[tuple[float, float]] = deque(
            maxlen=self.metrics_window_size
        )
        self.connected = False
        self._connection_result = Event()
        self._connection_error: str | None = None
        if signals_file is None:
            signals_file = Path(__file__).resolve().with_name("signals.json")
        (
            self.signals,
            self.signal_approach_lanes,
            self.signal_safety_configs,
        ) = _load_signals_config(Path(signals_file))
        self._traci: Any | None = None
        self._pending_commands: deque[bytes] = deque()
        self._pending_commands_lock = Condition()
        self._fixed_programs: dict[str, str] = {}
        self._last_valid_command_at: dict[str, float] = {}
        self._last_applied: dict[str, tuple[datetime, str]] = {}
        self._commanded_signals: set[str] = set()
        self._simulation_time = 0.0
        self._active_operation = "initializing"
        self._active_operation_started_at = monotonic()
        self._diagnostics_stop = Event()
        self._diagnostics_thread: Thread | None = None
        self._traci_query_count = 0
        self._traci_query_elapsed_s = 0.0
        self._traci_query_max_s = 0.0
        self._mqtt_publish_count = 0
        self._mqtt_publish_elapsed_s = 0.0
        self._mqtt_publish_failures = 0
        self._callback_count = 0
        self._callback_elapsed_s = 0.0
        self._callbacks_lock = Lock()
        self._active_callbacks: dict[int, tuple[str, float]] = {}

    def attach_traci(self, traci: Any) -> None:
        self.set_traci(traci)

    @property
    def pending_command_count(self) -> int:
        with self._pending_commands_lock:
            return len(self._pending_commands)

    def start_diagnostics(self) -> None:
        if self._diagnostics_thread is not None:
            return
        self._diagnostics_thread = Thread(
            target=self._diagnostics_watchdog,
            name="vyro-bridge-diagnostics",
            daemon=True,
        )
        self._diagnostics_thread.start()

    def stop_diagnostics(self) -> None:
        self._diagnostics_stop.set()
        if self._diagnostics_thread is not None:
            self._diagnostics_thread.join(timeout=2)

    def set_active_operation(self, operation: str) -> None:
        self._active_operation = operation
        self._active_operation_started_at = monotonic()

    def set_simulation_time(self, simulation_time: float) -> None:
        self._simulation_time = simulation_time

    def reset_tick_metrics(self) -> None:
        self._traci_query_count = 0
        self._traci_query_elapsed_s = 0.0
        self._traci_query_max_s = 0.0
        self._mqtt_publish_count = 0
        self._mqtt_publish_elapsed_s = 0.0
        self._mqtt_publish_failures = 0

    def log_tick_metrics(self, **metrics: object) -> None:
        logger.info(
            "bridge_tick pid=%d sim_time=%.3f queue_depth=%d mqtt_connected=%s "
            "traci_queries=%d traci_query_ms=%.3f traci_query_max_ms=%.3f "
            "mqtt_publish_count=%d mqtt_publish_ms=%.3f mqtt_publish_failures=%d "
            "callback_count=%d callback_ms=%.3f details=%s",
            os.getpid(),
            self._simulation_time,
            self.pending_command_count,
            self.connected,
            self._traci_query_count,
            self._traci_query_elapsed_s * 1000,
            self._traci_query_max_s * 1000,
            self._mqtt_publish_count,
            self._mqtt_publish_elapsed_s * 1000,
            self._mqtt_publish_failures,
            self._callback_count,
            self._callback_elapsed_s * 1000,
            json.dumps(metrics, sort_keys=True),
        )
        self._callback_count = 0
        self._callback_elapsed_s = 0.0

    def _diagnostics_watchdog(self) -> None:
        while not self._diagnostics_stop.wait(5):
            elapsed = monotonic() - self._active_operation_started_at
            resources = self._process_resources()
            with self._callbacks_lock:
                active_callbacks = [
                    {
                        "name": name,
                        "elapsed_s": round(monotonic() - started, 3),
                    }
                    for name, started in self._active_callbacks.values()
                ]
            logger.warning(
                "bridge_watchdog pid=%d sim_time=%.3f active_operation=%s "
                "operation_elapsed_s=%.3f queue_depth=%d mqtt_connected=%s "
                "traci_query_count=%d mqtt_publish_count=%d rss_kib=%s threads=%s "
                "active_callbacks=%s",
                os.getpid(),
                self._simulation_time,
                self._active_operation,
                elapsed,
                self.pending_command_count,
                self.connected,
                self._traci_query_count,
                self._mqtt_publish_count,
                resources.get("rss_kib"),
                resources.get("threads"),
                json.dumps(active_callbacks, sort_keys=True),
            )

    @staticmethod
    def _process_resources() -> dict[str, int]:
        status_file = Path("/proc/self/status")
        if not status_file.is_file():
            return {}
        values: dict[str, int] = {}
        for line in status_file.read_text(encoding="utf-8").splitlines():
            if line.startswith("VmRSS:"):
                values["rss_kib"] = int(line.split()[1])
            elif line.startswith("Threads:"):
                values["threads"] = int(line.split()[1])
        return values

    def _traci_query(
        self,
        operation: str,
        function: Callable[..., Any],
        *args: Any,
    ) -> Any:
        previous_operation = self._active_operation
        previous_started_at = self._active_operation_started_at
        self.set_active_operation(f"traci.{operation}")
        started = monotonic()
        try:
            return function(*args)
        finally:
            elapsed = monotonic() - started
            self._traci_query_count += 1
            self._traci_query_elapsed_s += elapsed
            self._traci_query_max_s = max(self._traci_query_max_s, elapsed)
            self._active_operation = previous_operation
            self._active_operation_started_at = previous_started_at

    def _mqtt_publish(self, topic: str, payload: str) -> Any:
        previous_operation = self._active_operation
        previous_started_at = self._active_operation_started_at
        started = monotonic()
        self.set_active_operation(f"mqtt.publish:{topic}")
        try:
            result = self.client.publish(topic, payload, qos=1)
        finally:
            elapsed = monotonic() - started
            self._mqtt_publish_count += 1
            self._mqtt_publish_elapsed_s += elapsed
            self._active_operation = previous_operation
            self._active_operation_started_at = previous_started_at
        if getattr(result, "rc", mqtt.MQTT_ERR_SUCCESS) != mqtt.MQTT_ERR_SUCCESS:
            self._mqtt_publish_failures += 1
        return result

    def on_command(self, client: mqtt.Client, userdata: object, message: mqtt.MQTTMessage) -> None:
        self.on_message(client, userdata, message)

    def apply_command(self, command: SignalCommand) -> ControllerAck:
        result = self.apply_phase_command(self._traci, command) if self._traci else {
            "applied": False,
            "reason": "TraCI bridge is not attached",
            "command_id": command.command_id,
            "signal_id": command.signal_id,
            "phase": command.phase,
            "hold_s": command.hold_s,
        }
        return ControllerAck(
            command_id=command.command_id,
            signal_id=command.signal_id,
            phase=command.phase,
            hold_s=command.hold_s,
            applied=bool(result["applied"]),
            reason=str(result["reason"]),
            ts_utc=utc_now(),
        )

    def check_fixed_time_fallback(self, traci: Any) -> int:
        if self._traci is None and traci is not None:
            self.set_traci(traci)
        return len(self.enforce_command_timeouts())

    def wait_until_connected(self, timeout: float) -> None:
        if not self._connection_result.wait(timeout):
            raise TimeoutError("Timed out waiting for the MQTT broker connection")
        if not self.connected:
            detail = f": {self._connection_error}" if self._connection_error else ""
            raise ConnectionError(f"MQTT broker rejected the connection{detail}")

    def on_connect(
        self,
        client: mqtt.Client,
        userdata: object,
        flags: mqtt.ConnectFlags,
        reason_code: ReasonCode,
        properties: Properties | None,
    ) -> None:
        with self._track_callback("connect") as started:
            del userdata, flags, properties
            if reason_code.is_failure:
                self.connected = False
                self._connection_error = str(reason_code)
            else:
                self.connected = True
                self._connection_error = None
                if client is not None:
                    client.subscribe(COMMAND_TOPIC, qos=1)
            self._connection_result.set()
            self._record_callback("connect", started, reason=str(reason_code))

    def on_disconnect(
        self,
        client: mqtt.Client,
        userdata: object,
        disconnect_flags: mqtt.DisconnectFlags,
        reason_code: ReasonCode,
        properties: Properties | None,
    ) -> None:
        with self._track_callback("disconnect") as started:
            del client, userdata, disconnect_flags, reason_code, properties
            self.connected = False
            self._record_callback("disconnect", started)

    def on_message(
        self,
        client: mqtt.Client,
        userdata: object,
        message: Any,
    ) -> None:
        with self._track_callback("message") as started:
            del client, userdata
            topic = getattr(message, "_topic", getattr(message, "topic", None))
            if isinstance(topic, bytes):
                topic = topic.decode("utf-8")
            if str(topic) != COMMAND_TOPIC:
                self._record_callback("message_ignored", started)
                return
            payload = bytes(message.payload)
            with self._pending_commands_lock:
                self._pending_commands.append(payload)
                self._pending_commands_lock.notify_all()
                depth = len(self._pending_commands)
            self._record_callback("command_received", started, queue_depth=depth)

    def on_publish(
        self,
        client: mqtt.Client,
        userdata: object,
        mid: int,
        reason_code: ReasonCode,
        properties: Properties | None,
    ) -> None:
        with self._track_callback("publish_complete") as started:
            del client, userdata, properties
            self._record_callback(
                "publish_complete",
                started,
                mid=mid,
                reason=str(reason_code),
            )

    @contextmanager
    def _track_callback(self, callback: str) -> Iterator[float]:
        started = monotonic()
        thread_id = get_ident()
        with self._callbacks_lock:
            self._active_callbacks[thread_id] = (callback, started)
        try:
            yield started
        finally:
            with self._callbacks_lock:
                self._active_callbacks.pop(thread_id, None)

    def _record_callback(
        self,
        callback: str,
        started: float,
        **details: object,
    ) -> None:
        elapsed = monotonic() - started
        self._callback_count += 1
        self._callback_elapsed_s += elapsed
        logger.info(
            "bridge_mqtt_callback callback=%s elapsed_ms=%.3f queue_depth=%d details=%s",
            callback,
            elapsed * 1000,
            self.pending_command_count,
            json.dumps(details, sort_keys=True),
        )

    def set_traci(self, traci: Any) -> None:
        self._traci = traci
        self._fixed_programs = {
            signal_id: self._traci_query(
                "trafficlight.getProgram",
                traci.trafficlight.getProgram,
                signal_id,
            )
            for signal_id in self.signals
        }
        self._commanded_signals.clear()
        now = self._clock()
        self._last_valid_command_at = {
            signal_id: now for signal_id in self.signals
        }

    def wait_for_signal_batch(self, timeout_s: float) -> bool:
        """Allow a bounded interval for all signals, without consuming or applying commands."""
        expected = set(self.signal_approach_lanes)
        if not expected or not self.connected:
            return False

        def complete() -> bool:
            if len(self._pending_commands) < len(expected):
                return False
            pending = set()
            for payload in self._pending_commands:
                try:
                    command = SignalCommand.model_validate_json(payload)
                except ValidationError:
                    continue  # The regular handler still sees and rejects the payload.
                pending.add(command.signal_id)
                if expected <= pending:
                    return True
            return False

        with self._pending_commands_lock:
            return self._pending_commands_lock.wait_for(complete, timeout_s)

    def process_pending_commands(self) -> int:
        processed = 0
        if self._traci is None:
            return processed
        started = monotonic()
        with self._pending_commands_lock:
            batch_size = len(self._pending_commands)
        self.set_active_operation("pending_command_batch")
        for _ in range(batch_size):
            with self._pending_commands_lock:
                payload = self._pending_commands.popleft()
            command_started = monotonic()
            result = self.apply_phase_command(self._traci, payload)
            processed += 1
            logger.info(
                "bridge_command command_id=%s signal_id=%s applied=%s "
                "elapsed_ms=%.3f queue_depth=%d",
                result.get("command_id", ""),
                result.get("signal_id", ""),
                result.get("applied", False),
                (monotonic() - command_started) * 1000,
                self.pending_command_count,
            )
        logger.info(
            "bridge_pending_commands snapshot=%d processed=%d remaining=%d elapsed_ms=%.3f",
            batch_size,
            processed,
            self.pending_command_count,
            (monotonic() - started) * 1000,
        )
        self.set_active_operation("bridge_tick")
        return processed

    def apply_phase_command(
        self,
        traci: Any,
        payload: SignalCommand | bytes | dict[str, Any],
        timestamp: datetime | None = None,
    ) -> dict[str, Any]:
        try:
            if isinstance(payload, SignalCommand):
                command = payload
            elif isinstance(payload, bytes):
                command = SignalCommand.model_validate_json(payload)
            else:
                command = SignalCommand.model_validate(payload)
        except ValidationError:
            return {
                "applied": False,
                "reason": "invalid command",
                "command_id": "",
                "signal_id": "",
            }

        signal_id = command.signal_id
        valid_indices = self.signals.get(signal_id)
        if valid_indices is None:
            return self._publish_rejection(
                command,
                f"unknown signal: {signal_id}",
                timestamp,
            )
        if command.phase not in valid_indices:
            return self._publish_rejection(
                command,
                f"invalid phase index {command.phase} for signal {signal_id}",
                timestamp,
            )
        safety_config = self.signal_safety_configs.get(signal_id)
        if safety_config is not None:
            current_phase = int(
                self._traci_query(
                    "trafficlight.getPhase",
                    traci.trafficlight.getPhase,
                    signal_id,
                )
            )
            time_in_phase = float(
                self._traci_query(
                    "trafficlight.getSpentDuration",
                    traci.trafficlight.getSpentDuration,
                    signal_id,
                )
            )
            if time_in_phase < 0:
                raise ValueError(
                    f"negative phase elapsed time for signal {signal_id}: "
                    f"{time_in_phase}"
                )
            state = SystemState(
                intersection_id=signal_id,
                phase_id=current_phase,
                time_in_phase_s=time_in_phase,
                detector_counts={},
                timestamp=command.ts_utc,
            )
            action = StateAction(
                intersection_id=signal_id,
                phase_id=command.phase,
                reason=command.reason,
                timestamp=command.ts_utc,
                hold_s=command.hold_s,
            )
            decision = validate_command(action, state, safety_config)
            if not decision.accepted:
                return self._publish_rejection(
                    command,
                    decision.reason,
                    timestamp,
                )
            age = ((timestamp or utc_now()) - command.ts_utc).total_seconds()
            if abs(age) >= self.command_timeout_seconds:
                return self._publish_rejection(command, "outside command time window", timestamp)
            previous = self._last_applied.get(signal_id)
            if previous and (command.ts_utc <= previous[0] or command.command_id == previous[1]):
                return self._publish_rejection(command, "duplicate or older command", timestamp)

        current_phase = self._traci_query(
            "trafficlight.getPhase",
            traci.trafficlight.getPhase,
            signal_id,
        )
        if current_phase != command.phase:
            traci.trafficlight.setPhase(signal_id, command.phase)
        traci.trafficlight.setPhaseDuration(signal_id, command.hold_s)
        self._last_applied[signal_id] = (command.ts_utc, command.command_id)
        self._last_valid_command_at[signal_id] = self._clock()
        self._commanded_signals.add(signal_id)
        return self._publish_ack(
            command,
            True,
            "phase applied",
            timestamp,
        )

    def enforce_command_timeouts(self, now: float | None = None) -> tuple[str, ...]:
        if self._traci is None:
            return ()
        current_time = self._clock() if now is None else now
        reverted: list[str] = []
        for signal_id in tuple(self._commanded_signals):
            last_command_at = self._last_valid_command_at[signal_id]
            if current_time - last_command_at < self.command_timeout_seconds:
                continue
            fixed_program = self._fixed_programs.get(signal_id)
            if fixed_program is not None:
                self.set_active_operation("signal_timeout_enforcement")
                self._traci.trafficlight.setProgram(signal_id, fixed_program)
                self._commanded_signals.remove(signal_id)
                self.fallback_count += 1
                reverted.append(signal_id)
        self.set_active_operation("bridge_tick")
        return tuple(sorted(reverted))

    def _publish_rejection(
        self,
        command: SignalCommand,
        reason: str,
        timestamp: datetime | None,
    ) -> dict[str, Any]:
        return self._publish_ack(command, False, reason, timestamp)

    def _publish_ack(
        self,
        command: SignalCommand,
        applied: bool,
        reason: str,
        timestamp: datetime | None,
    ) -> dict[str, Any]:
        command_id = command.command_id
        ack = ControllerAck(
            command_id=command_id,
            signal_id=command.signal_id,
            phase=command.phase,
            hold_s=command.hold_s,
            applied=applied,
            reason=reason,
            ts_utc=timestamp or utc_now(),
        )
        if self.connected:
            self._mqtt_publish(ACK_TOPIC, ack.model_dump_json(by_alias=True))
        return {
            "command_id": command_id,
            "signal_id": command.signal_id,
            "phase": command.phase,
            "hold_s": command.hold_s,
            "applied": applied,
            "reason": reason,
        }

    def update_congestion(self, samples: dict[str, list[float]]) -> None:
        """Evaluate once per simulated second, independently of MQTT and wall-clock latency."""
        now = datetime.fromtimestamp(self._simulation_time, UTC)
        self.congested = []
        self.observed = []
        for edge, limit in self.approach_speeds.items():
            speeds = samples.get(edge)
            ratio = None
            if speeds and limit > 0:
                self.observed.append(edge)
                ratio = sum(speeds) / len(speeds) / limit
            if self.detector.update(edge, ratio, now):
                self.congested.append(edge)

    def publish_positions(self, traci: Any, timestamp: datetime | None = None) -> int:
        if not self.connected:
            return 0
        started = monotonic()
        self.set_active_operation("vehicle_position_publishing")
        samples: dict[str, list[float]] = {}
        approaches: dict[str, VehicleState] = {}
        published = 0
        current_timestamp = timestamp or utc_now()
        vehicle_ids = self._traci_query(
            "vehicle.getIDList",
            traci.vehicle.getIDList,
        )
        for vehicle_id in vehicle_ids:
            x, y = self._traci_query(
                "vehicle.getPosition",
                traci.vehicle.getPosition,
                vehicle_id,
            )
            latitude, longitude = self.projection.position_to_latlon(x, y)
            speed = float(
                self._traci_query(
                    "vehicle.getSpeed",
                    traci.vehicle.getSpeed,
                    vehicle_id,
                )
            )
            heading = float(
                self._traci_query(
                    "vehicle.getAngle",
                    traci.vehicle.getAngle,
                    vehicle_id,
                )
            )
            edge_id = str(
                self._traci_query(
                    "vehicle.getRoadID",
                    traci.vehicle.getRoadID,
                    vehicle_id,
                )
            )
            state = VehicleState(
                vehicle_id=vehicle_id,
                latitude=latitude,
                longitude=longitude,
                speed_mps=max(0.0, speed),
                heading_deg=heading % 360.0,
                timestamp=current_timestamp,
                vehicle_type=self.vehicle_type,
                edge_id=edge_id if edge_id and not edge_id.startswith(":") else None,
            )
            if edge_id in self.approach_speeds:
                samples.setdefault(edge_id, []).append(state.speed_mps)
                approaches[vehicle_id] = state
            result = self._mqtt_publish(
                VEHICLE_STATE_TOPIC,
                state.model_dump_json(by_alias=True),
            )
            if getattr(result, "rc", mqtt.MQTT_ERR_SUCCESS) == mqtt.MQTT_ERR_SUCCESS:
                published += 1
        self.update_congestion(samples)
        active = set(self.observed).intersection(self.congested)
        for alert in self.advisory_agent.pending(list(approaches.values()), active):
            result = self._mqtt_publish(ADVISORY_TOPIC, alert.model_dump_json(by_alias=True))
            edge = approaches[alert.vehicle_id].edge_id
            if edge and getattr(result, "rc", mqtt.MQTT_ERR_SUCCESS) == mqtt.MQTT_ERR_SUCCESS:
                self.advisory_agent.sent(alert.vehicle_id, edge)
        logger.info(
            "bridge_stage stage=vehicle_positions elapsed_ms=%.3f vehicles=%d published=%d "
            "queue_depth=%d",
            (monotonic() - started) * 1000,
            len(vehicle_ids),
            published,
            self.pending_command_count,
        )
        self.set_active_operation("bridge_tick")
        return published

    def publish_intersection_states(
        self,
        traci: Any,
        timestamp: datetime | None = None,
    ) -> int:
        if not self.connected:
            return 0
        started = monotonic()
        self.set_active_operation("intersection_state_publishing")
        current_timestamp = timestamp or utc_now()
        published = 0
        for signal_id, approach_lanes in self.signal_approach_lanes.items():
            detector_counts = {
                approach_id: sum(
                    self._traci_query(
                        "lane.getLastStepVehicleNumber",
                        traci.lane.getLastStepVehicleNumber,
                        lane_id,
                    )
                    for lane_id in lane_ids
                )
                for approach_id, lane_ids in approach_lanes.items()
            }
            state = IntersectionState(
                intersection_id=signal_id,
                phase_id=self._traci_query(
                    "trafficlight.getPhase",
                    traci.trafficlight.getPhase,
                    signal_id,
                ),
                time_in_phase_s=elapsed_phase_seconds(traci, signal_id),
                detector_counts=detector_counts,
                lane_queue_counts={
                    lane: self._traci_query(
                        "lane.getLastStepHaltingNumber",
                        traci.lane.getLastStepHaltingNumber,
                        lane,
                    )
                    for lanes in approach_lanes.values()
                    for lane in lanes
                },
                timestamp=current_timestamp,
            )
            result = self._mqtt_publish(
                INTERSECTION_STATE_TOPIC,
                state.model_dump_json(by_alias=True),
            )
            if getattr(result, "rc", mqtt.MQTT_ERR_SUCCESS) == mqtt.MQTT_ERR_SUCCESS:
                published += 1
        logger.info(
            "bridge_stage stage=intersection_states elapsed_ms=%.3f signals=%d published=%d "
            "queue_depth=%d",
            (monotonic() - started) * 1000,
            len(self.signal_approach_lanes),
            published,
            self.pending_command_count,
        )
        self.set_active_operation("bridge_tick")
        return published

    def publish_intersections(
        self,
        traci: Any,
        timestamp: datetime | None = None,
    ) -> int:
        if not self.connected:
            return 0
        current_timestamp = timestamp or utc_now()
        lane_counts: dict[str, int] = {}
        for vehicle_id in traci.vehicle.getIDList():
            lane_id = str(traci.vehicle.getLaneID(vehicle_id))
            lane_counts[lane_id] = lane_counts.get(lane_id, 0) + 1

        published = 0
        for signal_id in traci.trafficlight.getIDList():
            controlled_lanes = tuple(
                dict.fromkeys(
                    str(lane_id)
                    for lane_id in traci.trafficlight.getControlledLanes(signal_id)
                )
            )
            state = IntersectionState(
                intersection_id=signal_id,
                phase_id=int(traci.trafficlight.getPhase(signal_id)),
                time_in_phase_s=elapsed_phase_seconds(traci, signal_id),
                detector_counts={
                    lane_id: lane_counts.get(lane_id, 0)
                    for lane_id in controlled_lanes
                },
                timestamp=current_timestamp,
            )
            result = self.client.publish(
                INTERSECTION_STATE_TOPIC,
                state.model_dump_json(by_alias=True),
                qos=1,
            )
            if getattr(result, "rc", mqtt.MQTT_ERR_SUCCESS) == mqtt.MQTT_ERR_SUCCESS:
                published += 1
        return published

    def publish_metrics(
        self,
        traci: Any,
        timestamp: datetime | None = None,
    ) -> int:
        if not self.connected:
            return 0

        started = monotonic()
        self.set_active_operation("metrics_publishing")
        vehicle_ids = self._traci_query(
            "vehicle.getIDList",
            traci.vehicle.getIDList,
        )
        speeds: list[float] = []
        waiting_times: list[float] = []
        stopped_vehicle_count = 0

        for vehicle_id in vehicle_ids:
            speed = max(
                0.0,
                float(
                    self._traci_query(
                        "vehicle.getSpeed",
                        traci.vehicle.getSpeed,
                        vehicle_id,
                    )
                ),
            )
            speeds.append(speed)

            waiting_api = getattr(traci.vehicle, "getWaitingTime", None)
            if callable(waiting_api):
                waiting_time = max(
                    0.0,
                    float(
                        self._traci_query(
                            "vehicle.getWaitingTime",
                            waiting_api,
                            vehicle_id,
                        )
                    ),
                )
            else:
                waiting_api = getattr(traci.vehicle, "getAccumulatedWaitingTime", None)
                waiting_time = (
                    max(
                        0.0,
                        float(
                            self._traci_query(
                                "vehicle.getAccumulatedWaitingTime",
                                waiting_api,
                                vehicle_id,
                            )
                        ),
                    )
                    if callable(waiting_api)
                    else 0.0
                )
            waiting_times.append(waiting_time)

            if speed <= 0.1 or waiting_time > 0.0:
                stopped_vehicle_count += 1

        current_mean_speed = sum(speeds) / len(speeds) if speeds else 0.0
        current_mean_waiting = (
            sum(waiting_times) / len(waiting_times) if waiting_times else 0.0
        )
        self._metrics_history.append((current_mean_speed, current_mean_waiting))
        mean_speed = sum(speed for speed, _ in self._metrics_history) / len(
            self._metrics_history
        )
        mean_waiting = sum(waiting for _, waiting in self._metrics_history) / len(
            self._metrics_history
        )

        snapshot = MetricsSnapshot(
            vehicle_count=len(vehicle_ids),
            seed=self.seed,
            scenario_label=self.scenario_label,
            fallback_count=self.fallback_count,
            congested_approaches=self.congested if self.approach_speeds else None,
            observed_approaches=self.observed if self.approach_speeds else None,
            mean_speed_mps=mean_speed,
            stopped_vehicle_count=stopped_vehicle_count,
            mean_waiting_time_s=mean_waiting,
            timestamp=timestamp or utc_now(),
        )
        result = self._mqtt_publish(
            METRICS_TOPIC,
            snapshot.model_dump_json(by_alias=True),
        )
        logger.info(
            "bridge_stage stage=metrics elapsed_ms=%.3f vehicles=%d published=%s "
            "queue_depth=%d",
            (monotonic() - started) * 1000,
            len(vehicle_ids),
            getattr(result, "rc", mqtt.MQTT_ERR_SUCCESS) == mqtt.MQTT_ERR_SUCCESS,
            self.pending_command_count,
        )
        self.set_active_operation("bridge_tick")
        if getattr(result, "rc", mqtt.MQTT_ERR_SUCCESS) == mqtt.MQTT_ERR_SUCCESS:
            return 1
        return 0

    publish_metrics_snapshot = publish_metrics


def load_network(network_file: Path) -> Any:
    import sumolib

    return sumolib.net.readNet(str(network_file), withPrograms=True)


def _python_tool_version(module: Any, distribution: str) -> str:
    module_version = getattr(module, "__version__", None)
    if module_version is not None and str(module_version).strip():
        return str(module_version)
    try:
        return package_version(distribution)
    except PackageNotFoundError:
        return "unknown"


def validate_sumo_tool_versions(sumo_binary: Path, traci: Any, sumolib: Any) -> str:
    result = subprocess.run(
        [str(sumo_binary), "--version"],
        check=True,
        capture_output=True,
        text=True,
    )
    match = re.search(r"\bsumo\s+(\d+\.\d+\.\d+)", result.stdout)
    if match is None:
        raise RuntimeError("Unable to determine the SUMO binary version")
    binary_version = match.group(1)
    traci_version = _python_tool_version(traci, "traci")
    sumolib_version = _python_tool_version(sumolib, "sumolib")
    traci_file = getattr(traci, "__file__", None)
    sumolib_file = getattr(sumolib, "__file__", None)
    bundled_tools_match = False
    if traci_version == "0.0.0" and traci_file and sumolib_file:
        traci_tools = Path(traci_file).resolve().parent.parent
        sumolib_tools = Path(sumolib_file).resolve().parent.parent
        bundled_tools_match = (
            traci_tools == sumolib_tools and traci_tools.name.lower() == "tools"
        )
    if (
        (traci_version != binary_version and not bundled_tools_match)
        or sumolib_version != binary_version
    ):
        raise RuntimeError(
            "SUMO tool version mismatch: "
            f"binary={binary_version}, traci={traci_version}, sumolib={sumolib_version}"
        )
    return binary_version


def advance_controlled_step(bridge: SumoMqttBridge, traci, command_timeout: float):
    """Apply the last observation's commands before SUMO advances its phase clock."""
    queue_before = bridge.pending_command_count
    command_started = monotonic()
    bridge.process_pending_commands()
    command_elapsed = monotonic() - command_started
    timeout_started = monotonic()
    bridge.set_active_operation("signal_timeout_enforcement")
    reverted_signals = bridge.enforce_command_timeouts()
    timeout_elapsed = monotonic() - timeout_started
    for signal_id in reverted_signals:
        print(
            f"No valid command for {command_timeout:g}s; "
            f"signal {signal_id} returned to fixed-time program "
            f"fallback_utc={utc_now().isoformat()}",
            flush=True,
        )
    bridge.set_active_operation("simulationStep")
    started = monotonic()
    traci.simulationStep()
    return queue_before, command_elapsed, timeout_elapsed, monotonic() - started


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
        stream=sys.stdout,
    )
    parser = argparse.ArgumentParser(description="Publish TraCI vehicle positions over MQTT")
    parser.add_argument("network", type=Path)
    parser.add_argument("routes", type=Path)
    parser.add_argument("--sumo-home", default=os.getenv("SUMO_HOME"))
    parser.add_argument("--host", default=os.getenv("MQTT_HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.getenv("MQTT_PORT", "1883")))
    parser.add_argument("--scenario-label", choices=("normal", "heavy"))
    parser.add_argument("--seed", type=int, choices=TUNING_SEEDS)
    parser.add_argument("--additional-files", type=Path)
    parser.add_argument("--step-length", type=float, default=1.0)
    parser.add_argument(
        "--end",
        type=float,
        help="stop SUMO at this simulation time (seconds)",
    )
    parser.add_argument(
        "--realtime-delay",
        type=float,
        default=0.0,
        help="wall-clock seconds to wait after each simulation step",
    )
    parser.add_argument(
        "--await-signal-batch",
        action="store_true",
        help="give the all-signal demo controller bounded time to finish each batch",
    )
    parser.add_argument(
        "--tripinfo-output",
        type=Path,
        help="write completed trip metrics to this SUMO tripinfo XML file",
    )
    parser.add_argument(
        "--command-timeout",
        type=float,
        default=float(os.getenv("VYRO_COMMAND_TIMEOUT_SECONDS", "30")),
        help="seconds without a valid signal command before reverting to fixed-time",
    )
    parser.add_argument(
        "--signals",
        type=Path,
        default=Path(__file__).resolve().with_name("signals.json"),
    )
    args = parser.parse_args()

    if not args.sumo_home:
        raise RuntimeError("SUMO_HOME is not set")
    if not math.isfinite(args.realtime_delay) or args.realtime_delay < 0:
        raise ValueError("--realtime-delay must be finite and non-negative")
    if args.end is not None and (not math.isfinite(args.end) or args.end <= 0):
        raise ValueError("--end must be finite and greater than zero")

    sumo_binary = Path(args.sumo_home) / "bin" / (
        "sumo.exe" if os.name == "nt" else "sumo"
    )
    import sumolib
    import traci

    sumo_version = validate_sumo_tool_versions(sumo_binary, traci, sumolib)
    traci_version = _python_tool_version(traci, "traci")
    sumolib_version = _python_tool_version(sumolib, "sumolib")

    logger.info(
      "SUMO runtime compatibility verified binary=%s traci=%s sumolib=%s",
      sumo_version,
      (
          f"bundled-with-sumolib-{sumolib_version}"
          if traci_version == "0.0.0"
          else traci_version
      ),
      sumolib_version,
  )
    network = load_network(args.network)
    projection = NetworkProjection(network.convertXY2LonLat)

    client = mqtt.Client(CallbackAPIVersion.VERSION2, client_id="vyro-sumo-mqtt-bridge")
    bridge = SumoMqttBridge(
        projection,
        client,
        signals_file=args.signals,
        command_timeout_seconds=args.command_timeout,
        seed=args.seed,
        scenario_label=args.scenario_label,
    )
    if not bridge.signals or set(bridge.signal_safety_configs) != set(bridge.signals):
        raise ValueError("Live operation requires complete timing and clearance for every signal")
    bridge.approach_speeds = {
        edge: network.getEdge(edge).getSpeed()
        for approaches in bridge.signal_approach_lanes.values()
        for edge in approaches
    }
    client.on_connect = bridge.on_connect
    client.on_disconnect = bridge.on_disconnect
    client.on_message = bridge.on_message
    client.on_publish = bridge.on_publish
    username = os.getenv("MQTT_USERNAME")
    password = os.getenv("MQTT_PASSWORD")
    if not username or not password:
        raise RuntimeError("MQTT_USERNAME and MQTT_PASSWORD are required")
    client.username_pw_set(username, password)
    client.connect_async(args.host, args.port)
    traci_started = False
    loop_started = False
    bridge.start_diagnostics()
    try:
        client.loop_start()
        loop_started = True
        bridge.wait_until_connected(10)
        sumo_arguments = [
            str(sumo_binary),
            "--net-file", str(args.network),
            "--route-files", str(args.routes),
            "--step-length", str(args.step_length),
            "--start",
        ]
        if args.seed is not None:
            sumo_arguments.extend(["--seed", str(args.seed)])
        if args.additional_files is not None:
            if not args.additional_files.is_file():
                raise FileNotFoundError(args.additional_files)
            sumo_arguments.extend(["--additional-files", str(args.additional_files)])
        if args.end is not None:
            sumo_arguments.extend(["--end", str(args.end)])
        if args.tripinfo_output is not None:
            args.tripinfo_output.parent.mkdir(parents=True, exist_ok=True)
            sumo_arguments.extend(["--tripinfo-output", str(args.tripinfo_output)])
        traci.start(sumo_arguments)
        traci_started = True
        bridge.set_traci(traci)
        while bridge._traci_query(
            "simulation.getMinExpectedNumber",
            traci.simulation.getMinExpectedNumber,
        ) > 0:
            bridge.reset_tick_metrics()
            tick_started = monotonic()
            queue_before, command_elapsed, timeout_elapsed, simulation_step_elapsed = (
                advance_controlled_step(bridge, traci, args.command_timeout)
            )
            bridge.set_active_operation("simulation.getTime")
            simulation_time = float(
                bridge._traci_query(
                    "simulation.getTime",
                    traci.simulation.getTime,
                )
            )
            bridge.set_simulation_time(simulation_time)
            if args.end is not None and simulation_time >= args.end:
                bridge.log_tick_metrics(
                    simulation_step_ms=round(simulation_step_elapsed * 1000, 3),
                    tick_ms=round((monotonic() - tick_started) * 1000, 3),
                    end_reached=True,
                )
                break
            positions_started = monotonic()
            if not bridge.connected:
                bridge.update_congestion({})
            position_count = bridge.publish_positions(traci)
            positions_elapsed = monotonic() - positions_started
            intersections_started = monotonic()
            intersection_count = bridge.publish_intersection_states(traci)
            intersections_elapsed = monotonic() - intersections_started
            metrics_started = monotonic()
            metrics_count = bridge.publish_metrics(traci)
            metrics_elapsed = monotonic() - metrics_started
            bridge.log_tick_metrics(
                simulation_step_ms=round(simulation_step_elapsed * 1000, 3),
                command_batch_ms=round(command_elapsed * 1000, 3),
                command_queue_before=queue_before,
                command_queue_after=bridge.pending_command_count,
                timeout_enforcement_ms=round(timeout_elapsed * 1000, 3),
                positions_ms=round(positions_elapsed * 1000, 3),
                vehicle_messages=position_count,
                intersections_ms=round(intersections_elapsed * 1000, 3),
                intersection_messages=intersection_count,
                metrics_ms=round(metrics_elapsed * 1000, 3),
                metrics_messages=metrics_count,
                tick_ms=round((monotonic() - tick_started) * 1000, 3),
            )
            if args.realtime_delay:
                bridge.set_active_operation("realtime_delay")
                sleep(args.realtime_delay)
            if args.await_signal_batch and intersection_count:
                bridge.set_active_operation("wait_for_signal_batch")
                bridge.wait_for_signal_batch(min(0.5, args.command_timeout * 0.05))
    finally:
        try:
            if traci_started:
                traci.close()
        finally:
            client.disconnect()
            if loop_started:
                client.loop_stop()
            bridge.stop_diagnostics()


if __name__ == "__main__":
    main()
