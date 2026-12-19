"""MVP smoke check: connectivity or full live control-loop acceptance."""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.request
from datetime import UTC, datetime
from pathlib import Path
from threading import Event, Lock

from paho.mqtt.client import CallbackAPIVersion, Client
from vyro_backend.schemas import ControllerAck, IntersectionState, SignalCommand, VehicleState
from websockets.sync.client import connect

API_PORT = int(os.getenv("VYRO_API_PORT", "8000"))
DASHBOARD_PORT = int(os.getenv("VYRO_DASHBOARD_PORT", "5173"))
DASHBOARD_URL = f"http://127.0.0.1:{DASHBOARD_PORT}/"
ROOT = Path(__file__).resolve().parents[1]
VEHICLE_TOPIC = "vyro/v1/vehicle/state"
INTERSECTION_TOPIC = "vyro/v1/intersection/state"
COMMAND_TOPIC = "vyro/v1/controller/command"
ACK_TOPIC = "vyro/v1/controller/ack"
DECISION_TOPIC = "vyro/v1/controller/decision"
MAX_MESSAGE_AGE_S = 15.0
FUTURE_CLOCK_TOLERANCE_S = 2.0


def get_json(url: str, timeout: float = 3.0) -> dict[str, object]:
    with urllib.request.urlopen(url, timeout=timeout) as response:
        return json.loads(response.read())


def load_expected_signals(path: Path) -> set[str]:
    document = json.loads(path.read_text(encoding="utf-8"))
    entries = document.get("signals", document) if isinstance(document, dict) else document
    if not isinstance(entries, list):
        raise ValueError(f"invalid signal configuration: {path}")
    return {
        str(item["signal_id"])
        for item in entries
        if isinstance(item, dict) and isinstance(item.get("signal_id"), str)
    }


def wait_for_health(timeout_s: float) -> dict[str, object]:
    deadline = time.monotonic() + timeout_s
    last_error = "no HTTP response"
    while time.monotonic() < deadline:
        try:
            health = get_json(f"http://127.0.0.1:{API_PORT}/health")
            if health.get("mqtt_connected") == "true":
                return health
        except Exception as exc:
            last_error = f"{type(exc).__name__}: {exc}"
        time.sleep(0.5)
    raise TimeoutError(
        f"backend health/MQTT readiness timed out after {timeout_s:.1f}s; last error: {last_error}"
    )


def wait_for_dashboard(timeout_s: float) -> None:
    deadline = time.monotonic() + timeout_s
    last_error = "no HTTP response"
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(DASHBOARD_URL, timeout=3) as response:
                if response.status == 200:
                    return
        except Exception as exc:
            last_error = f"{type(exc).__name__}: {exc}"
        time.sleep(0.5)
    raise TimeoutError(
        f"dashboard timed out after {timeout_s:.1f}s; last error: {last_error}"
    )


def start_scenario(policy: str, scenario_name: str, timeout_s: float = 10.0) -> None:
    request = urllib.request.Request(
        f"http://127.0.0.1:{API_PORT}/scenario",
        data=json.dumps(
            {"name": scenario_name, "action": "start", "policy": policy}
        ).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=timeout_s) as response:
        scenario = json.loads(response.read())
    if scenario.get("policy") != policy or scenario.get("status") != "running":
        raise RuntimeError(f"failed to activate {policy} scenario: {scenario}")


def _fresh_timestamp(
    value: object,
    now: datetime,
    max_age_s: float,
    not_before: datetime | None = None,
) -> bool:
    if not isinstance(value, str):
        return False
    try:
        timestamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return False
    if timestamp.tzinfo is None or timestamp.utcoffset() is None:
        return False
    timestamp = timestamp.astimezone(UTC)
    if not_before is not None:
        if not_before.tzinfo is None or not_before.utcoffset() is None:
            return False
        if timestamp < not_before.astimezone(UTC):
            return False
    age = (now - timestamp).total_seconds()
    return -FUTURE_CLOCK_TOLERANCE_S <= age <= max_age_s


