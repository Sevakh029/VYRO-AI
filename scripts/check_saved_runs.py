"""Recompute normal-scenario acceptance from saved candidate folders without Docker."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import statistics
from collections import Counter
from datetime import datetime
from pathlib import Path

from scripts.verify_candidate import PORTS
from sim.route_checks import check_routes
from sim.verify_demo import compare
from sim.verify_mvp import INPUTS, ROOT, verify


def read(file: Path):
    return json.loads(file.read_text(encoding="utf-8-sig"))


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


LOSS_FIELDS = {
    "backend_to_sqlite",
    "broker_drop_counter_delta",
    "broker_to_backend",
    "broker_to_backend_unaccounted_after_drop_counter",
    "broker_to_observer",
    "publisher_to_broker",
}


def check_load(x: dict, samples: list[dict], *, expect_success: bool = True) -> dict:
    name = x["run_id"]
    submitted = x["publisher_submit_attempts"]
    scheduled = x["publisher_scheduled_messages"]
    skipped = x["publisher_skipped_messages"]
    require(
        all(type(v) is int for v in (scheduled, submitted, skipped))
        and scheduled == 93000
        and scheduled == submitted + skipped
        and skipped >= 0
        and x["requested_rate_msg_s"] == 1550
        and x["publisher_window_duration_s"] == 60,
        f"{name}: incorrect schedule",
    )
    if "publisher_skipped_by_reason" in x:
        reasons = x["publisher_skipped_by_reason"]
        require(
            isinstance(reasons, dict)
            and set(reasons) == {"expired_batch", "window_ended", "inflight_limit"}
            and all(type(v) is int for v in reasons.values())
            and (not reasons["inflight_limit"] or x["publisher_max_inflight_during_window"]
                 == x["publisher_max_inflight_limit"])
            and sum(reasons.values()) == skipped
            and min(reasons.values()) >= 0,
            f"{name}: incorrect skipped-slot accounting",
        )
    for field in (
        "publisher_requested_messages",
        "publisher_queued_messages",
        "publisher_puback_messages",
        "broker_delivered_run_messages",
        "backend_received_messages_delta",
        "backend_accepted_messages_delta",
        "sqlite_persisted_run_messages",
        "sqlite_accepted_run_messages",
    ):
        require(x[field] == submitted, f"{name}: mismatch in {field}")
    for field in (
        "publisher_failure_count",
        "publisher_missing_puback_count",
        "publisher_submission_failure_count",
        "backend_rejected_messages_delta",
        "sqlite_rejected_run_messages",
        "broker_publish_messages_dropped_delta",
        "backend_queue_depth_after_drain",
    ):
        require(x[field] == 0, f"{name}: {field}")
    require(
        LOSS_FIELDS.issubset(x["loss"])
        and all(value == 0 for value in x["loss"].values())
        and x["backend_rejected_during_measurement"] == 0
        and x["backend_received_during_measurement"] == x["backend_accepted_during_measurement"]
        and x["sqlite_write_metrics"]["queue_depth"] == 0
        and not x["monitoring_errors"]
        and x["backend_drain_completed"]
        and x["no_unexpected_service_restarts"]
        and not x["persistence_drain_error"]
        and x["sqlite_write_metrics"]["write_failures"] == 0,
        f"{name}: loss, drain, monitoring or persistence error",
    )
    require(len(samples) == x["raw_sample_count"] > 0, f"{name}: missing resource samples")
    elapsed = 0
    accepted = 0
    for obs in samples:
        count = obs["ingestion"]["accepted"]
        require(
            elapsed < obs["elapsed_s"] <= x["measurement_duration_s"]
            and accepted <= count
            and obs["ingestion"]["rejected"] == 0
            and obs["persistence"]["write_failures"] == 0
            and obs["broker_system"]["$SYS/broker/publish/messages/dropped"] == 0,
            f"{name}: invalid raw sample",
        )
        elapsed, accepted = obs["elapsed_s"], count
    recovery = x["post_load_recovery"]
    counts = recovery["database_counts"]
    require(
        recovery["accepted_persisted"]
        and counts["rejected"] == 0
        and counts["accepted"] == counts["persisted"] == recovery["messages_sent"] == 10,
        f"{name}: failed recovery",
    )
    n = x["backend_accepted_during_measurement"]
    seconds = x.get("measurement_duration_precise_s", x["measurement_duration_s"])
    rate = x["backend_accepted_rate_during_measurement_msg_s"]
    # Older reports round both elapsed seconds and rate to three decimals.
    tolerance = 0 if "measurement_duration_precise_s" in x else 0.0005
    require(
        type(n) is int and 0 < n <= submitted
        and seconds >= 60
        and n / (seconds + tolerance) - 0.0005 <= rate <= n / (seconds - tolerance) + 0.0005,
        f"{name}: rate inconsistent with counts and elapsed time",
    )
    require(
        abs(seconds - x["measurement_duration_s"]) <= 0.000501,
        f"{name}: inconsistent measurement duration",
    )
    passed = n / (seconds + tolerance) >= 1500
    require(
        x["backend_accepted_rate_target_msg_s"] == 1500
        and passed == expect_success
        and x["backend_acceptance_passed"] == passed
        and x["backend_accepted_rate_target_met"] == passed,
        f"{name}: throughput gate",
    )
    return dict(
        run=name,
        passed=passed,
        accepted_per_s=rate,
        window_accepted=n,
        submitted=submitted,
        persisted=x["sqlite_persisted_run_messages"],
        skipped=skipped,
        peak_inflight=x["publisher_max_inflight_during_window"],
        inflight_limit=x["publisher_max_inflight_limit"],
        raw_samples=len(samples),
        rejected=0,
        broker_drops=0,
        write_failures=0,
        recovery=10,
    )


def diagnose_window(x: dict, samples: list[dict]) -> dict:
    """Explain a fully reconciled window, even when the rate gate failed."""
    result = check_load(x, samples, expect_success=x["backend_acceptance_passed"])
    seconds = x.get("measurement_duration_precise_s", x["measurement_duration_s"])
    ceiling = result["submitted"] / seconds
    return {
        **result,
        "skip_reasons": x.get("publisher_skipped_by_reason"),
        "submission_ceiling_per_s": round(ceiling, 3),
        "accepted_after_window": result["submitted"] - result["window_accepted"],
        "limiting_stage": (
            "target_met" if result["passed"] else
            "insufficient_submissions" if ceiling < 1500 else
            "accepted_too_late"
        ),
    }


def bridge(log: Path, seconds: int, signals: set[str]) -> dict[str, str]:
    lines = log.read_text(encoding="utf-8")
    ticks = re.findall(r"bridge_tick .*?sim_time=([\d.]+).*?mqtt_publish_failures=(\d+)", lines)
    require([float(t) for t, _ in ticks] == list(range(1, seconds + 1)), "Bridge tick gap")
    require(not any(int(n) for _, n in ticks), "MQTT publish failure")
    cmds = re.findall(r"bridge_command command_id=(\S+) signal_id=(\S+) applied=(\S+)", lines)
    applied = {key: signal for key, signal, ok in cmds if ok == "True"}
    require(
        len(cmds) == len(applied) and set(applied.values()) == signals,
        "Missing signal, rejected or duplicate command",
    )
    return applied


def check_fallback(folder: Path, signals: set[str]) -> dict:
    x = read(folder / "summary.json")
    diag = read(folder / "diagnostics.json")
    require(
        x["docker_services"]
        and x["live_seconds"] == x["simulation_time_reached"] == 300
        and x["simulation_time_at_stop_request"] == 240
        and x["seed"] == 102
        and x["bridge_exit_code"] == 0
        and x["broker_exit_code"] == 137
        and diag["broker_restoration"]
        == x["broker_restoration"]
        == {"attempted": True, "status": "healthy"},
        "Outage or restoration mismatch",
    )
    log = folder / "bridge.log"
    events = re.findall(
        r"No valid command for 5s; signal (\S+) returned to fixed-time program "
        r"fallback_utc=(\S+)",
        log.read_text(),
    )
    require(
        len(events) == 9
        and dict(events) == x["fallback_events"]
        and set(dict(events)) == set(x["fallback_signals"]) == signals,
        "Fallback signals",
    )
    applied = bridge(log, 300, signals)
    accounting = x["all_command_reconciliation"]
    terminal = accounting["terminal_status_by_id"]
    ack = accounting["acknowledgement_by_id"]
    boundary = {entry["command_id"] for entry in x["shutdown_boundary_inflight_commands"]}
    require(
        set(terminal) == set(applied)
        and len(applied) == accounting["published"]
        and len(ack) == accounting["acknowledged"]
        and set(ack) == set(applied) - boundary
        and all(a["applied"] and terminal[k] == "applied" for k, a in ack.items())
        and boundary == set(accounting["unacknowledged_published_command_ids"])
        and all(terminal[k] == "timeout" for k in boundary),
        "Command reconciliation",
    )
    stop = datetime.fromisoformat(x["broker_stop_requested_at"])
    killed = datetime.fromisoformat(x["broker_killed_at"])
    times = [datetime.fromisoformat(t) for _, t in events]
    require(all(stop <= killed < t for t in times), "Invalid fallback timing")
    return dict(
        sim_stop=240,
        sim_end=300,
        signals=sorted(signals),
        published=len(applied),
        bridge_applied=len(applied),
        acknowledged=len(ack),
        boundary_timeouts=len(boundary),
        from_request_s=[(t - stop).total_seconds() for t in times],
        from_kill_record_s=[(t - killed).total_seconds() for t in times],
        restored=diag["broker_restoration"]["status"],
    )


def check_demo(folder: Path, signals: set[str], ref_routes: Path, revision: str) -> dict:
    info = read(folder / "run-info.json")
    require(
        info["run_id"] == folder.name
        and info["commit_sha"] == revision
        and info["seed"] == 102
        and info["policy"] == "vyro"
        and info["scenario"] == "normal"
        and info["simulation_time_reached_s"] == info["configured_demo_duration_s"] == 600
        and info["bridge_end_reached"]
        and info["orchestrator_stopped_at_simulation_s"] == 590
        and info["pending_commands_at_end"] == info["pending_commands_after_drain"] == 0
        and info["fallback_count_at_end"] == info["fallback_count_before_simulation"] == 0
        and info["result"] == "full_simulation_and_smoke_passed",
        "Incomplete demo",
    )
    raw = (folder / "smoke.log").read_bytes()
    lines = raw.decode("utf-16" if raw.startswith(b"\xff\xfe") else "utf-8-sig").splitlines()
    smoke = json.loads(next(s.split(": ", 1)[1] for s in lines if s.startswith("PASS full MVP")))
    commands = bridge(folder / "bridge.log", 600, signals)
    cross = smoke["cross_transport_applied_command_ids_by_signal"]
    require(
        smoke["complete"]
        and not smoke["missing"]
        and set(cross) == signals
        and set(smoke["decision_signal_ids"]) == signals
        and set(smoke["configured_signals"]) == signals
        and smoke["mqtt_vehicle_count"] > 0
        and smoke["websocket_vehicle_count"] > 0
        and all(commands[key] == sig for sig, key in cross.items()),
        "Smoke to bridge mismatch",
    )
    routes = folder / "mvp-normal-seed102.rou.xml"
    check_routes(
        routes, INPUTS["network"], count=300, period=2, trips=routes.with_suffix(".trips.xml")
    )
    parity = compare(
        ROOT / "results/demo-reference/normal_vyro_seed102",
        ref_routes,
        routes,
        folder / "tripinfo.xml",
    )
    return dict(
        run=folder.name,
        smoke=len(cross),
        applied=len(commands),
        per_signal=dict(Counter(commands.values())),
        pending=0,
        parity=parity,
    )


def audit(
    config: Path,
    failed: Path,
    load: Path,
    fallback: Path,
    demo: Path,
    reference_routes: Path,
    historical_sources: Path | None = None,
) -> dict:
    matrix = verify(ROOT / "results/mvp")
    signals = {s["signal_id"] for s in read(ROOT / "sim/signals.json")}
    require(len(signals) == 9, "Expected nine signals")
    files = [p for d in ("backend", "controller") for p in (ROOT / d / "src").rglob("*.py")]
    files += [ROOT / "sim/signals.json", ROOT / "backend/requirements.lock"]
    hashes = {
        p.relative_to(ROOT).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in files
    }
    observed = hashes if historical_sources is None else read(historical_sources)
    # A historical run must match its entire image receipt below. Later additions
    # must be visible as drift, never counted as part of the archived image.
    require(isinstance(observed, dict) and bool(observed), "Missing source manifest")
    changes = sorted(
        key for key in hashes.keys() | observed.keys() if hashes.get(key) != observed.get(key)
    )
    for folder, mode in (
        (config, "config"),
        (failed, "load"),
        (load, "load"),
        (fallback, "fallback"),
        (demo, "demo"),
    ):
        iso = read(folder / "isolation.json")
        require(
            iso["project"] == folder.name
            and iso["mode"] == mode
            and iso["ports"] == {k: list(v) for k, v in PORTS.items()},
            "Port isolation",
        )
        overlay = (folder / "isolated.yaml").read_text()
        for service, (host, port) in PORTS.items():
            require(
                f"{folder.name}-{service}" in overlay and f"127.0.0.1:{host}:{port}" in overlay,
                "Missing loopback binding",
            )
        if folder == config:
            continue
        src = read(folder / "source-check.json")
        require(src["image"] == src["expected"] == observed, "Source/image mismatch")
        if folder != failed:
            require(read(folder / "result.json") == {"mode": mode, "completed": True}, "Run failed")
        if folder in (load, fallback):
            db = read(folder / "restart.json")
            require(
                db["before"][0] == db["after"][0] == "ok" and db["after"][1] >= db["before"][1] > 0,
                "Restart integrity",
            )

    def sample(folder: Path, i: int) -> dict:
        samples = (folder / f"samples-{i}.jsonl").read_text().splitlines()
        return check_load(
            read(folder / f"load-{i}.json"),
            [json.loads(s) for s in samples],
            expect_success=folder != failed,
        )

    runs = [sample(load, i) for i in range(1, 4)]
    require(len({r["run"] for r in runs}) == 3, "Duplicate load run")
    demos = sorted((ROOT / "sim/output/mvp-startup" / demo.name).glob("*/run-info.json"))
    require(len(demos) == 3, "Expected three demos")
    checks = []
    for i, path in enumerate(demos, start=1):
        result = check_demo(path.parent, signals, reference_routes, matrix["revision"])
        require(result["parity"] == read(demo / f"parity-{i}.json"), "Parity differs")
        checks.append(result)
    return dict(
        matrix=matrix,
        image_files=len(observed),
        current_image_inputs=len(files),
        source_comparison="historical" if historical_sources else "current",
        changed_image_inputs=changes,
        initial=sample(failed, 1),
        loads=runs,
        load_mean=statistics.mean(r["accepted_per_s"] for r in runs),
        persisted=sum(r["persisted"] for r in runs),
        fallback=check_fallback(fallback / "fallback", signals),
        demos=checks,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    import sys

    if sys.argv[1:2] in (["--load-window"], ["--diagnose-window"]):
        parser.add_argument(sys.argv[1], dest="files", nargs=2, type=Path, required=True)
        summary, samples_file = parser.parse_args().files
        samples = [json.loads(line) for line in samples_file.read_text().splitlines()]
        inspect_window = diagnose_window if sys.argv[1] == "--diagnose-window" else check_load
        result = inspect_window(read(summary), samples)
        print(json.dumps(result, indent=2))
        sys.exit(0 if result["passed"] else 1)
    for name in ("config", "failed", "load", "fallback", "demo", "reference_routes"):
        parser.add_argument(name, type=Path)
    parser.add_argument(
        "--historical-sources",
        type=Path,
        help="Check against a previously captured manifest and disclose drift",
    )
    print(json.dumps(audit(**vars(parser.parse_args())), indent=2))
