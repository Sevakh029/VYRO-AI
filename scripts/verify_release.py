"""Verify a single development worktree across isolated Windows candidate runs."""

from __future__ import annotations

import argparse
import hashlib
import json
import secrets
import subprocess
import sys
from pathlib import Path

from scripts.check_saved_runs import check_demo, check_fallback, check_load, read, require
from sim.benchmark_decide import benchmark_decide
from sim.route_checks import check_routes
from sim.verify_mvp import ROOT, check_tuning_notes, read_csv, sha, verify


def identity() -> dict:
    def git(*args):
        return subprocess.check_output(["git", *args], cwd=ROOT).decode().strip("\r\n")

    paths = git("ls-files", "-z", "--cached", "--others", "--exclude-standard")
    data = {p: sha(ROOT / p) for p in sorted(paths.rstrip("\0").split("\0"))}
    manifest = "".join(f"{value}  {key}\n" for key, value in data.items())
    return dict(
        branch=git("branch", "--show-current"),
        head=git("rev-parse", "HEAD"),
        worktree_sha256=hashlib.sha256(manifest.encode()).hexdigest(),
        files=data,
    )


def window(folder: Path, index: int):
    raw = read(folder / f"load-{index}.json")
    samples = (folder / f"samples-{index}.jsonl").read_text().splitlines()
    result = check_load(raw, [json.loads(line) for line in samples])
    require(result == read(folder / f"validated-{index}.json"), "Load receipt differs")
    return result


def validate_mode(folder, mode, reference, head):
    require(read(folder / "isolation.json")["mode"] == mode, "Mode mismatch")
    require(read(folder / "result.json") == {"mode": mode, "completed": True}, "Missing completion")
    if mode == "config":
        return {"isolated": True}
    src = read(folder / "source-check.json")
    paths = [
        p.relative_to(ROOT).as_posix()
        for d in ("backend", "controller")
        for p in (ROOT / d / "src").rglob("*.py")
    ] + ["sim/signals.json", "backend/requirements.lock"]
    require(
        src["image"] == src["expected"] == {p: sha(ROOT / p) for p in paths},
        "Current image does not match checkout",
    )
    signals = {s["signal_id"] for s in read(ROOT / "sim/signals.json")}
    require(len(signals) == 9, "Expected nine signals")
    if mode in ("load", "fallback"):
        require(read(folder / "hello.json") == {"qos": 1, "matched": True}, "MQTT echo failed")
        restart = read(folder / "restart.json")
        before, after = restart["before"], restart["after"]
        require(before[0] == after[0] == "ok" and 0 < before[1] <= after[1], "Restart failed")
    if mode == "load":
        require(
            read(folder / "rebuild.json") == {"no_cache": True, "completed": True},
            "Missing rebuild",
        )
        checks = [window(folder, i) for i in range(1, 4)]
        require(len({x["run"] for x in checks}) == 3, "Duplicate load-test run")
        return checks
    if mode == "fallback":
        return check_fallback(folder / "fallback", signals)
    require(mode == "demo", "Unknown verification mode")
    runs = sorted((ROOT / "sim/output/mvp-startup" / folder.name).glob("*/run-info.json"))
    require(len(runs) == 3, "Expected three full launches")
    results = []
    for i, info in enumerate(runs, 1):
        result = check_demo(info.parent, signals, reference, head)
        require(result["parity"] == read(folder / f"parity-{i}.json"), "Trip parity mismatch")
        results.append(result)
    return results


def run(reference: Path, directory: Path, preflight_only: bool):
    directory.mkdir(exist_ok=False, parents=True)
    report = {"status": "incomplete", "steps": {}}

    def save():
        tmp = directory / "campaign.tmp"
        tmp.write_text(json.dumps(report, indent=2), encoding="utf-8")
        tmp.replace(directory / "campaign.json")

    save()
    start = identity()
    (directory / "identity.json").write_text(json.dumps(start, indent=2))
    report["worktree_sha256"] = start["worktree_sha256"]
    matrix = ROOT / "results/mvp"
    checks = verify(matrix)
    check_tuning_notes(
        read_csv(matrix / "matrix.csv"), (ROOT / "docs/tuning_D07.md").read_text("utf8")
    )
    check_routes(
        reference,
        ROOT / "sim/net/yerevan_v0.net.xml",
        count=300,
        period=2,
        trips=reference.with_suffix(".trips.xml"),
    )
    report["reference_sha256"] = sha(reference)
    report["matrix"] = checks
    latency = benchmark_decide(
        signals_file=ROOT / "sim/signals.json",
        iterations=1000,
        warmup_iterations=100,
        threshold_ms=100.0,
    )
    report["latency_ms"] = {k: latency[k] for k in ("max_ms", "p95_ms", "threshold_ms", "passed")}
    save()
    require(latency["passed"], "Controller exceeded 100 ms")
    modes = ["config"] if preflight_only else ["config", "load", "fallback", "demo"]
    for mode in modes:
        require(identity() == start, "Worktree changed before " + mode)
        location = directory / f"{mode}.txt"
        cmd = [sys.executable, "-m", "scripts.verify_candidate", mode, "--receipt", str(location)]
        if mode == "load":
            cmd.append("--no-cache")
        if mode == "demo":
            cmd.extend(["--reference-routes", str(reference)])
        report["active"] = mode
        save()
        subprocess.run(cmd, cwd=ROOT, check=True)
        folder = ROOT / "sim/output/candidate" / location.read_text().strip()
        report["steps"][mode] = dict(
            project=folder.name, evidence=validate_mode(folder, mode, reference, start["head"])
        )
        save()
    require(identity() == start and sha(reference) == report["reference_sha256"], "Candidate drift")
    require(verify(matrix) == checks, "Comparison changed during campaign")
    report.pop("active")
    report["status"] = "preflight_only" if preflight_only else "technical_checks_passed"
    save()
    print(report["status"], directory / "campaign.json")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference-routes", type=Path, required=True)
    parser.add_argument("--preflight-only", action="store_true")
    args = parser.parse_args()
    target = ROOT / "sim/output/candidate" / ("campaign-" + secrets.token_hex(6))
    print("Campaign evidence", target, flush=True)
    run(args.reference_routes.resolve(), target, args.preflight_only)
