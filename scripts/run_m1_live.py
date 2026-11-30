"""Run a real five-minute SUMO/MQTT/backend control integration with fallback."""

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
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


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
    try:
        with sqlite3.connect(database, timeout=1) as connection:
            rows = connection.execute(
                """
                SELECT DISTINCT signal_id FROM received_acknowledgments
                WHERE applied = 1
                """
            ).fetchall()
    except sqlite3.Error:
        return set()
    return {str(row[0]) for row in rows}


def _reconcile_healthy_commands(database: Path) -> dict[str, object]:
    if not database.is_file():
        return {"published": 0, "acknowledged": 0, "missing": [], "publish_failures": 0}
    with sqlite3.connect(database, timeout=1) as connection:
        published = connection.execute(
            "SELECT command_id, signal_id FROM published_commands"
        ).fetchall()
        acknowledgements = connection.execute(
            "SELECT DISTINCT command_id FROM received_acknowledgments"
        ).fetchall()
        publish_failures = connection.execute(
            "SELECT COUNT(*) FROM acknowledgement_statuses "
            "WHERE status = 'publish_failed'"
        ).fetchone()[0]
    acknowledged_ids = {str(row[0]) for row in acknowledgements}
    missing = [
        {"command_id": str(command_id), "signal_id": str(signal_id)}
        for command_id, signal_id in published
        if str(command_id) not in acknowledged_ids
    ]
    return {
        "published": len(published),
        "acknowledged": len(acknowledged_ids),
        "missing": missing,
        "publish_failures": int(publish_failures),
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
    output = ROOT / "sim" / "output" / f"m1-live-{args.live_seconds}s"
    output.mkdir(parents=True, exist_ok=True)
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
    database.unlink(missing_ok=True)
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

        reconciliation = _reconcile_healthy_commands(database)
        if reconciliation["publish_failures"]:
            raise RuntimeError(
                f"unexpected publication failures during healthy operation: "
                f"{reconciliation['publish_failures']}"
            )
        if reconciliation["missing"]:
            raise RuntimeError(
                f"command lifecycle did not reconcile during healthy operation: "
                f"{reconciliation['missing']}"
            )

        kill_at = live_started_at + args.broker_kill_after
        while time.monotonic() < kill_at:
            if processes["bridge"].poll() is not None:
                raise RuntimeError("SUMO bridge exited before broker-kill fallback")
            time.sleep(min(1, kill_at - time.monotonic()))
        _terminate(processes["broker"])
        processes["broker"] = None

        bridge_deadline = live_started_at + args.live_seconds + 120
        while processes["bridge"].poll() is None and time.monotonic() < bridge_deadline:
            time.sleep(1)
        if processes["bridge"].poll() is None:
            raise TimeoutError("SUMO bridge did not finish its configured live duration")
        if processes["bridge"].returncode != 0:
            raise RuntimeError("SUMO bridge returned a failure; inspect bridge.log")

        bridge_log = (output / "bridge.log").read_text(
            encoding="utf-8",
            errors="replace",
        )
        fallback_signals = {
            line.rsplit("signal ", 1)[1].split(" returned", 1)[0]
            for line in bridge_log.splitlines()
            if "returned to fixed-time program" in line and "signal " in line
        }
        missing_fallback = sorted(expected_signals - fallback_signals)
        if missing_fallback:
            raise RuntimeError(f"fixed-time fallback missing for signals: {missing_fallback}")

        print(json.dumps({
            "live_seconds": args.live_seconds,
            "broker_killed_after_seconds": args.broker_kill_after,
            "signals": sorted(expected_signals),
            "applied_acknowledged_signals": sorted(acknowledged),
            "healthy_command_reconciliation": reconciliation,
            "fallback_signals": sorted(fallback_signals),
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
