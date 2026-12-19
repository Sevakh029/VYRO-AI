"""Measure an isolated sustained MQTT load window against the live backend."""

from __future__ import annotations

import argparse
import base64
import json
import math
import os
import subprocess
import threading
import time
import urllib.request
import uuid
from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import paho.mqtt.client as mqtt
from paho.mqtt.client import CallbackAPIVersion, Client

STACK_NAME = os.getenv("VYRO_QA_PROJECT") or "vyro"
ROOT = Path(__file__).resolve().parents[1]
TOPIC = "vyro/v1/vehicle/state"
VEHICLES_PER_LOAD_RUN = 200
PUBLISHER_MAX_INFLIGHT_MESSAGES = 1024
MIN_BACKEND_INGRESS_RATE_MSG_S = 1500.0
BROKER_DROP_METRIC = "$SYS/broker/publish/messages/dropped"
BROKER_STORED_METRIC = "$SYS/broker/messages/stored"



def paced_batches(
    rate: float,
    duration_s: float,
    start: float,
    *,
    clock: Callable[[], float] = time.perf_counter,
    sleep: Callable[[float], None] = time.sleep,
    timing: list[tuple[float, float]] | None = None,
) -> Iterator[tuple[int, bool]]:
    """Use the same high-resolution clock as start and the measurement window.

    Python 3.11 on Windows can quantize monotonic() to 15.625 ms, nearly
    an entire slot. Keep dropping expired slots without catch-up bursts.
    """
    period = 0.02
    scheduled = 0
    target = math.floor(rate * duration_s + 1e-9)

    for slot in range(math.ceil(duration_s / period)):
        due = start + slot * period
        offset = min(duration_s, (slot + 1) * period)
        cumulative = min(target, math.floor(rate * offset + 1e-9))
        budget = cumulative - scheduled
        scheduled = cumulative

        if budget <= 0:
            continue

        before = clock()
        sleep(max(0.0, due - before))
        woke = clock()
        if timing is not None:
            timing.append((max(0, before - due), max(0, woke - max(before, due))))
        yield budget, woke < start + offset


def timing_stats(samples: list[float]) -> dict:
    if not samples:
        return {"count": 0}
    values = sorted(samples)
    return {
        "count": len(values),
        "p95_ms": round(values[math.ceil(len(values) * 0.95) - 1] * 1000, 3),
        "max_ms": round(values[-1] * 1000, 3),
        "at_least_20ms": sum(v >= 0.02 for v in samples),
    }


def utc_now() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


def get_json(url: str) -> dict[str, Any]:
    if STACK_NAME != "vyro":
        url = url.replace("127.0.0.1:8000/", "127.0.0.1:28880/")
    with urllib.request.urlopen(url, timeout=3) as response:
        return json.loads(response.read())


def load_mqtt_credentials() -> tuple[str, str]:
    env_file = ROOT / ".env"
    if env_file.is_file():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                if key.strip() in {"MQTT_USERNAME", "MQTT_PASSWORD"}:
                    if not os.getenv(key.strip()):
                        os.environ[key.strip()] = value.strip().strip("\"'")
    username = os.getenv("MQTT_USERNAME")
    password = os.getenv("MQTT_PASSWORD")
    if not username or not password:
        raise RuntimeError(
            "MQTT credentials are missing; define MQTT_USERNAME and MQTT_PASSWORD "
            "in the environment or project .env file"
        )
    return username, password