def record_event(
    evidence: dict[str, object],
    source: str,
    topic: str,
    payload: dict[str, object],
    *,
    now: datetime | None = None,
    max_age_s: float = MAX_MESSAGE_AGE_S,
    retained: bool = False,
    not_before: datetime | None = None,
) -> bool:
    """Keep only fresh, schema-valid MQTT/WebSocket events in the live window."""
    if (
        source not in {"mqtt", "websocket"}
        or retained
        or not isinstance(payload, dict)
        or payload.get("retained") is True
    ):
        return False
    if source == "websocket":
        payload = {
            key: value
            for key, value in payload.items()
            if key not in {"topic", "retained"}
        }
    current_time = now or datetime.now(UTC)
    if topic == VEHICLE_TOPIC:
        try:
            message = VehicleState.model_validate(payload)
        except Exception:
            return False
        if not _fresh_timestamp(
            message.timestamp.isoformat(), current_time, max_age_s, not_before
        ):
            return False
        vehicle_ids = evidence.setdefault(f"{source}_vehicle_ids", set())
        vehicle_ids.add(message.vehicle_id)
    elif topic == INTERSECTION_TOPIC:
        try:
            message = IntersectionState.model_validate(payload)
        except Exception:
            return False
        if not _fresh_timestamp(
            message.timestamp.isoformat(), current_time, max_age_s, not_before
        ):
            return False
        states = evidence.setdefault(f"{source}_states", {})
        states[message.intersection_id] = message.model_dump(mode="json", by_alias=True)
    elif topic == COMMAND_TOPIC:
        try:
            message = SignalCommand.model_validate(payload)
        except Exception:
            return False
        if not _fresh_timestamp(
            message.ts_utc.isoformat(), current_time, max_age_s, not_before
        ):
            return False
        commands = evidence.setdefault(f"{source}_commands", {})
        commands[message.command_id] = message.model_dump(mode="json", by_alias=True)
    elif topic == ACK_TOPIC:
        try:
            message = ControllerAck.model_validate(payload)
        except Exception:
            return False
        if not _fresh_timestamp(
            message.ts_utc.isoformat(), current_time, max_age_s, not_before
        ):
            return False
        acknowledgements = evidence.setdefault(f"{source}_acks", {})
        acknowledgements[message.command_id] = message.model_dump(
            mode="json", by_alias=True
        )
    elif topic == DECISION_TOPIC and source == "websocket":
        signal_id = payload.get("signal_id")
        timestamp = payload.get("ts_utc") or payload.get("timestamp")
        if (
            not isinstance(signal_id, str)
            or not isinstance(payload.get("decisions"), list)
            or not _fresh_timestamp(
                timestamp, current_time, max_age_s, not_before
            )
        ):
            return False
        decisions = evidence.setdefault("websocket_decisions", {})
        decisions[signal_id] = payload
    else:
        return False
    topics = evidence.setdefault(f"{source}_topics", set())
    topics.add(topic)
    return True


