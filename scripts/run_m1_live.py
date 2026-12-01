"""Run a wall-clock SUMO/MQTT/backend control integration with fallback."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import UTC, datetime, timedelta
from pathlib import Path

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
    parser.add_argument("--broker-kill-after", type=int, default=240)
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
    broker_config = output / "mosquitto.conf"
    broker_config.write_text(
        f"listener {args.broker_port} 127.0.0.1\n"
        "allow_anonymous false\n"
        f"password_file {password_file.as_posix()}\n"
        "persistence false\n",
        encoding="utf-8",
    )
    database = Path(env["VYRO_SQLITE_DB_PATH"])
    healthy_started_text = ""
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
    live_started_at: float | None = None
    try:
        processes["broker"] = subprocess.Popen(
            [broker, "-c", str(broker_config)],
            cwd=ROOT,
            env=env,
            stdout=logs["broker"],
            stderr=subprocess.STDOUT,
        )
        time.sleep(1)
        if processes["broker"].poll() is not None:
            raise RuntimeError(f"local Mosquitto exited: {output / 'broker.log'}")

        processes["backend"] = subprocess.Popen(
            [sys.executable, "-u", "-m", "uvicorn", "vyro_backend.app:app",
             "--host", "127.0.0.1", "--port", "8000"],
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
            acknowledged = _acknowledged_signals(database)
            if expected_signals <= acknowledged:
                break
            if processes["bridge"].poll() is not None:
                raise RuntimeError("SUMO bridge exited before all signal acknowledgements")
            time.sleep(1)
        else:
            missing = sorted(expected_signals - _acknowledged_signals(database))
            raise RuntimeError(f"no applied acknowledgement for signals: {missing}")

        kill_at = live_started_at + args.broker_kill_after
        while time.monotonic() < kill_at:
            if processes["bridge"].poll() is not None:
                raise RuntimeError("SUMO bridge exited before broker-kill fallback")
            reconciliation = _reconcile_commands(
                database,
                published_after=healthy_started_text,
                status_after=healthy_started_text,
            )
            statuses = reconciliation["terminal_statuses"]
            if (
                statuses["publish_failed"]
                or statuses["timed_out"]
                or statuses["rejected"]
            ):
                raise RuntimeError(
                    "unexpected command terminal status during healthy operation: "
                    f"{statuses}"
                )
            expired_before = datetime.now(UTC) - timedelta(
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
                raise RuntimeError(
                    "command lifecycle did not reconcile during healthy operation: "
                    f"{overdue}"
                )
            time.sleep(min(1, kill_at - time.monotonic()))
        _terminate(processes["broker"])
        processes["broker"] = None
        broker_killed_at = datetime.now(UTC)
        broker_killed_text = broker_killed_at.isoformat()

        bridge_deadline = live_started_at + args.live_seconds + 120
        while processes["bridge"].poll() is None and time.monotonic() < bridge_deadline:
            time.sleep(1)
        if processes["bridge"].poll() is None:
            raise TimeoutError("SUMO bridge did not finish its configured live duration")
        if processes["bridge"].returncode != 0:
            raise RuntimeError("SUMO bridge returned a failure; inspect bridge.log")

        reconciliation_deadline = time.monotonic() + 10
        while time.monotonic() < reconciliation_deadline:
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
        healthy_failures = {
            status: boundary_reconciliation["terminal_statuses"][status]
            for status in ("rejected", "publish_failed", "timed_out")
            if boundary_reconciliation["terminal_statuses"][status]
        }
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
            "fallback_events": {
                signal_id: timestamp.isoformat() if timestamp else None
                for signal_id, timestamp in fallback_events.items()
            },
            "database": str(database),
            "logs": {name: str(output / f"{name}.log") for name in logs},
            "bridge_exit_code": processes["bridge"].returncode,
        }, indent=2))
    finally:
        for name in ("bridge", "dashboard", "backend", "broker"):
            _terminate(processes[name])
        for stream in logs.values():
            stream.close()


if __name__ == "__main__":
    main()