def _docker_python(script: str) -> dict[str, Any]:
    encoded = base64.b64encode(script.encode("utf-8")).decode("ascii")
    try:
        result = subprocess.run(
            [
                "docker",
                "exec",
                f"{STACK_NAME}-backend",
                "python",
                "-c",
                f"import base64;exec(base64.b64decode('{encoded}'))",
            ],
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise RuntimeError(f"Unable to query the backend container: {exc}") from exc
    if result.returncode:
        raise RuntimeError(
            "Backend container query failed: "
            + (result.stderr.strip() or f"exit code {result.returncode}")
        )
    try:
        return json.loads(result.stdout.strip())
    except json.JSONDecodeError as exc:
        raise RuntimeError("Backend container query returned invalid JSON") from exc


def sqlite_run_counts(run_id: str) -> dict[str, Any]:
    script = f"""
import json, sqlite3
c=sqlite3.connect('/app/data/vyro_messages.db')
row=c.execute(
 'select count(*), coalesce(sum(valid),0), coalesce(sum(case when valid=0 then 1 else 0 end),0) '
 'from received_messages where topic=? and cast(payload as text) like ?',
 ('{TOPIC}', '%{run_id}-%')
).fetchone()
reasons=c.execute(
 'select coalesce(error, \"<none>\"), count(*) from received_messages '
 'where topic=? and valid=0 and cast(payload as text) like ? group by error',
 ('{TOPIC}', '%{run_id}-%')
).fetchall()
print(json.dumps({{'persisted': row[0], 'accepted': row[1], 'rejected': row[2],
'rejection_reasons': dict(reasons)}}))
"""
    return _docker_python(script)


def sqlite_command_counts(since: str, until: str | None = None) -> dict[str, Any]:
    time_filter = ">=?"
    parameters: tuple[str, ...] = (since,)
    if until is not None:
        time_filter += " AND {column}<?"
        parameters = (since, until)
    published_filter = (
        f"published_at {time_filter.format(column='published_at')}"
    )
    acknowledgement_filter = (
        f"received_at {time_filter.format(column='received_at')}"
    )
    status_filter = f"timestamp {time_filter.format(column='timestamp')}"
    script = f"""
import json, sqlite3
c=sqlite3.connect('/app/data/vyro_messages.db')
published=c.execute(
'select count(*) from published_commands where {published_filter}',
{parameters!r}
).fetchone()[0]
acks=c.execute(
'select count(*) from received_acknowledgments where {acknowledgement_filter}',
{parameters!r}
).fetchone()[0]
statuses=c.execute(
'select status,count(*) from acknowledgement_statuses '
'where {status_filter} group by status',
{parameters!r}
).fetchall()
print(json.dumps({{'published_commands': published,
'received_acks': acks, 'statuses': dict(statuses)}}))
"""
    return _docker_python(script)


def docker_resources() -> dict[str, Any]:
    try:
        result = subprocess.run(
            [
                "docker",
                "stats",
                "--no-stream",
                "--format",
                "{{.Name}},{{.CPUPerc}},{{.MemUsage}}",
                f"{STACK_NAME}-backend",
                f"{STACK_NAME}-mosquitto",
            ],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        if result.returncode == 0:
            return {"raw": result.stdout.strip()}
        return {"error": result.stderr.strip()}
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"error": str(exc)}


def docker_container_states() -> dict[str, Any]:
    try:
        result = subprocess.run(
            [
                "docker",
                "inspect",
                "--format",
                "{{.Name}}|{{.State.Status}}|{{.RestartCount}}|"
                "{{if .State.Health}}{{.State.Health.Status}}{{else}}none{{end}}",
                f"{STACK_NAME}-backend",
                f"{STACK_NAME}-mosquitto",
            ],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"error": str(exc)}
    if result.returncode:
        return {"error": result.stderr.strip()}
    states: dict[str, dict[str, Any]] = {}
    for line in result.stdout.splitlines():
        name, status, restarts, health = line.strip().split("|", maxsplit=3)
        states[name.lstrip("/")] = {
            "status": status,
            "restart_count": int(restarts),
            "health": health,
        }
    return states


def container_restarts_unchanged(
    before: dict[str, Any],
    after: dict[str, Any],
) -> bool:
    if not before or "error" in before or not after or "error" in after:
        return False
    if before.keys() != after.keys():
        return False
    return all(
        before[name].get("status") == "running"
        and after[name].get("status") == "running"
        and before[name].get("restart_count") == after[name].get("restart_count")
        and before[name].get("health") in {"healthy", "none"}
        and after[name].get("health") in {"healthy", "none"}
        for name in before
    )


def backend_drain_completed(
    *,
    expected_messages: int,
    broker_delivered: int,
    backend_received: int,
    sqlite_persisted: int,
    queue_depth: int,
    stable_empty_queue_samples: int,
) -> bool:
    return (
        broker_delivered >= expected_messages
        and backend_received >= expected_messages
        and sqlite_persisted >= expected_messages
        and queue_depth == 0
        and stable_empty_queue_samples >= 3
    )


def backend_acceptance_passed(
    *,
    drain_completed: bool,
    backend_accepted_rate_msg_s: float,
    requested: int,
    queued: int,
    pubacks: int,
    broker_delivered: int,
    backend_received: int,
    backend_accepted: int,
    backend_rejected: int,
    sqlite_persisted: int,
    sqlite_accepted: int,
    sqlite_rejected: int,
    publish_failures: int,
    all_rejections_rate_limited: bool = True,
) -> bool:
    return (
        drain_completed
        and backend_accepted_rate_msg_s >= MIN_BACKEND_INGRESS_RATE_MSG_S
        and queued == requested
        and pubacks == queued
        and broker_delivered == pubacks
        and backend_received == pubacks
        and backend_accepted + backend_rejected == backend_received
        and sqlite_persisted == backend_received
        and sqlite_accepted == backend_accepted
        and sqlite_rejected == backend_rejected
        and publish_failures == 0
        and all_rejections_rate_limited
    )


def command_latency_delta(
    before: dict[str, Any],
    after: dict[str, Any],
) -> dict[str, Any]:
    before_count = int(before.get("count", 0))
    after_count = int(after.get("count", 0))
    count = after_count - before_count
    before_buckets = before.get("buckets", {})
    after_buckets = after.get("buckets", {})
    if count < 0:
        raise RuntimeError("command-latency counter decreased during the load run")
    bucket_counts = {
        key: int(after_buckets.get(key, 0)) - int(before_buckets.get(key, 0))
        for key in set(before_buckets) | set(after_buckets)
    }
    if any(value < 0 for value in bucket_counts.values()):
        raise RuntimeError("command-latency histogram bucket decreased during the load run")
    bucket_counts = {key: value for key, value in bucket_counts.items() if value}
    before_total = float(before.get("mean_ms", 0.0)) * before_count
    after_total = float(after.get("mean_ms", 0.0)) * after_count
    return {
        "count": count,
        "mean_ms": (after_total - before_total) / count if count else 0.0,
        "buckets": dict(sorted(bucket_counts.items())),
    }


def command_completion_summary(counts: dict[str, Any]) -> dict[str, Any]:
    published = int(counts.get("published_commands", 0))
    received_acks = int(counts.get("received_acks", 0))
    statuses = counts.get("statuses", {})
    applied = int(statuses.get("applied", 0)) + int(
        statuses.get("delayed_applied", 0)
    )
    rejected = int(statuses.get("rejected", 0)) + int(
        statuses.get("delayed_rejected", 0)
    )
    return {
        "published_commands": published,
        "received_acknowledgements": received_acks,
        "applied_acknowledgements": applied,
        "rejected_acknowledgements": rejected,
        "timeouts": int(statuses.get("timeout", 0)),
        "applied_ack_completion_rate": applied / published if published else None,
        "statuses": statuses,
    }


def load_templates(run_id: str) -> list[tuple[bytes, bytes]]:
    """Serialize invariant fields once, keeping per-publication UTC and wire bytes."""
    parts = []
    for index in range(VEHICLES_PER_LOAD_RUN):
        payload = {
            "vehicle_id": f"{run_id}-{index:03d}",
            "latitude": 40.205,
            "longitude": 44.492,
            "speed_mps": 5.0,
            "heading_deg": 0.0,
            "timestamp": "",
            "schema_version": "0.2",
        }
        prefix, suffix = json.dumps(payload).encode("ascii").rsplit(b'"timestamp": ""', 1)
        parts.append((prefix + b'"timestamp": "', b'"' + suffix))
    return parts


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--duration-s", type=float, default=60.0)
    parser.add_argument("--rate", type=float, default=1500.0)
    parser.add_argument("--drain-timeout-s", type=float, default=180.0)
    parser.add_argument("--host", default=os.getenv("MQTT_HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.getenv("MQTT_PORT", "1884")))
    parser.add_argument(
        "--output",
        type=Path,
        default=ROOT / "sim" / "output" / "mvp-load-test" / "load-summary.json",
    )
    parser.add_argument(
        "--raw-output",
        type=Path,
        default=ROOT / "sim" / "output" / "mvp-load-test" / "load-raw.jsonl",
    )
    args = parser.parse_args()
    if args.duration_s <= 0 or args.rate <= 0 or args.drain_timeout_s <= 0:
        parser.error("--duration-s, --rate, and --drain-timeout-s must be positive")

    username, password = load_mqtt_credentials()
    run_id = f"load-{uuid.uuid4().hex}"
    templates = load_templates(run_id)
    run_prefix = run_id.encode("ascii") + b"-"
    connected = threading.Event()
    publisher_connected = threading.Event()
    connection_errors: list[str] = []
    counts_lock = threading.Lock()
    pubacks = 0
    broker_delivered = 0
    window_pubacks = 0
    window_delivered = 0
    window_start = float("inf")
    window_deadline = float("inf")
    broker_system_metrics: dict[str, int | str] = {}
    broker_metrics_ready = threading.Event()

    def broker_system_snapshot() -> dict[str, int | str]:
        with counts_lock:
            return dict(broker_system_metrics)

    subscriber = Client(
        CallbackAPIVersion.VERSION2,
        client_id=f"vyro-load-subscriber-{uuid.uuid4().hex[:12]}",
        clean_session=True,
    )
    publisher = Client(
        CallbackAPIVersion.VERSION2,
        client_id=f"vyro-load-publisher-{uuid.uuid4().hex[:12]}",
        clean_session=True,
    )
    publisher.max_queued_messages_set(5000)
    publisher.max_inflight_messages_set(PUBLISHER_MAX_INFLIGHT_MESSAGES)
    if username:
        subscriber.username_pw_set(username, password)
        publisher.username_pw_set(username, password)

    def on_connect(
        client: Client,
        userdata: object,
        flags: object,
        reason_code: object,
        properties: object,
    ) -> None:
        del userdata, flags, properties
        if getattr(reason_code, "is_failure", False):
            connection_errors.append(f"observer MQTT connect rejected: {reason_code}")
            connected.set()
            return
        result, _ = client.subscribe(
            [
                (TOPIC, 0),
                (BROKER_DROP_METRIC, 0),
                (BROKER_STORED_METRIC, 0),
            ]
        )
        if result != mqtt.MQTT_ERR_SUCCESS:
            connection_errors.append(
                f"observer MQTT subscribe failed with code {result}"
            )
            connected.set()

    def on_subscribe(
        client: object,
        userdata: object,
        mid: int,
        reason_codes: list[object],
        properties: object,
    ) -> None:
        del client, userdata, mid, properties
        if any(getattr(reason, "is_failure", False) for reason in reason_codes):
            connection_errors.append(
                "broker rejected the load-test observer subscription"
            )
        connected.set()

    def on_publisher_connect(
        client: object,
        userdata: object,
        flags: object,
        reason_code: object,
        properties: object,
    ) -> None:
        del client, userdata, flags, properties
        if getattr(reason_code, "is_failure", False):
            connection_errors.append(f"publisher MQTT connect rejected: {reason_code}")
        publisher_connected.set()

    def on_sub_message(client: object, userdata: object, message: object) -> None:
        nonlocal broker_delivered, window_delivered
        del client, userdata
        topic = str(getattr(message, "topic", ""))
        raw_payload = bytes(message.payload)
        if topic.startswith("$SYS/"):
            raw_value = raw_payload.decode("ascii", errors="replace")
            try:
                value: int | str = int(raw_value)
            except ValueError:
                value = raw_value
            with counts_lock:
                broker_system_metrics[topic] = value
                if BROKER_DROP_METRIC in broker_system_metrics:
                    broker_metrics_ready.set()
            return
        if run_prefix in raw_payload:
            received_at = time.perf_counter()
            with counts_lock:
                broker_delivered += 1
                if window_start <= received_at < window_deadline:
                    window_delivered += 1

    def on_publish(
        client: object,
        userdata: object,
        mid: int,
        reason_code: object,
        properties: object,
    ) -> None:
        nonlocal pubacks, window_pubacks
        del client, userdata, mid, properties
        if not getattr(reason_code, "is_failure", False):
            acknowledged_at = time.perf_counter()
            with counts_lock:
                pubacks += 1
                if window_start <= acknowledged_at < window_deadline:
                    window_pubacks += 1

    subscriber.on_connect = on_connect
    subscriber.on_subscribe = on_subscribe
    subscriber.on_message = on_sub_message
    publisher.on_connect = on_publisher_connect
    publisher.on_publish = on_publish
    subscriber.connect(args.host, args.port, keepalive=10)
    subscriber.loop_start()
    if not connected.wait(10) or connection_errors:
        error = "; ".join(connection_errors) or "subscription timed out"
        raise RuntimeError(f"load-test observer could not subscribe: {error}")
    if not broker_metrics_ready.wait(3):
        raise RuntimeError("Mosquitto did not publish its dropped-message counter")

    publisher.connect(args.host, args.port, keepalive=10)
    publisher.loop_start()
    if not publisher_connected.wait(10) or connection_errors:
        error = "; ".join(connection_errors) or "publisher connection timed out"
        raise RuntimeError(f"load-test publisher could not connect: {error}")

    before_ingestion = get_json("http://127.0.0.1:8000/metrics/ingestion").get(TOPIC, {})
    before_persistence = get_json("http://127.0.0.1:8000/metrics/persistence")
    before_command_latency = get_json("http://127.0.0.1:8000/metrics/command-latency")
    containers_before = docker_container_states()
    broker_system_before = broker_system_snapshot()
    started_at = utc_now()
    commands_before = sqlite_command_counts(started_at)
    resource_samples: list[dict[str, Any]] = []
    raw_samples: list[dict[str, Any]] = []
    monitor_errors: list[str] = []
    monitoring_stop = threading.Event()
    max_queue_depth_during_window = 0
    max_inflight_during_window = 0
    requested = 0
    queued_for_publish = 0
    publish_failures = 0
    scheduled_messages = 0
    skipped = {"expired_batch": 0, "window_ended": 0, "inflight_limit": 0}

    def resource_monitor() -> None:
        nonlocal max_queue_depth_during_window
        while not monitoring_stop.wait(5.0):
            try:
                sample = {
                    "elapsed_s": round(time.perf_counter() - start, 3),
                    "ingestion": get_json(
                        "http://127.0.0.1:8000/metrics/ingestion"
                    ).get(TOPIC, {}),
                    "persistence": get_json(
                        "http://127.0.0.1:8000/metrics/persistence"
                    ),
                    "resources": docker_resources(),
                    "broker_system": broker_system_snapshot(),
                }
                if monitoring_stop.is_set():
                    return
                raw_samples.append(sample)
                resource_samples.append(sample["resources"])
                max_queue_depth_during_window = max(
                    max_queue_depth_during_window,
                    int(sample["persistence"].get("queue_depth", 0)),
                )
            except (OSError, ValueError, RuntimeError) as exc:
                monitor_errors.append(str(exc))

    monitor = threading.Thread(
        target=resource_monitor,
        name="vyro-load-resource-monitor",
        daemon=True,
    )

    started_at = utc_now()
    start = time.perf_counter()
    deadline = start + args.duration_s

    with counts_lock:
        window_start = start
        window_deadline = deadline

    monitor.start()

    timing = []
    batch_seconds = []
    for budget, available in paced_batches(args.rate, args.duration_s, start, timing=timing):
        scheduled_messages += budget

        if not available:
            skipped["expired_batch"] += budget
            continue

        batch_start = time.perf_counter()
        for index in range(budget):
            if time.perf_counter() >= deadline:
                skipped["window_ended"] += budget - index
                break

            with counts_lock:
                inflight = queued_for_publish - pubacks

            max_inflight_during_window = max(
                max_inflight_during_window, inflight
            )

            if inflight >= PUBLISHER_MAX_INFLIGHT_MESSAGES:
                skipped["inflight_limit"] += 1
                continue

            prefix, suffix = templates[requested % VEHICLES_PER_LOAD_RUN]
            result = publisher.publish(TOPIC, prefix + utc_now().encode("ascii") + suffix, qos=1)
            requested += 1

            if result.rc == mqtt.MQTT_ERR_SUCCESS:
                queued_for_publish += 1
            else:
                publish_failures += 1
        batch_seconds.append(time.perf_counter() - batch_start)

    time.sleep(max(0.0, deadline - time.perf_counter()))
    monitoring_stop.set()

    window_ended = deadline
    window_ended_at = utc_now()

    # Sample ingestion immediately, before joining the monitor.
    ingestion_at_window_end = get_json(
        "http://127.0.0.1:8000/metrics/ingestion"
    ).get(TOPIC, {})

    # Include HTTP sampling time in the denominator.
    elapsed = time.perf_counter() - start

    with counts_lock:
        broker_delivered_at_window_end = window_delivered
        puback_count_at_window_end = window_pubacks
        broker_system_at_window_end = dict(broker_system_metrics)

    command_latency_at_window_end = get_json(
        "http://127.0.0.1:8000/metrics/command-latency"
    )
    commands_at_window_end = sqlite_command_counts(
        started_at, window_ended_at
    )

    monitor.join(timeout=20)
    if monitor.is_alive():
        monitor_errors.append("Resource monitor shutdown timeout")

    publish_deadline = time.perf_counter() + 30
    while time.perf_counter() < publish_deadline:
        with counts_lock:
            if pubacks >= queued_for_publish:
                break
        time.sleep(0.05)

    drain_started = time.perf_counter()
    drain_deadline = drain_started + args.drain_timeout_s
    ingestion_after = ingestion_at_window_end
    persistence_after = get_json("http://127.0.0.1:8000/metrics/persistence")
    stable_empty_queue_samples = 0
    with counts_lock:
        expected_backend_messages = pubacks
    while time.perf_counter() < drain_deadline:
        ingestion_after = get_json(
            "http://127.0.0.1:8000/metrics/ingestion"
        ).get(TOPIC, {})
        persistence_after = get_json(
            "http://127.0.0.1:8000/metrics/persistence"
        )
        received_delta = int(ingestion_after.get("received", 0)) - int(
            before_ingestion.get("received", 0)
        )
        if persistence_after.get("queue_depth") == 0:
            stable_empty_queue_samples += 1
        else:
            stable_empty_queue_samples = 0
        with counts_lock:
            delivered_count = broker_delivered
        if (
            delivered_count >= expected_backend_messages
            and received_delta >= expected_backend_messages
            and stable_empty_queue_samples >= 3
        ):
            break
        time.sleep(1)

    received_delta = int(ingestion_after.get("received", 0)) - int(
        before_ingestion.get("received", 0)
    )
    ingestion_after = get_json("http://127.0.0.1:8000/metrics/ingestion").get(TOPIC, {})
    received_delta = int(ingestion_after.get("received", 0)) - int(
        before_ingestion.get("received", 0)
    )
    accepted_delta = int(ingestion_after.get("accepted", 0)) - int(
        before_ingestion.get("accepted", 0)
    )
    rejected_delta = int(ingestion_after.get("rejected", 0)) - int(
        before_ingestion.get("rejected", 0)
    )
    command_latency_after = get_json("http://127.0.0.1:8000/metrics/command-latency")
    commands_after = sqlite_command_counts(started_at)
    run_database = sqlite_run_counts(run_id)
    after_resources = docker_resources()
    broker_system_after_drain = broker_system_snapshot()
    persisted_run = int(run_database["persisted"])
    rejection_reasons = run_database.get("rejection_reasons", {})
    all_rejections_rate_limited = (
        sum(int(count) for count in rejection_reasons.values())
        == int(run_database["rejected"])
        and all(reason == "rate limit exceeded" for reason in rejection_reasons)
    )
    drop_count_before = broker_system_before.get(BROKER_DROP_METRIC)
    drop_count_after = broker_system_after_drain.get(BROKER_DROP_METRIC)
    broker_drop_delta = (
        int(drop_count_after) - int(drop_count_before)
        if isinstance(drop_count_before, int) and isinstance(drop_count_after, int)
        else None
    )

    with counts_lock:
        delivered_count = broker_delivered
        puback_count = pubacks
    backend_drain_ok = backend_drain_completed(
        expected_messages=expected_backend_messages,
        broker_delivered=delivered_count,
        backend_received=received_delta,
        sqlite_persisted=persisted_run,
        queue_depth=int(persistence_after.get("queue_depth", -1)),
        stable_empty_queue_samples=stable_empty_queue_samples,
    )
    backend_accepted_during_measurement = int(
        ingestion_at_window_end.get("accepted", 0)
    ) - int(before_ingestion.get("accepted", 0))
    backend_accepted_rate = backend_accepted_during_measurement / elapsed
    drain_error = None
    if not backend_drain_ok:
        drain_error = (
            "backend did not receive and persist all broker-delivered run "
            f"messages before the drain deadline (broker={delivered_count}/"
            f"{expected_backend_messages}, received={received_delta}/"
            f"{expected_backend_messages}, persisted={persisted_run}/"
            f"{expected_backend_messages}, queue_depth="
            f"{persistence_after.get('queue_depth')}, "
            f"stable_empty_samples={stable_empty_queue_samples})"
        )
    backend_acceptance = backend_acceptance_passed(
        drain_completed=backend_drain_ok,
        backend_accepted_rate_msg_s=backend_accepted_rate,
        requested=requested,
        queued=queued_for_publish,
        pubacks=puback_count,
        broker_delivered=delivered_count,
        backend_received=received_delta,
        backend_accepted=accepted_delta,
        backend_rejected=rejected_delta,
        sqlite_persisted=persisted_run,
        sqlite_accepted=int(run_database["accepted"]),
        sqlite_rejected=int(run_database["rejected"]),
        publish_failures=publish_failures,
        all_rejections_rate_limited=all_rejections_rate_limited,
    )
    backend_completion_time_s = round(time.perf_counter() - window_ended, 3)

    recovery_id = f"recovery-{uuid.uuid4().hex}"
    recovery_payloads = []
    for index in range(10):
        payload = {
            "vehicle_id": f"{recovery_id}-{index}",
            "latitude": 40.205,
            "longitude": 44.492,
            "speed_mps": 5.0,
            "heading_deg": 0.0,
            "timestamp": utc_now(),
            "schema_version": "0.2",
        }
        recovery_payloads.append(publisher.publish(TOPIC, json.dumps(payload), qos=1))
    recovery_deadline = time.perf_counter() + 30
    recovery_db: dict[str, int] = {}
    while time.perf_counter() < recovery_deadline:
        recovery_db = sqlite_run_counts(recovery_id)
        if recovery_db["accepted"] >= 10:
            break
        time.sleep(0.5)
    containers_after = docker_container_states()
    no_unexpected_restarts = container_restarts_unchanged(
        containers_before,
        containers_after,
    )
    backend_acceptance = (
        backend_acceptance
        and no_unexpected_restarts
        and broker_drop_delta == 0
        and not monitor_errors
        and persistence_after["write_failures"]
        == before_persistence["write_failures"]
        and recovery_db.get("accepted", 0) == 10
        and recovery_db.get("persisted", 0) == 10
    )
    publisher.disconnect()
    publisher.loop_stop()
    subscriber.disconnect()
    subscriber.loop_stop()

    received_delta = int(ingestion_after.get("received", 0)) - int(
        before_ingestion.get("received", 0)
    )
    accepted_delta = int(ingestion_after.get("accepted", 0)) - int(
        before_ingestion.get("accepted", 0)
    )
    rejected_delta = int(ingestion_after.get("rejected", 0)) - int(
        before_ingestion.get("rejected", 0)
    )
    summary = {
        "run_id": run_id,
        "started_at_utc": started_at,
        "measurement_duration_s": round(elapsed, 3),
        "clock": vars(time.get_clock_info("perf_counter")),
        "requested_rate_msg_s": args.rate,
        "publisher_requested_messages": requested,
        "publisher_queued_messages": queued_for_publish,
        "publisher_max_inflight_during_window": max_inflight_during_window,
        "publisher_max_inflight_limit": PUBLISHER_MAX_INFLIGHT_MESSAGES,
        "publisher_submit_attempts": requested,
        "publisher_scheduled_messages": scheduled_messages,
        "publisher_transport": "paho",
        "pacing": {
            "late_before_sleep": timing_stats([x for x, _ in timing]),
            "sleep_overshoot": timing_stats([y for _, y in timing]),
            "publish_batch": timing_stats(batch_seconds),
        },
        "publisher_skipped_messages": scheduled_messages - requested,
        "publisher_skipped_by_reason": skipped,
        "measurement_duration_precise_s": elapsed,
        "publisher_window_duration_s": args.duration_s,
        "backend_sample_delay_s": round(elapsed - args.duration_s, 3),
        "monitoring_errors": monitor_errors,
        "publisher_submission_failure_count": max(
            0,
            requested - queued_for_publish,
        ),
        "publisher_call_rate_msg_s": round(requested / elapsed, 3),
        "vehicle_identity_count": min(VEHICLES_PER_LOAD_RUN, requested),
        "publisher_actual_rate_msg_s": round(
            puback_count_at_window_end / args.duration_s,
            3,
        ),
        "publisher_puback_messages": puback_count,
        "publisher_puback_messages_at_window_end": puback_count_at_window_end,
        "publisher_failure_count": publish_failures,
        "publisher_missing_puback_count": max(
            0,
            queued_for_publish - puback_count,
        ),
        "publisher_acknowledged_rate_during_window_msg_s": round(
            puback_count_at_window_end / args.duration_s,
            3,
        ),
        "broker_observer_rate_during_window_msg_s": round(
            broker_delivered_at_window_end / args.duration_s,
            3,
        ),
        "broker_observer_delivered_at_window_end": broker_delivered_at_window_end,
        "broker_delivered_run_messages": delivered_count,
        "backend_received_during_measurement": int(
            ingestion_at_window_end.get("received", 0)
        )
        - int(before_ingestion.get("received", 0)),
        "backend_accepted_during_measurement": int(
            ingestion_at_window_end.get("accepted", 0)
        )
        - int(before_ingestion.get("accepted", 0)),
        "backend_accepted_rate_during_measurement_msg_s": round(
            backend_accepted_rate,
            3,
        ),
        "backend_accepted_rate_target_msg_s": MIN_BACKEND_INGRESS_RATE_MSG_S,
        "backend_accepted_rate_target_met": (
            backend_accepted_rate >= MIN_BACKEND_INGRESS_RATE_MSG_S
        ),
        "backend_rejected_during_measurement": int(
            ingestion_at_window_end.get("rejected", 0)
        )
        - int(before_ingestion.get("rejected", 0)),
        "backend_ingress_rate_during_measurement_msg_s": round(
            (
                int(ingestion_at_window_end.get("received", 0))
                - int(before_ingestion.get("received", 0))
            )
            / elapsed,
            3,
        ),
        "backend_received_messages_delta": received_delta,
        "backend_accepted_messages_delta": accepted_delta,
        "backend_rejected_messages_delta": rejected_delta,
        "sqlite_persisted_run_messages": persisted_run,
        "sqlite_accepted_run_messages": (
            int(run_database["accepted"]) if run_database else None
        ),
        "sqlite_rejected_run_messages": (
            int(run_database["rejected"]) if run_database else None
        ),
        "sqlite_rejection_reasons": rejection_reasons,
        "all_rejections_rate_limited": all_rejections_rate_limited,
        "loss": {
            "publisher_to_broker": max(0, queued_for_publish - puback_count),
            "broker_to_observer": max(0, puback_count - delivered_count),
            "broker_to_backend": max(0, puback_count - received_delta),
            "broker_drop_counter_delta": broker_drop_delta,
            "broker_to_backend_unaccounted_after_drop_counter": (
                max(0, puback_count - received_delta - broker_drop_delta)
                if broker_drop_delta is not None
                else None
            ),
            "backend_to_sqlite": (
                max(0, received_delta - persisted_run)
            ),
        },
        "backend_drain_expected_messages": expected_backend_messages,
        "backend_drain_completed": backend_drain_ok,
        "backend_acceptance_passed": backend_acceptance,
        "broker_system_metrics_before": broker_system_before,
        "broker_system_metrics_at_window_end": broker_system_at_window_end,
        "broker_system_metrics_after_drain": broker_system_after_drain,
        "broker_publish_messages_dropped_delta": broker_drop_delta,
        "backend_service_states_before": containers_before,
        "backend_service_states_after": containers_after,
        "no_unexpected_service_restarts": no_unexpected_restarts,
        "backend_completion_time_after_window_s": backend_completion_time_s,
        "persistence_drain_error": drain_error,
        "backend_queue_depth_after_drain": persistence_after.get("queue_depth"),
        "backend_peak_queue_depth_lifetime": persistence_after.get("peak_queue_depth"),
        "backend_max_queue_depth_during_window": max_queue_depth_during_window,
        "sqlite_write_metrics": persistence_after,
        "sqlite_write_metrics_before": before_persistence,
        "command_latency_before": before_command_latency,
        "command_latency_during_measurement": command_latency_delta(
            before_command_latency,
            command_latency_at_window_end,
        ),
        "command_latency_after": command_latency_after,
        "command_counts_before": commands_before,
        "command_counts_during_measurement": command_completion_summary(
            commands_at_window_end
        ),
        "command_counts_after": commands_after,
        "resource_samples": resource_samples,
        "resources_after": after_resources,
        "post_load_recovery": {
            "messages_sent": len(recovery_payloads),
            "accepted_persisted": recovery_db.get("accepted", 0) >= 10,
            "database_counts": recovery_db,
        },
        "raw_sample_count": len(raw_samples),
    }

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.raw_output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    args.raw_output.write_text(
        "".join(json.dumps(sample, sort_keys=True) + "\n" for sample in raw_samples),
        encoding="utf-8",
    )
    print(json.dumps(summary, indent=2, sort_keys=True))
    print(f"Summary: {args.output}")
    print(f"Raw samples: {args.raw_output}")
    return 0 if backend_acceptance and recovery_db.get("accepted", 0) >= 10 else 1


if __name__ == "__main__":
    raise SystemExit(main())
