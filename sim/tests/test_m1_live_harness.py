import json
import sqlite3
import subprocess
import time
from pathlib import Path

import pytest

from scripts.run_m1_live import (
    _acknowledged_signals,
    _broker_config_access_diagnostics,
    _broker_effective_uid,
    _ensure_demo_routes,
    _healthy_interval_failures,
    _kill_compose_broker,
    _last_simulation_time,
    _reconcile_commands,
    _restore_compose_broker,
    _sanitize_text,
    _sqlite_persistence_metrics,
    _wait_for_bridge_ready,
    _write_broker_config,
)


def test_live_harness_generates_configured_routes_when_checkout_has_none(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    config = json.loads(
        (Path(__file__).resolve().parents[1] / "demo_mvp.json").read_text(
            encoding="utf-8"
        )
    )
    monkeypatch.setattr("scripts.run_m1_live.ROOT", tmp_path)
    config_path = tmp_path / "sim" / "demo_mvp.json"
    config_path.parent.mkdir(parents=True)
    config_path.write_text(json.dumps(config), encoding="utf-8")
    route_path = tmp_path / config["routes_file"]
    calls: list[list[str]] = []

    def fake_run(command: list[str], **_kwargs: object) -> subprocess.CompletedProcess:
        calls.append(command)
        route_path.parent.mkdir(parents=True, exist_ok=True)
        route_path.write_text("<routes/>", encoding="utf-8")
        return subprocess.CompletedProcess(command, 0, "generated", "")

    monkeypatch.setattr("scripts.run_m1_live.subprocess.run", fake_run)

    generated = _ensure_demo_routes(102, {"SUMO_HOME": "fake-sumo"})

    assert generated == route_path
    assert generated.is_file()
    assert calls[0][-2:] == ["--seed", "102"]
    assert Path(calls[0][1]).name == "generate_demo_routes.py"
    assert "generated" in capsys.readouterr().out
    original = route_path
    route_path = tmp_path / "isolated" / original.name
    assert _ensure_demo_routes(102, {}, route_path.parent) == route_path
    assert calls[-1][-4:] == ["--output-dir", str(route_path.parent), "--seed", "102"]
    assert original.read_bytes() == route_path.read_bytes()


def test_compose_broker_restoration_waits_for_healthy_services(monkeypatch) -> None:
    calls = []

    def run(command, **kwargs):
        calls.append(("docker", command, kwargs["timeout"]))
        return subprocess.CompletedProcess(command, 0, "", "")

    monkeypatch.setattr("scripts.run_m1_live.subprocess.run", run)
    monkeypatch.setattr(
        "scripts.run_m1_live._wait_for_compose_services",
        lambda deadline: calls.append(("compose_health", deadline)),
    )
    monkeypatch.setattr(
        "scripts.run_m1_live._wait_for_backend",
        lambda deadline: calls.append(("backend_health", deadline)),
    )

    _restore_compose_broker()

    assert calls[0] == ("docker", ["docker", "compose", "up", "-d", "mosquitto"], 30)
    assert [call[0] for call in calls[1:]] == [
        "compose_health",
        "backend_health",
    ]


def test_compose_broker_restoration_surfaces_start_failure(monkeypatch) -> None:
    monkeypatch.setattr(
        "scripts.run_m1_live.subprocess.run",
        lambda command, **_kwargs: subprocess.CompletedProcess(
            command, 1, "", "docker compose failed"
        ),
    )

    with pytest.raises(RuntimeError, match="Unable to restore Compose Mosquitto"):
        _restore_compose_broker()


def test_broker_config_diagnostics_capture_file_and_parent_access(
    tmp_path: Path,
    monkeypatch,
) -> None:
    config = tmp_path / "mosquitto.conf"
    config.write_text("allow_anonymous false\n", encoding="utf-8")
    monkeypatch.setattr("scripts.run_m1_live.os.access", lambda _path, _mode: True)

    result = _broker_config_access_diagnostics(config)

    assert result["path"] == str(config)
    assert result["readable_by_launcher"] is True
    assert result["is_file"] is True
    assert "mode" in result
    assert "owner_uid" in result
    assert "owner_gid" in result
    parent_access = result["parent_path_access"][0]
    assert parent_access["path"] == str(tmp_path)
    assert parent_access["searchable"] is True
    assert "mode" in parent_access
    assert "owner_uid" in parent_access
    assert "owner_gid" in parent_access


def test_broker_effective_uid_uses_launch_uid_when_process_has_exited() -> None:
    assert _broker_effective_uid({"pid": 4699}, 1001) == 1001
    assert _broker_effective_uid({"effective_uid": 0}, 1001) == 0
    assert _broker_effective_uid(None, None) is None


def test_broker_config_can_be_staged_outside_evidence_directory(
    tmp_path: Path,
) -> None:
    evidence_directory = tmp_path / "evidence"
    system_config_directory = tmp_path / "etc" / "mosquitto" / "conf.d"
    evidence_directory.mkdir()
    system_config_directory.mkdir(parents=True)
    evidence_file = evidence_directory / "mosquitto.conf"
    config_file = system_config_directory / "vyro-live.conf"
    password_file = tmp_path / "etc" / "mosquitto" / "passwords"

    _write_broker_config(evidence_file, config_file, password_file, 1884)

    config = config_file.read_text(encoding="utf-8")
    assert config == evidence_file.read_text(encoding="utf-8")
    assert "allow_anonymous false\n" in config
    assert f"password_file {password_file.as_posix()}\n" in config
    assert "listener 1884 127.0.0.1\n" in config


def test_last_simulation_time_reads_latest_bridge_tick(tmp_path: Path) -> None:
    bridge_log = tmp_path / "bridge.log"
    bridge_log.write_text(
        "INFO bridge_tick sim_time=239.000\nINFO bridge_tick sim_time=240.000\n",
        encoding="utf-8",
    )

    assert _last_simulation_time(bridge_log) == 240.0


def test_bridge_readiness_waits_for_connected_simulation_tick(tmp_path: Path) -> None:
    bridge_log = tmp_path / "bridge.log"

    class Process:
        checks = 0

        def poll(self) -> int | None:
            self.checks += 1
            if self.checks == 2:
                bridge_log.write_text(
                    "INFO bridge_tick sim_time=1.000 mqtt_connected=True\n",
                    encoding="utf-8",
                )
            return None

    process = Process()
    _wait_for_bridge_ready(process, bridge_log, time.monotonic() + 1)

    assert process.checks == 2


def test_bridge_readiness_fails_if_process_exits_before_connecting(
    tmp_path: Path,
) -> None:
    class Process:
        def poll(self) -> int | None:
            return 1

    with pytest.raises(RuntimeError, match="exited before MQTT readiness"):
        _wait_for_bridge_ready(
            Process(),
            tmp_path / "bridge.log",
            time.monotonic() + 1,
        )


def test_diagnostics_redact_local_mqtt_credentials() -> None:
    env = {"MQTT_USERNAME": "vyro_ci", "MQTT_PASSWORD": "sample-secret"}

    sanitized = _sanitize_text(
        "auth failed for vyro_ci; MQTT_PASSWORD=sample-secret",
        env,
    )

    assert "vyro_ci" not in sanitized
    assert "sample-secret" not in sanitized
    assert sanitized.count("[REDACTED]") == 2


def test_missing_database_is_waitable_during_startup(tmp_path: Path) -> None:
    assert _acknowledged_signals(tmp_path / "not-yet-created.db") == set()


def test_acknowledged_signals_can_be_scoped_to_current_run(tmp_path: Path) -> None:
    database = tmp_path / "live.db"
    with sqlite3.connect(database) as connection:
        connection.execute(
            "CREATE TABLE received_acknowledgments "
            "(signal_id TEXT, applied INTEGER, received_at TEXT)"
        )
        connection.executemany(
            "INSERT INTO received_acknowledgments VALUES (?, ?, ?)",
            [
                ("old-signal", 1, "2026-12-01T09:59:59+00:00"),
                ("current-signal", 1, "2026-12-01T10:00:01+00:00"),
            ],
        )

    assert _acknowledged_signals(
        database,
        received_after="2026-12-01T10:00:00+00:00",
    ) == {"current-signal"}


def test_reconciliation_classifies_command_lifecycle_by_command_id(
    tmp_path: Path,
) -> None:
    database = tmp_path / "live.db"
    with sqlite3.connect(database) as connection:
        connection.executescript(
            """
            CREATE TABLE published_commands (
                command_id TEXT, signal_id TEXT, published_at TEXT
            );
            CREATE TABLE received_acknowledgments (
                command_id TEXT, applied INTEGER, received_at TEXT, reason TEXT
            );
            CREATE TABLE acknowledgement_statuses (
                command_id TEXT, status TEXT, timestamp TEXT
            );
            """
        )
        connection.executemany(
            "INSERT INTO published_commands VALUES (?, ?, ?)",
            [
                ("applied-1", "signal-1", "2026-12-01T10:00:00+00:00"),
                ("rejected-1", "signal-2", "2026-12-01T10:00:01+00:00"),
                ("timeout-1", "signal-3", "2026-12-01T10:00:02+00:00"),
                ("pending-1", "signal-4", "2026-12-01T10:00:03+00:00"),
            ],
        )
        connection.executemany(
            "INSERT INTO received_acknowledgments VALUES (?, ?, ?, ?)",
            [
                ("applied-1", 1, "2026-12-01T10:00:01+00:00", "phase applied"),
                ("rejected-1", 0, "2026-12-01T10:00:02+00:00", "unsafe phase"),
            ],
        )
        connection.executemany(
            "INSERT INTO acknowledgement_statuses VALUES (?, ?, ?)",
            [
                ("applied-1", "applied", "2026-12-01T10:00:01+00:00"),
                ("rejected-1", "rejected", "2026-12-01T10:00:02+00:00"),
                ("timeout-1", "timeout", "2026-12-01T10:00:08+00:00"),
                ("timeout-1", "delayed_applied", "2026-12-01T10:00:09+00:00"),
                ("unpublished-1", "publish_failed", "2026-12-01T10:00:10+00:00"),
            ],
        )

    result = _reconcile_commands(database)

    assert result["published"] == 4
    assert result["missing"] == [
        {
            "command_id": "pending-1",
            "signal_id": "signal-4",
            "published_at": "2026-12-01T10:00:03+00:00",
        }
    ]
    assert result["terminal_statuses"] == {
        "applied": 1,
        "rejected": 1,
        "delayed": 1,
        "publish_failed": 1,
        "timed_out": 1,
        "duplicate": 0,
    }
    assert result["status_ids_without_published_command"] == {
        "unpublished-1": "publish_failed"
    }
    assert result["acknowledgement_by_id"]["rejected-1"] == {
        "applied": False,
        "received_at": "2026-12-01T10:00:02+00:00",
        "reason": "unsafe phase",
    }
    assert result["safety_rejection_reasons"] == {"unsafe phase": 1}


def test_safety_rejections_are_reconciled_without_masking_delivery_failures() -> None:
    assert _healthy_interval_failures({
        "applied": 12,
        "rejected": 3,
        "delayed": 0,
        "publish_failed": 0,
        "timed_out": 0,
        "duplicate": 0,
    }) == {}

    assert _healthy_interval_failures({
        "applied": 12,
        "rejected": 3,
        "delayed": 0,
        "publish_failed": 1,
        "timed_out": 2,
        "duplicate": 0,
    }) == {"publish_failed": 1, "timed_out": 2}


def test_reconciliation_can_scope_to_healthy_interval(tmp_path: Path) -> None:
    database = tmp_path / "live.db"
    with sqlite3.connect(database) as connection:
        connection.executescript(
            """
            CREATE TABLE published_commands (
                command_id TEXT, signal_id TEXT, published_at TEXT
            );
            CREATE TABLE received_acknowledgments (
                command_id TEXT, applied INTEGER, received_at TEXT, reason TEXT
            );
            CREATE TABLE acknowledgement_statuses (
                command_id TEXT, status TEXT, timestamp TEXT
            );
            """
        )
        connection.executemany(
            "INSERT INTO published_commands VALUES (?, ?, ?)",
            [
                ("old", "signal-1", "2026-12-01T09:59:59+00:00"),
                ("new", "signal-1", "2026-12-01T10:00:01+00:00"),
            ],
        )
        connection.execute(
            "INSERT INTO received_acknowledgments VALUES (?, ?, ?, ?)",
            ("new", 1, "2026-12-01T10:00:02+00:00", "phase applied"),
        )

    result = _reconcile_commands(
        database,
        published_after="2026-12-01T10:00:00+00:00",
    )

    assert result["published"] == 1
    assert result["missing"] == []


def test_reconciliation_scopes_statuses_to_broker_shutdown_boundary(
    tmp_path: Path,
) -> None:
    database = tmp_path / "live.db"
    with sqlite3.connect(database) as connection:
        connection.executescript(
            """
            CREATE TABLE published_commands (
                command_id TEXT, signal_id TEXT, published_at TEXT
            );
            CREATE TABLE received_acknowledgments (
                command_id TEXT, applied INTEGER, received_at TEXT, reason TEXT
            );
            CREATE TABLE acknowledgement_statuses (
                command_id TEXT, status TEXT, timestamp TEXT
            );
            """
        )
        connection.executemany(
            "INSERT INTO published_commands VALUES (?, ?, ?)",
            [
                ("healthy", "signal-1", "2026-12-01T10:00:01+00:00"),
                ("late-ack", "signal-1", "2026-12-01T10:00:03+00:00"),
                ("after-shutdown", "signal-1", "2026-12-01T10:00:11+00:00"),
            ],
        )
        connection.executemany(
            "INSERT INTO received_acknowledgments VALUES (?, ?, ?, ?)",
            [
                ("healthy", 1, "2026-12-01T10:00:02+00:00", "phase applied"),
                ("late-ack", 1, "2026-12-01T10:00:11+00:00", "phase applied"),
            ],
        )
        connection.executemany(
            "INSERT INTO acknowledgement_statuses VALUES (?, ?, ?)",
            [
                ("healthy", "applied", "2026-12-01T10:00:02+00:00"),
                ("after-shutdown", "publish_failed", "2026-12-01T10:00:12+00:00"),
            ],
        )

    result = _reconcile_commands(
        database,
        published_after="2026-12-01T10:00:00+00:00",
        published_before="2026-12-01T10:00:10+00:00",
        status_after="2026-12-01T10:00:00+00:00",
        status_before="2026-12-01T10:00:10+00:00",
        acknowledgement_before="2026-12-01T10:00:10+00:00",
    )

    assert result["published"] == 2
    assert result["acknowledged"] == 1
    assert [item["command_id"] for item in result["missing"]] == ["late-ack"]
    assert result["terminal_statuses"]["applied"] == 1
    assert result["terminal_statuses"]["publish_failed"] == 0
    assert result["terminal_status_by_id"] == {"healthy": "applied"}


def test_sqlite_metrics_summarize_queue_and_write_timings(tmp_path: Path) -> None:
    backend_log = tmp_path / "backend.log"
    backend_log.write_text(
        "INFO sqlite_persistence topic=vyro/v1/controller/ack queue_depth=2 "
        "queued_at_submit=7 queue_wait_ms=12.500 write_ms=3.250\n"
        "INFO sqlite_persistence topic=vyro/v1/controller/command queue_depth=0 "
        "queued_at_submit=4 queue_wait_ms=4.500 write_ms=8.000\n",
        encoding="utf-8",
    )

    assert _sqlite_persistence_metrics(backend_log) == {
        "samples": 2,
        "max_queue_depth": 2,
        "max_queued_at_submit": 7,
        "max_queue_wait_ms": 12.5,
        "average_queue_wait_ms": 8.5,
        "max_write_ms": 8.0,
    }


def test_compose_broker_failure_uses_immediate_kill(monkeypatch) -> None:
    commands: list[list[str]] = []

    def fake_run(command: list[str], **_kwargs: object) -> subprocess.CompletedProcess[str]:
        commands.append(command)
        if command[1] == "inspect":
            return subprocess.CompletedProcess(command, 0, stdout="137\n", stderr="")
        return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    monkeypatch.setattr("scripts.run_m1_live.subprocess.run", fake_run)

    assert _kill_compose_broker() == 137
    assert commands[0] == [
        "docker",
        "compose",
        "kill",
        "--signal",
        "SIGKILL",
        "mosquitto",
    ]