def evaluate_live_evidence(
    evidence: dict[str, object], expected_signals: set[str]
) -> dict[str, object]:
    """Return all missing per-signal evidence; do not allow partial coverage."""
    mqtt_states = evidence.get("mqtt_states", {})
    ws_states = evidence.get("websocket_states", {})
    decisions = evidence.get("websocket_decisions", {})
    mqtt_commands = evidence.get("mqtt_commands", {})
    mqtt_acks = evidence.get("mqtt_acks", {})
    ws_commands = evidence.get("websocket_commands", {})
    ws_acks = evidence.get("websocket_acks", {})
    mqtt_topics = evidence.get("mqtt_topics", set())
    ws_topics = evidence.get("websocket_topics", set())
    required_mqtt_topics = {
        VEHICLE_TOPIC,
        INTERSECTION_TOPIC,
        COMMAND_TOPIC,
        ACK_TOPIC,
    }
    required_ws_topics = required_mqtt_topics | {DECISION_TOPIC}

    def matching_pairs(
        commands: dict[str, dict[str, object]],
        acknowledgements: dict[str, dict[str, object]],
    ) -> dict[str, tuple[dict[str, object], dict[str, object]]]:
        pairs: dict[str, tuple[dict[str, object], dict[str, object]]] = {}
        for command_id, command in commands.items():
            ack = acknowledgements.get(command_id)
            if (
                ack is not None
                and ack.get("applied") is True
                and ack.get("command_id") == command_id
                and ack.get("signal_id") == command.get("signal_id")
                and ack.get("phase") == command.get("phase")
                and ack.get("hold_s") == command.get("hold_s")
            ):
                pairs[command_id] = (command, ack)
        return pairs

    mqtt_matched = matching_pairs(mqtt_commands, mqtt_acks)
    ws_matched = matching_pairs(ws_commands, ws_acks)

    def signal_pairs(
        matched: dict[str, tuple[dict[str, object], dict[str, object]]],
    ) -> dict[str, str]:
        return {
            str(command["signal_id"]): command_id
            for command_id, (command, _) in matched.items()
        }

    mqtt_pairs = signal_pairs(mqtt_matched)
    ws_pairs = signal_pairs(ws_matched)
    cross_transport_pairs: dict[str, str] = {}
    for command_id in sorted(mqtt_matched.keys() & ws_matched.keys()):
        mqtt_command, mqtt_ack = mqtt_matched[command_id]
        ws_command, ws_ack = ws_matched[command_id]
        command_identity = ("command_id", "signal_id", "phase", "hold_s")
        ack_identity = (*command_identity, "applied")
        if (
            all(mqtt_command.get(key) == ws_command.get(key) for key in command_identity)
            and all(mqtt_ack.get(key) == ws_ack.get(key) for key in ack_identity)
        ):
            signal_id = str(mqtt_command["signal_id"])
            if signal_id in expected_signals:
                cross_transport_pairs[signal_id] = command_id
    for signal_id, command_id in cross_transport_pairs.items():
        mqtt_pairs[signal_id] = command_id
        ws_pairs[signal_id] = command_id

    mqtt_applied = set(mqtt_pairs)
    ws_applied = set(ws_pairs)
    missing = {
        "mqtt_intersections": sorted(expected_signals - set(mqtt_states)),
        "websocket_intersections": sorted(expected_signals - set(ws_states)),
        "websocket_decisions": sorted(expected_signals - set(decisions)),
        "mqtt_applied_command_ack": sorted(expected_signals - mqtt_applied),
        "websocket_applied_command_ack": sorted(expected_signals - ws_applied),
        "cross_transport_applied_command_ack": sorted(
            expected_signals - set(cross_transport_pairs)
        ),
        "mqtt_topics": sorted(required_mqtt_topics - set(mqtt_topics)),
        "websocket_topics": sorted(required_ws_topics - set(ws_topics)),
        "mqtt_vehicle_telemetry": not bool(evidence.get("mqtt_vehicle_ids")),
        "websocket_vehicle_telemetry": not bool(evidence.get("websocket_vehicle_ids")),
    }
    missing = {
        key: value for key, value in missing.items() if value
    }
    return {
        "complete": not missing,
        "missing": missing,
        "configured_signals": sorted(expected_signals),
        "mqtt_applied_command_ids_by_signal": mqtt_pairs,
        "websocket_applied_command_ids_by_signal": ws_pairs,
        "cross_transport_applied_command_ids_by_signal": cross_transport_pairs,
        "mqtt_signal_ids": sorted(set(mqtt_states)),
        "websocket_signal_ids": sorted(set(ws_states)),
        "decision_signal_ids": sorted(set(decisions)),
        "mqtt_command_count": len(mqtt_commands),
        "mqtt_ack_count": len(mqtt_acks),
        "websocket_command_count": len(ws_commands),
        "websocket_ack_count": len(ws_acks),
        "mqtt_vehicle_count": len(evidence.get("mqtt_vehicle_ids", set())),
        "websocket_vehicle_count": len(evidence.get("websocket_vehicle_ids", set())),
        "mqtt_topics": sorted(mqtt_topics),
        "websocket_topics": sorted(ws_topics),
    }


