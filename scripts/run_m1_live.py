"""Run a wall-clock SUMO/MQTT/backend control integration with fallback."""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import socket
import sqlite3
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import UTC, datetime, timedelta
from pathlib import Path
from threading import Event
from typing import TextIO

ROOT = Path(__file__).resolve().parents[1]
STATUS_PERSISTENCE_GRACE_S = 15


def _read_env_file(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def _wait_for_backend(deadline: float) -> None:
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(
                "http://127.0.0.1:8000/health",
                timeout=2,
            ) as response:
                health = json.loads(response.read())
            if health.get("mqtt_connected") == "true":
                return
        except (OSError, urllib.error.URLError, json.JSONDecodeError):
            time.sleep(0.5)
    raise TimeoutError("backend did not become healthy and connect to MQTT")


def _sanitize_text(text: str, env: dict[str, str]) -> str:
    for key in ("MQTT_USERNAME", "MQTT_PASSWORD"):
        value = env.get(key)
        if value:
            text = text.replace(value, "[REDACTED]")
    return re.sub(
        r"(?i)(MQTT_(?:USERNAME|PASSWORD)\s*[=:]\s*)\S+",
        r"\1[REDACTED]",
        text,
    )


def _write_backend_log_config(output: Path) -> Path:
    config_path = output / "backend-logging.json"
    config_path.write_text(
        json.dumps(
            {
                "version": 1,
                "disable_existing_loggers": False,
                "formatters": {
                    "standard": {
                        "format": "%(asctime)s %(levelname)s %(name)s %(message)s"
                    }
                },
                "handlers": {
                    "console": {
                        "class": "logging.StreamHandler",
                        "formatter": "standard",
                        "stream": "ext://sys.stdout",
                    }
                },
                "loggers": {
                    "uvicorn": {
                        "handlers": ["console"],
                        "level": "INFO",
                        "propagate": False,
                    },
                    "uvicorn.access": {
                        "handlers": ["console"],
                        "level": "INFO",
                        "propagate": False,
                    },
                },
                "root": {"handlers": ["console"], "level": "INFO"},
            },
            indent=2,
            sort_keys=True,
        )
        + "\n",
        encoding="utf-8",
    )
    return config_path


def _broker_log_tail(path: Path, env: dict[str, str], lines: int = 20) -> str:
    if not path.is_file():
        return "broker log not created"
    content = path.read_text(encoding="utf-8", errors="replace")
    return _sanitize_text("\n".join(content.splitlines()[-lines:]), env)


def _wait_for_broker(
    process: subprocess.Popen[bytes],
    *,
    port: int,
    username: str,
    password: str,
    broker_log: Path,
    env: dict[str, str],
    deadline: float,
) -> None:
    from paho.mqtt.client import CallbackAPIVersion, Client

    last_error = "no authenticated connection attempt completed"
    while time.monotonic() < deadline:
        exit_code = process.poll()
        if exit_code is not None:
            raise RuntimeError(
                f"local Mosquitto exited with code {exit_code}; "
                f"broker.log tail:\n{_broker_log_tail(broker_log, env)}"
            )
        connected = Event()
        connection_error: list[str] = []
        client = Client(
            CallbackAPIVersion.VERSION2,
            client_id=f"vyro-readiness-{os.getpid()}",
        )
        client.username_pw_set(username, password)

        def on_connect(
            client: object,
            userdata: object,
            flags: object,
            reason_code: object,
            properties: object,
            ready_event: Event = connected,
            connection_errors: list[str] = connection_error,
        ) -> None:
            del client, userdata, flags, properties
            if getattr(reason_code, "is_failure", False):
                connection_errors.append(str(reason_code))
            ready_event.set()

        client.on_connect = on_connect
        try:
            client.connect("127.0.0.1", port, keepalive=5)
            client.loop_start()
            if connected.wait(min(1.0, max(0.0, deadline - time.monotonic()))):
                if connection_error:
                    raise RuntimeError(
                        "authenticated Mosquitto readiness check was rejected "
                        f"(CONNACK {connection_error[-1]}); "
                        f"broker.log tail:\n{_broker_log_tail(broker_log, env)}"
                    )
                client.disconnect()
                return
            last_error = "authenticated MQTT CONNACK was not received"
        except (OSError, TimeoutError) as exc:
            last_error = f"{type(exc).__name__}: {exc}"
        finally:
            if client.is_connected():
                client.disconnect()
            client.loop_stop()
        time.sleep(min(0.1, max(0.0, deadline - time.monotonic())))
    exit_code = process.poll()
    if exit_code is not None:
        raise RuntimeError(
            f"local Mosquitto exited with code {exit_code}; "
            f"broker.log tail:\n{_broker_log_tail(broker_log, env)}"
        )
    raise TimeoutError(
        f"local Mosquitto did not accept authenticated readiness checks: {last_error}; "
        f"broker.log tail:\n{_broker_log_tail(broker_log, env)}"
    )


def _password_access_diagnostics(password_file: Path) -> dict[str, object]:
    result: dict[str, object] = {
        "process_uid": os.geteuid() if hasattr(os, "geteuid") else None,
        "password_file_readable_by_launcher": os.access(password_file, os.R_OK),
    }
    for name, path in (
        ("password_file", password_file),
        ("parent_directory", password_file.parent),
    ):
        try:
            details = path.stat()
            result[name] = {
                "mode": oct(details.st_mode & 0o777),
                "owner_uid": details.st_uid if hasattr(details, "st_uid") else None,
                "readable": os.access(path, os.R_OK),
                "searchable": os.access(path, os.X_OK) if path.is_dir() else None,
            }
        except OSError as exc:
            result[name] = {"stat_error": type(exc).__name__}
    ancestors = []
    path = password_file.parent
    while True:
        ancestors.append({
            "path": str(path),
            "searchable": os.access(path, os.X_OK),
        })
        if path.parent == path:
            break
        path = path.parent
    result["parent_path_access"] = ancestors
    return result


def _assert_port_available(port: int) -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        try:
            probe.bind(("127.0.0.1", port))
        except OSError as exc:
            raise RuntimeError(
                f"local broker port {port} is already occupied: {exc}"
            ) from exc


def _process_identity(process: subprocess.Popen[bytes]) -> dict[str, object]:
    result: dict[str, object] = {"pid": process.pid}
    if os.name == "nt":
        return result
    identity = subprocess.run(
        ["ps", "-o", "euid=,egid=,user=", "-p", str(process.pid)],
        check=False,
        capture_output=True,
        text=True,
    ).stdout.strip()
    fields = identity.split()
    if len(fields) == 3:
        result.update(
            effective_uid=int(fields[0]),
            effective_gid=int(fields[1]),
            user=fields[2],
        )
    return result


def _sanitize_logs(output: Path, env: dict[str, str]) -> None:
    for name in ("broker", "backend", "bridge", "dashboard"):
        path = output / f"{name}.log"
        if path.is_file():
            path.write_text(
                _sanitize_text(path.read_text(encoding="utf-8", errors="replace"), env),
                encoding="utf-8",
            )


def _process_resources(pid: int) -> dict[str, int]:
    status_file = Path("/proc") / str(pid) / "status"
    if not status_file.is_file():
        return {}
    values: dict[str, int] = {}
    for line in status_file.read_text(encoding="utf-8").splitlines():
        if line.startswith("VmRSS:"):
            values["rss_kib"] = int(line.split()[1])
        elif line.startswith("Threads:"):
            values["threads"] = int(line.split()[1])
    return values


def _record_process_health(
    stream: TextIO,
    processes: dict[str, subprocess.Popen[bytes] | None],
) -> None:
    record = {
        "timestamp_utc": datetime.now(UTC).isoformat(),
        "processes": {
            name: (
                {
                    "pid": process.pid,
                    "exit_code": process.poll(),
                    "resources": _process_resources(process.pid),
                }
                if process is not None
                else None
            )
            for name, process in processes.items()
        },
    }
    stream.write(json.dumps(record, sort_keys=True) + "\n")
    stream.flush()


def _wait_for_dashboard(deadline: float) -> None:
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen("http://127.0.0.1:5173/", timeout=2) as response:
                if response.status == 200 and b'id="root"' in response.read():
                    return
        except (OSError, urllib.error.URLError):
            time.sleep(0.5)
    raise TimeoutError("dashboard development server did not become ready")


def _start_policy() -> None:
    request = urllib.request.Request(
        "http://127.0.0.1:5173/api/scenario",
        data=json.dumps({
            "name": "normal_seed100",
            "action": "start",
            "policy": "vyro",
        }).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=5) as response:
        result = json.loads(response.read())
    if result.get("status") != "running":
        raise RuntimeError(f"VYRO scenario did not start: {result}")


def _acknowledged_signals(database: Path) -> set[str]:
    if not database.is_file():
        return set()
    with sqlite3.connect(database, timeout=1) as connection:
        rows = connection.execute(
            """
            SELECT DISTINCT signal_id FROM received_acknowledgments
            WHERE applied = 1
            """
        ).fetchall()
    return {str(row[0]) for row in rows}


def _last_simulation_time(bridge_log: Path) -> float | None:
    if not bridge_log.is_file():
        return None
    pattern = re.compile(r"\bbridge_tick\b.*?\bsim_time=([0-9]+(?:\.[0-9]+)?)")
    with bridge_log.open("rb") as log_file:
        log_file.seek(0, os.SEEK_END)
        end = log_file.tell()
        log_file.seek(max(0, end - 65536))
        lines = log_file.read().decode("utf-8", errors="replace").splitlines()
    simulation_times = [
        float(match.group(1))
        for line in lines
        if (match := pattern.search(line)) is not None
    ]
    return max(simulation_times) if simulation_times else None


def _reconcile_commands(
    database: Path,
    *,
    published_after: str | None = None,
    published_before: str | None = None,
    status_before: str | None = None,
    status_after: str | None = None,
    acknowledgement_before: str | None = None,
) -> dict[str, object]:
    if not database.is_file():
        raise FileNotFoundError(f"SQLite integration database not created: {database}")
    with sqlite3.connect(database, timeout=1) as connection:
        published_query = (
            "SELECT command_id, signal_id, published_at FROM published_commands"
        )
        published_filters: list[str] = []
        published_parameters: list[str] = []
        if published_after is not None:
            published_filters.append("published_at >= ?")
            published_parameters.append(published_after)
        if published_before is not None:
            published_filters.append("published_at < ?")
            published_parameters.append(published_before)
        if published_filters:
            published_query += " WHERE " + " AND ".join(published_filters)
        published = connection.execute(
            published_query,
            published_parameters,
        ).fetchall()
        acknowledgements = connection.execute(
            "SELECT command_id, applied, received_at FROM received_acknowledgments"
        ).fetchall()
        status_query = (
            "SELECT command_id, status, timestamp FROM acknowledgement_statuses"
        )
        status_filters: list[str] = []
        status_parameters: list[str] = []
        if status_after is not None:
            status_filters.append("timestamp >= ?")
            status_parameters.append(status_after)
        if status_before is not None:
            status_filters.append("timestamp < ?")
            status_parameters.append(status_before)
        if status_filters:
            status_query += " WHERE " + " AND ".join(status_filters)
        statuses = connection.execute(
            status_query + " ORDER BY timestamp",
            status_parameters,
        ).fetchall()
        status_without_command_id = sum(
            command_id is None for command_id, _, _ in statuses
        )
    published_ids = {str(command_id) for command_id, _, _ in published}
    ack_by_id = {
        str(command_id): bool(applied)
        for command_id, applied, received_at in acknowledgements
        if str(command_id) in published_ids
        and (
            acknowledgement_before is None
            or str(received_at) < acknowledgement_before
        )
    }
    latest_status: dict[str, str] = {}
    for command_id, status, _timestamp in statuses:
        if command_id is not None and str(command_id) in published_ids:
            latest_status[str(command_id)] = str(status)
    terminal_statuses = {
        "applied",
        "rejected",
        "delayed_applied",
        "delayed_rejected",
        "publish_failed",
        "timeout",
        "duplicate",
    }
    missing = [
        {
            "command_id": str(command_id),
            "signal_id": str(signal_id),
            "published_at": str(published_at),
        }
        for command_id, signal_id, published_at in published
        if str(command_id) not in ack_by_id
        and latest_status.get(str(command_id)) not in terminal_statuses
    ]
    status_missing = [
        {
            "command_id": str(command_id),
            "signal_id": str(signal_id),
            "published_at": str(published_at),
        }
        for command_id, signal_id, published_at in published
        if latest_status.get(str(command_id)) not in terminal_statuses
    ]
    counts = {
        "applied": sum(value is True for value in ack_by_id.values()),
        "rejected": sum(value is False for value in ack_by_id.values()),
        "delayed": sum(
            status in {"delayed_applied", "delayed_rejected"}
            for _, status, _ in statuses
        ),
        "publish_failed": sum(status == "publish_failed" for _, status, _ in statuses),
        "timed_out": sum(status == "timeout" for _, status, _ in statuses),
        "duplicate": sum(status == "duplicate" for _, status, _ in statuses),
    }
    return {
        "published": len(published),
        "acknowledged": len(ack_by_id),
        "missing": missing,
        "status_missing": status_missing,
        "status_without_command_id": int(status_without_command_id),
        "terminal_status_by_id": latest_status,
        "status_events": [
            {
                "command_id": str(command_id),
                "status": str(status),
                "timestamp": str(timestamp),
            }
            for command_id, status, timestamp in statuses
        ],
        "terminal_statuses": counts,
    }


def _reconciliation_summary(reconciliation: dict[str, object]) -> dict[str, object]:
    return {
        key: reconciliation[key]
        for key in (
            "published",
            "acknowledged",
            "missing",
            "status_missing",
            "status_without_command_id",
            "terminal_statuses",
        )
    }


def _healthy_interval_failures(statuses: dict[str, int]) -> dict[str, int]:
    return {
        status: statuses[status]
        for status in ("publish_failed", "timed_out")
        if statuses[status]
    }


def _terminate(process: subprocess.Popen[bytes] | None) -> None:
    if process is None or process.poll() is not None:
        return
    process.terminate()
    try:
        process.wait(timeout=10)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=5)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live-seconds", type=int, default=300)
    parser.add_argument(
        "--broker-kill-after",
        type=int,
        default=240,
        help="SUMO simulation time at which to stop the broker",
    )
    parser.add_argument("--realtime-delay", type=float, default=1.0)
    parser.add_argument("--broker-port", type=int, default=1884)
    parser.add_argument("--output-dir", type=Path)
    args = parser.parse_args()
    if args.live_seconds < 60 or not 10 <= args.broker_kill_after < args.live_seconds:
        raise ValueError("require live-seconds >= 60 and 10 <= broker-kill-after < live-seconds")
    if args.realtime_delay <= 0:
        raise ValueError("realtime-delay must be positive for a wall-clock live run")

    sumo_home = os.getenv("SUMO_HOME")
    if not sumo_home:
        raise RuntimeError("Set SUMO_HOME before running this integration")
    env_file = ROOT / ".env"
    if not env_file.is_file():
        raise FileNotFoundError("Create .env with non-empty local MQTT credentials")
    env = os.environ.copy()
    env.update(_read_env_file(env_file))
    if not env.get("MQTT_USERNAME") or not env.get("MQTT_PASSWORD"):
        raise ValueError(".env must define MQTT_USERNAME and MQTT_PASSWORD")
    output = (
        args.output_dir.resolve()
        if args.output_dir is not None
        else ROOT / "sim" / "output" / f"m1-live-{args.live_seconds}s"
    )
    if output.exists():
        raise FileExistsError(f"Refusing to overwrite live integration evidence: {output}")
    output.mkdir(parents=True)
    env.update({
        "MQTT_HOST": "127.0.0.1",
        "MQTT_PORT": str(args.broker_port),
        "SUMO_HOME": sumo_home,
        "VYRO_ORCHESTRATOR_INTERVAL_S": "1",
        "VYRO_COMMAND_ACK_TIMEOUT_S": "5",
        "VYRO_SQLITE_DB_PATH": str(output / "m1-live.db"),
    })
    signals_file = ROOT / "sim" / "signals.json"
    signals = json.loads(signals_file.read_text(encoding="utf-8"))
    expected_signals = {str(record["signal_id"]) for record in signals}
    env["VYRO_CONTROLLED_SIGNAL_IDS"] = ",".join(sorted(expected_signals))
    env["PYTHONPATH"] = os.pathsep.join([
        str(ROOT / "backend" / "src"),
        str(ROOT / "controller" / "src"),
        str(Path(sumo_home) / "tools"),
        env.get("PYTHONPATH", ""),
    ])

    broker = shutil.which("mosquitto") or str(
        Path(os.getenv("ProgramFiles", "C:\\Program Files"))
        / "Mosquitto"
        / "mosquitto.exe"
    )
    if not Path(broker).is_file():
        raise FileNotFoundError("Mosquitto executable not found on PATH")
    node_dir = Path(os.getenv("ProgramFiles", "C:\\Program Files")) / "nodejs"
    node = shutil.which("node") or str(node_dir / "node.exe")
    vite_cli = ROOT / "dashboard" / "node_modules" / "vite" / "bin" / "vite.js"
    if not Path(node).is_file() or not vite_cli.is_file():
        raise FileNotFoundError("Node.js and installed dashboard dependencies are required")
    password_file = ROOT / "mosquitto" / "data" / "passwords"
    if not password_file.is_file():
        raise FileNotFoundError(
            "Create the local broker password file at mosquitto/data/passwords"
        )
    password_access = _password_access_diagnostics(password_file)
    if not password_access["password_file_readable_by_launcher"]:
        raise PermissionError(
            "The broker launcher cannot read mosquitto/data/passwords; "
            "inspect diagnostics.json for owner and mode details"
        )
    if os.name != "nt" and not os.access(password_file.parent, os.X_OK):
        raise PermissionError(
            "The broker launcher cannot traverse mosquitto/data"
        )
    (output / "diagnostics.json").write_text(
        json.dumps(
            {
                "password_access": password_access,
                "broker_launch_uid": password_access["process_uid"],
                "broker_launched_as_non_root": (
                    password_access["process_uid"] not in (None, 0)
                ),
                "privilege_drop_expected": password_access["process_uid"] == 0,
            },
            indent=2,
            sort_keys=True,
        )
        + "\n",
        encoding="utf-8",
    )
    broker_config = output / "mosquitto.conf"
    broker_config.write_text(
        f"listener {args.broker_port} 127.0.0.1\n"
        "allow_anonymous false\n"
        f"password_file {password_file.as_posix()}\n"
        "persistence false\n"
        "log_dest stdout\n",
        encoding="utf-8",
    )
    database = Path(env["VYRO_SQLITE_DB_PATH"])
    healthy_started_text = ""
    process_health = (output / "process_health.jsonl").open("w", encoding="utf-8")
    logs = {
        "broker": (output / "broker.log").open("wb"),
        "backend": (output / "backend.log").open("wb"),
        "bridge": (output / "bridge.log").open("wb"),
        "dashboard": (output / "dashboard.log").open("wb"),
    }
    processes: dict[str, subprocess.Popen[bytes] | None] = {
        "broker": None,
        "backend": None,
        "bridge": None,
        "dashboard": None,
    }
    broker_identity: dict[str, object] | None = None
    broker_exit_code: int | None = None
    live_started_at: float | None = None
    try:
        _assert_port_available(args.broker_port)
        processes["broker"] = subprocess.Popen(
            [broker, "-c", str(broker_config)],
            cwd=ROOT,
            env=env,
            stdout=logs["broker"],
            stderr=subprocess.STDOUT,
        )
        _wait_for_broker(
            processes["broker"],
            port=args.broker_port,
            username=env["MQTT_USERNAME"],
            password=env["MQTT_PASSWORD"],
            broker_log=output / "broker.log",
            env=env,
            deadline=time.monotonic() + 15,
        )
        broker_identity = _process_identity(processes["broker"])

        processes["backend"] = subprocess.Popen(
            [sys.executable, "-u", "-m", "uvicorn", "vyro_backend.app:app",
             "--host", "127.0.0.1", "--port", "8000", "--log-config",
             str(_write_backend_log_config(output))],
            cwd=ROOT,
            env=env,
            stdout=logs["backend"],
            stderr=subprocess.STDOUT,
        )
        _wait_for_backend(time.monotonic() + 40)
        processes["dashboard"] = subprocess.Popen(
            [
                node,
                str(vite_cli),
                "--host",
                "127.0.0.1",
                "--port",
                "5173",
            ],
            cwd=ROOT / "dashboard",
            env=env,
            stdout=logs["dashboard"],
            stderr=subprocess.STDOUT,
        )
        _wait_for_dashboard(time.monotonic() + 40)

        routes = ROOT / "sim" / "output" / "d04_seed100" / "normal_seed100.rou.xml"
        if not routes.is_file():
            raise FileNotFoundError(
                "Generate normal seed 100 routes first with sim/run_demand_scenario.py"
            )
        bridge_command = [
            sys.executable,
            "-u",
            str(ROOT / "sim" / "sumo_mqtt_bridge.py"),
            str(ROOT / "sim" / "net" / "yerevan_v0.net.xml"),
            str(routes),
            "--port",
            str(args.broker_port),
            "--step-length",
            "1",
            "--command-timeout",
            "5",
            "--end",
            str(args.live_seconds),
            "--realtime-delay",
            str(args.realtime_delay),
            "--tripinfo-output",
            str(output / "tripinfo.xml"),
        ]
        healthy_started_at = datetime.now(UTC)
        healthy_started_text = healthy_started_at.isoformat()
        processes["bridge"] = subprocess.Popen(
            bridge_command,
            cwd=ROOT,
            env=env,
            stdout=logs["bridge"],
            stderr=subprocess.STDOUT,
        )
        live_started_at = time.monotonic()
        _start_policy()

        ack_deadline = time.monotonic() + min(90, args.broker_kill_after - 1)
        while time.monotonic() < ack_deadline:
            _record_process_health(process_health, processes)
            acknowledged = _acknowledged_signals(database)
            if expected_signals <= acknowledged:
                break
            if processes["bridge"].poll() is not None:
                raise RuntimeError("SUMO bridge exited before all signal acknowledgements")
            time.sleep(1)
        else:
            missing = sorted(expected_signals - _acknowledged_signals(database))
            raise RuntimeError(f"no applied acknowledgement for signals: {missing}")

        bridge_log = output / "bridge.log"
        next_health_check = time.monotonic()
        while True:
            simulation_time = _last_simulation_time(bridge_log)
            if (
                simulation_time is not None
                and simulation_time >= args.broker_kill_after
            ):
                break
            now = time.monotonic()
            if now >= next_health_check:
                _record_process_health(process_health, processes)
                if processes["bridge"].poll() is not None:
                    raise RuntimeError("SUMO bridge exited before broker-kill fallback")
                reconciliation = _reconcile_commands(
                    database,
                    published_after=healthy_started_text,
                    status_after=healthy_started_text,
                )
                statuses = reconciliation["terminal_statuses"]
                failures = _healthy_interval_failures(statuses)
                if failures:
                    raise RuntimeError(
                        "command publication or acknowledgement timed out during "
                        f"healthy operation: {failures}"
                    )
                checked_at = datetime.now(UTC)
                expired_before = checked_at - timedelta(
                    seconds=STATUS_PERSISTENCE_GRACE_S
                )
                overdue = [
                    item
                    for item in (
                        reconciliation["missing"] + reconciliation["status_missing"]
                    )
                    if datetime.fromisoformat(item["published_at"]) < expired_before
                ]
                if overdue:
                    overdue_ids = {item["command_id"] for item in overdue}
                    failure_evidence = {
                        "checked_at_utc": checked_at.isoformat(),
                        "overdue_cutoff_utc": expired_before.isoformat(),
                        "overdue": overdue,
                        "missing": reconciliation["missing"],
                        "status_missing": reconciliation["status_missing"],
                        "terminal_statuses": statuses,
                        "terminal_status_by_id": {
                            command_id: status
                            for command_id, status in reconciliation[
                                "terminal_status_by_id"
                            ].items()
                            if command_id in overdue_ids
                        },
                    }
                    (output / "lifecycle_failure.json").write_text(
                        json.dumps(failure_evidence, indent=2, sort_keys=True) + "\n",
                        encoding="utf-8",
                    )
                    raise RuntimeError(
                        "command lifecycle did not reconcile during healthy operation: "
                        f"{overdue}"
                    )
                next_health_check = now + 1
            time.sleep(0.1)
        broker_process = processes["broker"]
        _terminate(broker_process)
        if broker_process is not None:
            broker_exit_code = broker_process.returncode
        processes["broker"] = None
        broker_killed_at = datetime.now(UTC)
        broker_killed_text = broker_killed_at.isoformat()
        simulation_time_at_broker_kill = _last_simulation_time(bridge_log)

        bridge_deadline = live_started_at + args.live_seconds + 120
        while processes["bridge"].poll() is None and time.monotonic() < bridge_deadline:
            _record_process_health(process_health, processes)
            time.sleep(1)
        if processes["bridge"].poll() is None:
            raise TimeoutError("SUMO bridge did not finish its configured live duration")
        if processes["bridge"].returncode != 0:
            raise RuntimeError("SUMO bridge returned a failure; inspect bridge.log")
        simulation_time_reached = _last_simulation_time(output / "bridge.log")
        if (
            simulation_time_reached is None
            or simulation_time_reached < args.live_seconds
        ):
            raise RuntimeError(
                "SUMO bridge exited before reaching its configured simulation end: "
                f"expected={args.live_seconds}, actual={simulation_time_reached}"
            )

        reconciliation_deadline = time.monotonic() + 10
        while time.monotonic() < reconciliation_deadline:
            _record_process_health(process_health, processes)
            reconciliation = _reconcile_commands(
                database,
                published_after=healthy_started_text,
                status_after=healthy_started_text,
            )
            if not reconciliation["missing"] and not reconciliation["status_missing"]:
                break
            time.sleep(0.25)
        if reconciliation["missing"] or reconciliation["status_missing"]:
            raise RuntimeError(
                "terminal command lifecycle records are missing after broker loss: "
                f"{reconciliation}"
            )
        if reconciliation["status_without_command_id"]:
            raise RuntimeError(
                "terminal statuses were persisted without command IDs: "
                f"{reconciliation['status_without_command_id']}"
            )
        boundary_reconciliation = _reconcile_commands(
            database,
            published_after=healthy_started_text,
            published_before=broker_killed_text,
            status_after=healthy_started_text,
            status_before=broker_killed_text,
            acknowledgement_before=broker_killed_text,
        )
        healthy_failures = _healthy_interval_failures(
            boundary_reconciliation["terminal_statuses"]
        )
        if healthy_failures:
            raise RuntimeError(
                "command lifecycle failed during healthy broker operation: "
                f"{healthy_failures}"
            )
        boundary_inflight_by_id = {
            item["command_id"]: item
            for item in (
                boundary_reconciliation["missing"]
                + boundary_reconciliation["status_missing"]
            )
        }
        boundary_inflight = list(boundary_inflight_by_id.values())
        overdue_boundary = [
            item
            for item in boundary_inflight
            if datetime.fromisoformat(item["published_at"])
            < broker_killed_at - timedelta(seconds=STATUS_PERSISTENCE_GRACE_S)
        ]
        if overdue_boundary:
            raise RuntimeError(
                "commands older than the allowed shutdown-boundary drain remain "
                f"unreconciled: {overdue_boundary}"
            )
        boundary_statuses = {
            command_id: boundary_reconciliation["terminal_status_by_id"].get(
                command_id
            )
            for command_id in (
                item["command_id"] for item in boundary_inflight
            )
        }
        post_shutdown_events = [
            event
            for event in reconciliation["status_events"]
            if datetime.fromisoformat(event["timestamp"]) >= broker_killed_at
        ]
        post_shutdown_status_counts: dict[str, int] = {}
        for event in post_shutdown_events:
            status = event["status"]
            post_shutdown_status_counts[status] = (
                post_shutdown_status_counts.get(status, 0) + 1
            )

        bridge_log = (output / "bridge.log").read_text(
            encoding="utf-8",
            errors="replace",
        )
        fallback_events = {
            line.rsplit("signal ", 1)[1].split(" returned", 1)[0]: (
                datetime.fromisoformat(line.split("fallback_utc=", 1)[1])
                if "fallback_utc=" in line
                else None
            )
            for line in bridge_log.splitlines()
            if "returned to fixed-time program" in line and "signal " in line
        }
        missing_fallback = sorted(expected_signals - set(fallback_events))
        if missing_fallback:
            raise RuntimeError(
                f"fixed-time fallback missing for signals: {missing_fallback}"
            )
        early_fallback = sorted(
            signal_id
            for signal_id in expected_signals
            if fallback_events[signal_id] is None
            or fallback_events[signal_id] < broker_killed_at
        )
        if early_fallback:
            raise RuntimeError(
                "fallback did not occur after broker shutdown for signals: "
                f"{early_fallback}"
            )

        print(json.dumps({
            "live_seconds": args.live_seconds,
            "broker_killed_after_seconds": args.broker_kill_after,
            "broker_kill_target_simulation_seconds": args.broker_kill_after,
            "simulation_time_at_broker_kill": simulation_time_at_broker_kill,
            "signals": sorted(expected_signals),
            "applied_acknowledged_signals": sorted(acknowledged),
            "healthy_command_reconciliation": _reconciliation_summary(
                boundary_reconciliation
            ),
            "healthy_interval_started_at": healthy_started_text,
            "healthy_interval_ended_at": broker_killed_at.isoformat(),
            "shutdown_boundary_inflight_commands": boundary_inflight,
            "shutdown_boundary_terminal_statuses": boundary_statuses,
            "post_shutdown_status_counts": post_shutdown_status_counts,
            "fallback_signals": sorted(fallback_events),
            "broker_killed_at": broker_killed_at.isoformat(),
            "broker_exit_code": broker_exit_code,
            "fallback_events": {
                signal_id: timestamp.isoformat() if timestamp else None
                for signal_id, timestamp in fallback_events.items()
            },
            "database": str(database),
            "logs": {name: str(output / f"{name}.log") for name in logs},
            "bridge_exit_code": processes["bridge"].returncode,
            "simulation_time_reached": simulation_time_reached,
        }, indent=2))
    finally:
        if broker_identity is None and processes["broker"] is not None:
            broker_identity = _process_identity(processes["broker"])
        for name in ("bridge", "dashboard", "backend", "broker"):
            _terminate(processes[name])
        _record_process_health(process_health, processes)
        process_health.close()
        for stream in logs.values():
            stream.close()
        _sanitize_logs(output, env)
        (output / "diagnostics.json").write_text(
            json.dumps(
                {
                    "password_access": password_access,
                    "broker_launch_uid": password_access["process_uid"],
                    "broker_process_identity": broker_identity,
                    "broker_launched_as_non_root": (
                        broker_identity.get("effective_uid")
                        if broker_identity is not None
                        else password_access["process_uid"]
                    ) not in (None, 0),
                    "privilege_drop_expected": (
                        broker_identity.get("effective_uid")
                        if broker_identity is not None
                        else password_access["process_uid"]
                    ) == 0,
                    "process_exit_codes": {
                        name: (
                            broker_exit_code
                            if name == "broker" and broker_exit_code is not None
                            else process.returncode if process is not None else None
                        )
                        for name, process in processes.items()
                    },
                },
                indent=2,
                sort_keys=True,
            )
            + "\n",
            encoding="utf-8",
        )


if __name__ == "__main__":
    main()
