"""Reproducible SUMO experiment metadata and policy runner."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

from vyro_controller.seeds import TUNING_SEEDS

try:
    from .headless_runner import run_headless, write_metrics
except ImportError:
    from headless_runner import run_headless, write_metrics


def git_revision(root: Path) -> str:
    result = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=root,
        capture_output=True,
        text=True,
        check=True,
    )
    return result.stdout.strip()


def is_worktree_clean(root: Path) -> bool:
    result = subprocess.run(
        ["git", "status", "--porcelain"],
        cwd=root,
        capture_output=True,
        text=True,
        check=True,
    )
    return not result.stdout.strip()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def dependency_versions() -> dict[str, str]:
    from importlib.metadata import PackageNotFoundError, version

    versions: dict[str, str] = {"python": sys.version.split()[0]}
    for package in ("paho-mqtt", "pydantic", "sumolib", "traci", "pytest", "ruff"):
        try:
            versions[package] = version(package)
        except PackageNotFoundError:
            versions[package] = "not-installed"
    return versions


def _relative_path(path: Path, root: Path) -> Path:
    try:
        return path.resolve().relative_to(root.resolve())
    except ValueError:
        return path.resolve()


def run_experiment(
    *,
    root: Path,
    network_file: Path,
    routes_file: Path,
    signals_file: Path,
    policy: str,
    scenario: str,
    seed: int,
    end_s: int,
    output_dir: Path,
    runner: Callable[..., dict[str, float | int]] = run_headless,
) -> dict[str, object]:
    if policy not in {"fixed", "vyro"}:
        raise ValueError("policy must be fixed or vyro")
    if scenario not in {"normal", "heavy"}:
        raise ValueError("scenario must be normal or heavy")
    if seed not in TUNING_SEEDS:
        raise ValueError("experiments may use TUNING_SEEDS only")

    run_id = f"{scenario}_{policy}_seed{seed}"
    run_dir = output_dir / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    additional_files = signals_file.resolve().parent / "plans" / "yerevan_v0_webster.add.xml"
    if not additional_files.is_file():
        additional_files = None
    metrics = runner(
        network_file=network_file,
        routes_file=routes_file,
        signals_file=signals_file,
        policy=policy,
        seed=seed,
        end_s=end_s,
        additional_files=additional_files,
    )
    write_metrics(run_dir / "metrics.csv", metrics)
    record: dict[str, object] = {
        "run_id": run_id,
        "policy": policy,
        "scenario": scenario,
        "seed": seed,
        "end_s": end_s,
        "git_revision": git_revision(root),
        "git_worktree_clean": is_worktree_clean(root),
        "dependency_versions": dependency_versions(),
        "input_sha256": {
            "network": sha256_file(network_file),
            "signals": sha256_file(signals_file),
            "routes": sha256_file(routes_file),
            "additional_files": (
                sha256_file(additional_files)
                if additional_files is not None
                else None
            ),
        },
        "rerun_command": (
            f'python sim/experiment_runner.py --policy {policy} '
            f'--scenario {scenario} --seed {seed} --end {end_s} '
            f'--routes "{_relative_path(routes_file, root).as_posix()}" '
            f'--output "<output-directory>"'
        ),
        "network": str(_relative_path(network_file, root)),
        "signals": str(_relative_path(signals_file, root)),
        "routes": str(_relative_path(routes_file, root)),
        "additional_files": (
            _relative_path(additional_files, root).as_posix()
            if additional_files is not None
            else None
        ),
        "created_at": datetime.now(UTC).isoformat(),
    }
    (run_dir / "run.json").write_text(
        json.dumps(record, indent=2) + "\n",
        encoding="utf-8",
    )
    return record


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--policy", choices=("fixed", "vyro"), required=True)
    parser.add_argument("--scenario", choices=("normal", "heavy"), required=True)
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--end", type=int, default=1800)
    parser.add_argument("--routes", type=Path, required=True)
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("results") / "mvp",
    )
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    record = run_experiment(
        root=root,
        network_file=root / "sim" / "net" / "yerevan_v0.net.xml",
        routes_file=args.routes.resolve(),
        signals_file=root / "sim" / "signals.json",
        policy=args.policy,
        scenario=args.scenario,
        seed=args.seed,
        end_s=args.end,
        output_dir=args.output.resolve(),
    )
    print(json.dumps(record, indent=2))


if __name__ == "__main__":
    main()