def collect_live_evidence(
    *,
    broker_host: str,
    broker_port: int,
    username: str | None,
    password: str | None,
    timeout_s: float,
    expected_signals: set[str],
) -> dict[str, object]:
    evidence: dict[str, object] = {}
    evidence_lock = Lock()
    mqtt_ready = Event()
    collection_started_at = datetime.now(UTC)

    ws = connect(f"ws://127.0.0.1:{API_PORT}/ws", open_timeout=3, legacy=True)
    client = Client(
        CallbackAPIVersion.VERSION2,
        client_id=f"vyro-mvp-smoke-{os.getpid()}",
        clean_session=True,
    )
    if username:
        client.username_pw_set(username, password)

    def on_connect(
        mqtt_client: Client,
        userdata: object,
        flags: object,
        reason_code: object,
        properties: object,
    ) -> None:
        del userdata, flags, properties
        if getattr(reason_code, "is_failure", False):
            return
        mqtt_ready.set()
        mqtt_client.subscribe([
            (VEHICLE_TOPIC, 1),
            (INTERSECTION_TOPIC, 1),
            (COMMAND_TOPIC, 1),
            (ACK_TOPIC, 1),
        ])

    def on_message(mqtt_client: object, userdata: object, message: object) -> None:
        del mqtt_client, userdata
        topic = str(getattr(message, "topic", ""))
        try:
            payload = json.loads(bytes(message.payload).decode("utf-8"))
        except Exception:
            return
        with evidence_lock:
            record_event(
                evidence,
                "mqtt",
                topic,
                payload,
                retained=bool(getattr(message, "retain", False)),
                not_before=collection_started_at,
            )

    client.on_connect = on_connect
    client.on_message = on_message
    client.connect(broker_host, broker_port, keepalive=5)
    client.loop_start()

    deadline = time.monotonic() + timeout_s
    coverage: dict[str, object] = {}
    try:
        if not mqtt_ready.wait(min(3.0, timeout_s)):
            raise TimeoutError("MQTT telemetry subscription did not connect")
        while time.monotonic() < deadline:
            try:
                raw = ws.recv(timeout=min(1.0, max(0.1, deadline - time.monotonic())))
                event = json.loads(raw)
                if isinstance(event, dict):
                    topic = event.get("topic")
                else:
                    topic = None
                if isinstance(topic, str):
                    with evidence_lock:
                        record_event(
                            evidence,
                            "websocket",
                            topic,
                            event,
                            not_before=collection_started_at,
                        )
            except TimeoutError:
                pass
            with evidence_lock:
                coverage = evaluate_live_evidence(evidence, expected_signals)
            if coverage["complete"]:
                break
    finally:
        ws.close()
        client.disconnect()
        client.loop_stop()

    if not coverage.get("complete"):
        raise TimeoutError(
            "full signal coverage timed out; missing evidence by source: "
            + json.dumps(coverage.get("missing"), sort_keys=True)
        )
    return coverage


def validate_live_result(result: dict[str, object]) -> None:
    if result.get("complete") is not True:
        raise RuntimeError(f"live smoke result is incomplete: {result.get('missing')}")
    expected = set(result.get("configured_signals", []))
    for key in (
        "mqtt_applied_command_ids_by_signal",
        "websocket_applied_command_ids_by_signal",
        "cross_transport_applied_command_ids_by_signal",
    ):
        actual = set(result.get(key, {}))
        if not expected or actual != expected:
            raise RuntimeError(f"{key} does not cover all configured signals")
    if not result.get("mqtt_vehicle_count") or not result.get("websocket_vehicle_count"):
        raise RuntimeError("live smoke result has no fresh vehicle telemetry on both sources")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--full",
        action="store_true",
        help="require live MVP control-loop evidence",
    )
    parser.add_argument("--timeout", type=float, default=60.0)
    parser.add_argument("--scenario", default="normal")
    parser.add_argument(
        "--policy",
        choices=("fixed", "vyro"),
        help="explicitly activate this policy before full live acceptance",
    )
    parser.add_argument("--mqtt-host", default=os.getenv("MQTT_HOST", "127.0.0.1"))
    parser.add_argument("--mqtt-port", type=int, default=int(os.getenv("MQTT_PORT", "1884")))
    parser.add_argument("--signals", type=Path, default=ROOT / "sim" / "signals.json")
    args = parser.parse_args()

    try:
        health = wait_for_health(args.timeout)
        wait_for_dashboard(args.timeout)
        ws = connect(f"ws://127.0.0.1:{API_PORT}/ws", open_timeout=3, legacy=True)
        ws.close()
        print(
            "PASS basic connectivity: backend health, MQTT, WebSocket, and dashboard "
            f"(mqtt_connected={health.get('mqtt_connected')})"
        )
        if not args.full:
            return 0

        if args.policy is not None:
            start_scenario(args.policy, args.scenario)
        elif get_json(f"http://127.0.0.1:{API_PORT}/state").get("scenario", {}).get(
            "policy"
        ) != "vyro":
            raise RuntimeError(
                "VYRO policy is not running. Start it explicitly with --policy vyro; "
                "full smoke does not change policy implicitly."
            )
        evidence = collect_live_evidence(
            broker_host=args.mqtt_host,
            broker_port=args.mqtt_port,
            username=os.getenv("MQTT_USERNAME"),
            password=os.getenv("MQTT_PASSWORD"),
            timeout_s=args.timeout,
            expected_signals=load_expected_signals(args.signals),
        )
        validate_live_result(evidence)
        print("PASS full MVP live acceptance: " + json.dumps(evidence, sort_keys=True))
        return 0
    except Exception as exc:
        print(f"FAIL MVP smoke: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
