"""Bridge live TraCI vehicle positions to the VYRO MQTT vehicle-state topic."""

import argparse
import json
import math
import os
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from threading import Event
from time import monotonic, sleep
from typing import Any

import paho.mqtt.client as mqtt
from paho.mqtt.enums import CallbackAPIVersion
from paho.mqtt.properties import Properties
from paho.mqtt.reasoncodes import ReasonCode
from pydantic import ValidationError
from vyro_backend.schemas import (
    ControllerAck,
    IntersectionState,
    MetricsSnapshot,
    SignalCommand,
    VehicleState,
)
from vyro_backend.timestamps import utc_now
from vyro_controller.safety import SignalSafety, validate_action
from vyro_controller.state import Action as StateAction
from vyro_controller.state import SystemState
from vyro_controller.sumo_config import adapt_sumo_signal_records

VEHICLE_STATE_TOPIC = "vyro/v1/vehicle/state"
INTERSECTION_STATE_TOPIC = "vyro/v1/intersection/state"
COMMAND_TOPIC = "vyro/v1/controller/command"
ACK_TOPIC = "vyro/v1/controller/ack"
METRICS_TOPIC = "vyro/v1/metrics/snapshot"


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
    ) -> None:
        if not math.isfinite(command_timeout_seconds) or command_timeout_seconds <= 0:
            raise ValueError("command_timeout_seconds must be finite and greater than zero")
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
        self._pending_commands: list[bytes] = []
        self._fixed_programs: dict[str, str] = {}
        self._last_valid_command_at: dict[str, float] = {}
        self._commanded_signals: set[str] = set()

    def attach_traci(self, traci: Any) -> None:
        self.set_traci(traci)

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

    def on_disconnect(
        self,
        client: mqtt.Client,
        userdata: object,
        disconnect_flags: mqtt.DisconnectFlags,
        reason_code: ReasonCode,
        properties: Properties | None,
    ) -> None:
        del client, userdata, disconnect_flags, reason_code, properties
        self.connected = False

    def on_message(
        self,
        client: mqtt.Client,
        userdata: object,
        message: Any,
    ) -> None:
        del client, userdata
        topic = getattr(message, "_topic", getattr(message, "topic", None))
        if isinstance(topic, bytes):
            topic = topic.decode("utf-8")
        if str(topic) != COMMAND_TOPIC:
            return
        payload = bytes(message.payload)
        self._pending_commands.append(payload)

    def set_traci(self, traci: Any) -> None:
        self._traci = traci
        self._fixed_programs = {
            signal_id: traci.trafficlight.getProgram(signal_id)
            for signal_id in self.signals
        }
        self._commanded_signals.clear()
        now = self._clock()
        self._last_valid_command_at = {
            signal_id: now for signal_id in self.signals
        }

    def process_pending_commands(self) -> int:
        processed = 0
        if self._traci is None:
            return processed
        while self._pending_commands:
            payload = self._pending_commands.pop(0)
            self.apply_phase_command(self._traci, payload)
            processed += 1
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
            current_phase = int(traci.trafficlight.getPhase(signal_id))
            time_in_phase = float(traci.trafficlight.getSpentDuration(signal_id))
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
            decision = validate_action(action, state, safety_config)
            if not decision.accepted:
                return self._publish_rejection(
                    command,
                    decision.reason,
                    timestamp,
                )

        if traci.trafficlight.getPhase(signal_id) != command.phase:
            traci.trafficlight.setPhase(signal_id, command.phase)
        traci.trafficlight.setPhaseDuration(signal_id, command.hold_s)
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
                self._traci.trafficlight.setProgram(signal_id, fixed_program)
                self._commanded_signals.remove(signal_id)
                reverted.append(signal_id)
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
            self.client.publish(ACK_TOPIC,             ack.model_dump_json(by_alias=True), qos=1)
        return {
            "command_id": command_id,
            "signal_id": command.signal_id,
            "phase": command.phase,
            "hold_s": command.hold_s,
            "applied": applied,
            "reason": reason,
        }

    def publish_positions(self, traci: Any, timestamp: datetime | None = None) -> int:
        if not self.connected:
            return 0
        published = 0
        current_timestamp = timestamp or utc_now()
        for vehicle_id in traci.vehicle.getIDList():
            x, y = traci.vehicle.getPosition(vehicle_id)
            latitude, longitude = self.projection.position_to_latlon(x, y)
            speed = float(traci.vehicle.getSpeed(vehicle_id))
            heading = float(traci.vehicle.getAngle(vehicle_id))
            edge_id = str(traci.vehicle.getRoadID(vehicle_id))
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
            result = self.client.publish(
                VEHICLE_STATE_TOPIC,
                state.model_dump_json(by_alias=True),
                qos=1,
            )
            if getattr(result, "rc", mqtt.MQTT_ERR_SUCCESS) == mqtt.MQTT_ERR_SUCCESS:
                published += 1
        return published

    def publish_intersection_states(
        self,
        traci: Any,
        timestamp: datetime | None = None,
    ) -> int:
        if not self.connected:
            return 0
        current_timestamp = timestamp or utc_now()
        published = 0
        for signal_id, approach_lanes in self.signal_approach_lanes.items():
            detector_counts = {
                approach_id: sum(
                    traci.lane.getLastStepVehicleNumber(lane_id)
                    for lane_id in lane_ids
                )
                for approach_id, lane_ids in approach_lanes.items()
            }
            state = IntersectionState(
                intersection_id=signal_id,
                phase_id=traci.trafficlight.getPhase(signal_id),
                time_in_phase_s=traci.trafficlight.getSpentDuration(signal_id),
                detector_counts=detector_counts,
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
                time_in_phase_s=float(traci.trafficlight.getSpentDuration(signal_id)),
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

        vehicle_ids = traci.vehicle.getIDList()
        speeds: list[float] = []
        waiting_times: list[float] = []
        stopped_vehicle_count = 0

        for vehicle_id in vehicle_ids:
            speed = max(0.0, float(traci.vehicle.getSpeed(vehicle_id)))
            speeds.append(speed)

            waiting_api = getattr(traci.vehicle, "getWaitingTime", None)
            if callable(waiting_api):
                waiting_time = max(0.0, float(waiting_api(vehicle_id)))
            else:
                waiting_api = getattr(traci.vehicle, "getAccumulatedWaitingTime", None)
                waiting_time = (
                    max(0.0, float(waiting_api(vehicle_id)))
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
            mean_speed_mps=mean_speed,
            stopped_vehicle_count=stopped_vehicle_count,
            mean_waiting_time_s=mean_waiting,
            timestamp=timestamp or utc_now(),
        )
        result = self.client.publish(
            METRICS_TOPIC,
            snapshot.model_dump_json(by_alias=True),
            qos=1,
        )
        if getattr(result, "rc", mqtt.MQTT_ERR_SUCCESS) == mqtt.MQTT_ERR_SUCCESS:
            return 1
        return 0

    publish_metrics_snapshot = publish_metrics


def load_network(network_file: Path) -> Any:
    import sumolib

    return sumolib.net.readNet(str(network_file), withPrograms=True)


def main() -> None:
    parser = argparse.ArgumentParser(description="Publish TraCI vehicle positions over MQTT")
    parser.add_argument("network", type=Path)
    parser.add_argument("routes", type=Path)
    parser.add_argument("--sumo-home", default=os.getenv("SUMO_HOME"))
    parser.add_argument("--host", default=os.getenv("MQTT_HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.getenv("MQTT_PORT", "1883")))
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

    network = load_network(args.network)
    projection = NetworkProjection(network.convertXY2LonLat)
    sumo_binary = Path(args.sumo_home) / "bin" / (
        "sumo.exe" if os.name == "nt" else "sumo"
    )
    import traci

    client = mqtt.Client(CallbackAPIVersion.VERSION2, client_id="vyro-sumo-mqtt-bridge")
    bridge = SumoMqttBridge(
        projection,
        client,
        signals_file=args.signals,
        command_timeout_seconds=args.command_timeout,
    )
    client.on_connect = bridge.on_connect
    client.on_disconnect = bridge.on_disconnect
    client.on_message = bridge.on_message
    username = os.getenv("MQTT_USERNAME")
    password = os.getenv("MQTT_PASSWORD")
    if not username or not password:
        raise RuntimeError("MQTT_USERNAME and MQTT_PASSWORD are required")
    client.username_pw_set(username, password)
    client.connect_async(args.host, args.port)
    traci_started = False
    loop_started = False
    try:
        client.loop_start()
        loop_started = True
        sumo_arguments = [
            str(sumo_binary),
            "--net-file", str(args.network),
            "--route-files", str(args.routes),
            "--step-length", str(args.step_length),
            "--start",
        ]
        if args.end is not None:
            sumo_arguments.extend(["--end", str(args.end)])
        if args.tripinfo_output is not None:
            args.tripinfo_output.parent.mkdir(parents=True, exist_ok=True)
            sumo_arguments.extend(["--tripinfo-output", str(args.tripinfo_output)])
        traci.start(sumo_arguments)
        traci_started = True
        bridge.set_traci(traci)
        while traci.simulation.getMinExpectedNumber() > 0:
            traci.simulationStep()
            if args.end is not None and traci.simulation.getTime() >= args.end:
                break
            bridge.process_pending_commands()
            reverted_signals = bridge.enforce_command_timeouts()
            for signal_id in reverted_signals:
                print(
                    f"No valid command for {args.command_timeout:g}s; "
                    f"signal {signal_id} returned to fixed-time program "
                    f"fallback_utc={utc_now().isoformat()}",
                    flush=True,
                )
            bridge.publish_positions(traci)
            bridge.publish_intersection_states(traci)
            bridge.publish_metrics(traci)
            if args.realtime_delay:
                sleep(args.realtime_delay)
    finally:
        try:
            if traci_started:
                traci.close()
        finally:
            client.disconnect()
            if loop_started:
                client.loop_stop()


if __name__ == "__main__":
    main()
